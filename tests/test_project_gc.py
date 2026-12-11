import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import project_gc


class BoundedState(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.state = self.repo / 'state'
        self.state.mkdir()
        self.conn = sqlite3.connect(self.state / 'ledger.db')
        self.conn.executescript('''
            CREATE TABLE runs(id TEXT PRIMARY KEY, item TEXT, step TEXT, state TEXT, pin TEXT);
            CREATE TABLE deliveries(item TEXT PRIMARY KEY, base TEXT, head TEXT UNIQUE, repo TEXT, state TEXT, evidence TEXT);
            CREATE TABLE requests(id TEXT PRIMARY KEY, run TEXT, cost INTEGER, state TEXT);
        ''')
        self.beads = {}
        self.beads_patch = mock.patch('sofa.project_gc._beads_item', side_effect=self._beads_item)
        self.beads_patch.start()

    def tearDown(self):
        self.beads_patch.stop()
        self.conn.close()
        self.tmp.cleanup()

    def _beads_item(self, repo, issue_id):
        if issue_id not in self.beads:
            raise project_gc._SchemaError('missing beads item ' + issue_id)
        return self.beads[issue_id]

    def _item(self, issue_id, closed=True, next_step='closed-successful', delivery_status='accepted'):
        worktree = self.state / project_gc._worktree_name(issue_id)
        worktree.mkdir()
        run_id = 'run-' + issue_id
        home = self.state / ('home-' + run_id)
        home.mkdir()
        transcript = self.state / ('step-' + run_id + '.jsonl')
        transcript.write_text(json.dumps({'event': 'issue.claimed', 'issue_id': issue_id}) + '\n')
        metadata = {'sofa': {'next_step': next_step, 'assessment': {'cost_band': 'm'}}}
        self.beads[issue_id] = {'status': 'closed' if closed else 'open', 'metadata': metadata}
        self.conn.execute('INSERT INTO runs VALUES (?, ?, ?, ?, ?)',
                          (run_id, issue_id, 'implement', 'done', json.dumps({})))
        if delivery_status is not None:
            self.conn.execute('INSERT INTO deliveries VALUES (?, ?, ?, ?, ?, ?)',
                              (issue_id, 'base-' + issue_id, 'head-' + issue_id, 'repo', delivery_status, 'proof'))
        self.conn.execute('INSERT INTO requests VALUES (?, ?, ?, ?)',
                          ('req-' + issue_id, run_id, 1500000000000, 'settled'))
        self.conn.commit()
        return worktree, home, transcript

    def _settings(self, keep_count=1):
        return {'project_retention': {'enabled': True, 'keep_count': keep_count, 'max_age': 100000}}

    def test_sweep_reclaims_only_closed_successful(self):
        closed = [self._item('c1'), self._item('c2')]
        open_item = self._item('o1', closed=False, next_step='deferred')
        open_success = self._item('o2', closed=False, next_step='closed-successful')
        closed_deferred = self._item('d1', closed=True, next_step='deferred')
        head_only = self._item('h1', delivery_status=None)
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            result = project_gc.sweep(self.repo, self._settings(keep_count=1), self.conn)
        self.assertEqual(result['swept'], 2)
        for worktree, home, _ in closed:
            self.assertFalse(worktree.exists())
            self.assertFalse(home.exists())
        for item in (open_item, open_success, closed_deferred, head_only):
            self.assertTrue(item[0].exists())
            self.assertTrue(item[1].exists())
            self.assertTrue(item[2].exists())
        self.assertEqual(sum(1 for _, _, p in closed if p.exists()), 1)
        lines = (self.state / 'summaries.jsonl').read_text().splitlines()
        self.assertEqual(len(lines), 2)

    def test_sweep_summaries_and_ledger_survive(self):
        self._item('c1')
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        items = [json.loads(line) for line in (self.state / 'summaries.jsonl').read_text().splitlines()]
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item['issue_id'], 'c1')
        self.assertEqual(item['terminal_state'], 'closed-successful')
        self.assertEqual(item['cost_band'], 'm')
        self.assertEqual(item['actual_spend'], 1500000000000)
        self.assertEqual(item['delivery_head'], 'head-c1')
        self.assertTrue(item['run_ids'])
        self.assertTrue(item['step_run_ids'])
        self.assertIn('swept_at', item)
        self.assertTrue(self.conn.execute("SELECT 1 FROM runs WHERE item='c1'").fetchone())
        self.assertTrue(self.conn.execute("SELECT 1 FROM deliveries WHERE item='c1'").fetchone())

    def test_sweep_never_leaves_state_dir(self):
        self._item('c1')
        decoy = self.repo / 'decoy.txt'
        decoy.write_text('keep')
        kept = ['ledger.db', 'operator.json', 'last-logs.json', 'controller.log', '.retro.jsonl']
        for name in kept:
            if name != 'ledger.db':  # live db: text would corrupt it
                (self.state / name).write_text('keep')
        workflows = self.state / 'workflows'
        workflows.mkdir()
        (workflows / 'w.json').write_text('{}')
        dirs = []
        real = tempfile.mkstemp

        def fake(*args, **kwargs):
            dirs.append(kwargs.get('dir'))
            return real(*args, **kwargs)

        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            with mock.patch('sofa.project_gc.tempfile.mkstemp', side_effect=fake):
                project_gc.sweep(self.repo, self._settings(keep_count=1), self.conn)
        self.assertTrue(decoy.exists())
        for name in kept:
            self.assertTrue((self.state / name).exists())
        self.assertTrue((workflows / 'w.json').exists())
        self.assertTrue(dirs)
        for target in dirs:
            self.assertEqual(Path(target).resolve(), self.state.resolve())

    def test_sweep_without_retention_is_a_noop(self):
        item = self._item('c1')
        before = sorted(p.name for p in self.state.iterdir())
        for settings in ({}, {'project_retention': None}, {'project_retention': {'enabled': False}}):
            with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
                result = project_gc.sweep(self.repo, settings, self.conn)
            self.assertEqual(result, {'status': 'disabled'})
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), before)
        self.assertTrue(item[0].exists())
        self.assertTrue(item[1].exists())
        self.assertTrue(item[2].exists())
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            result = project_gc.sweep(self.repo, {'project_retention': {'enabled': True}}, self.conn)
        self.assertEqual(result, {'status': 'no-bounds'})
        self.assertTrue(item[0].exists())
        self.assertTrue(item[1].exists())
        self.assertTrue(item[2].exists())

    def test_sweep_summary_line_carries_documented_fields(self):
        self._item('c1')
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        item = json.loads((self.state / 'summaries.jsonl').read_text().splitlines()[0])
        for key in ('issue_id', 'terminal_state', 'cost_band', 'actual_spend',
                    'run_ids', 'step_run_ids', 'delivery_head', 'swept_at'):
            self.assertIn(key, item)
        self.assertEqual(item['terminal_state'], 'closed-successful')

    def test_second_sweep_replaces_summaries_by_key(self):
        self._item('c1')
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
            first = (self.state / 'summaries.jsonl').read_text()
            project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        second = (self.state / 'summaries.jsonl').read_text()
        self.assertEqual(
            [json.loads(line)['issue_id'] for line in first.splitlines()],
            [json.loads(line)['issue_id'] for line in second.splitlines()])
        self.assertEqual(len(second.splitlines()), 1)

    def test_summaries_are_durable_before_the_first_deletion(self):
        self._item('c1')
        snapshots = []
        real_rmtree = project_gc.shutil.rmtree

        def spy(path, *args, **kwargs):
            summaries = self.state / 'summaries.jsonl'
            ids = []
            if summaries.exists():
                ids = [json.loads(line)['issue_id']
                       for line in summaries.read_text().splitlines() if line.strip()]
            snapshots.append(ids)
            return real_rmtree(path, *args, **kwargs)

        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            with mock.patch('sofa.project_gc.shutil.rmtree', side_effect=spy):
                project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        self.assertTrue(snapshots)
        self.assertEqual(snapshots[0], ['c1'])

    def test_sweep_temp_and_deletions_stay_inside_state_dir(self):
        worktree, home, _ = self._item('c1')
        decoy = self.repo / 'decoy.txt'
        decoy.write_text('keep')
        kept = ['operator.json', 'last-logs.json', 'controller.log', '.retro.jsonl']
        for name in kept:
            (self.state / name).write_text('keep')
        workflows = self.state / 'workflows'
        workflows.mkdir()
        (workflows / 'w.json').write_text('{}')
        temp_dirs = []
        real_mkstemp = project_gc.tempfile.mkstemp

        def spy_mkstemp(*args, **kwargs):
            temp_dirs.append(kwargs.get('dir'))
            return real_mkstemp(*args, **kwargs)

        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            with mock.patch('sofa.project_gc.tempfile.mkstemp', side_effect=spy_mkstemp):
                project_gc.sweep(self.repo, self._settings(keep_count=1), self.conn)
        self.assertTrue(decoy.exists())
        for name in kept:
            self.assertTrue((self.state / name).exists())
        self.assertTrue((self.state / 'ledger.db').exists())
        self.assertTrue((workflows / 'w.json').exists())
        self.assertFalse(worktree.exists())
        self.assertFalse(home.exists())
        self.assertTrue(temp_dirs)
        for target in temp_dirs:
            self.assertEqual(Path(str(target)).resolve(), self.state.resolve())

    def test_unattributed_artefacts_are_kept_and_indexed_homes_are_swept(self):
        worktree, home, _ = self._item('c1')
        indexed = self.state / 'home-run-c1-2'
        indexed.mkdir()
        orphan_home = self.state / 'home-run-ghost'
        orphan_home.mkdir()
        orphan_log = self.state / 'step-ghost.jsonl'
        orphan_log.write_text(json.dumps({'event': 'step.started'}) + chr(10))
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, self._settings(keep_count=1), self.conn)
        self.assertFalse(worktree.exists())
        self.assertFalse(home.exists())
        self.assertFalse(indexed.exists())
        self.assertTrue(orphan_home.exists())
        self.assertTrue(orphan_log.exists())

    def test_max_age_alone_deletes_the_old_transcript(self):
        item = self._item('c1')
        past = project_gc.time.time() - 5000
        project_gc.os.utime(str(item[2]), (past, past))
        settings = {'project_retention': {'enabled': True, 'keep_count': None, 'max_age': 1000}}
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, settings, self.conn)
        self.assertFalse(item[2].exists())

    def test_max_age_only_keeps_young_transcripts(self):
        item = self._item('c1')
        settings = {'project_retention': {'enabled': True, 'keep_count': None, 'max_age': 1000}}
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, settings, self.conn)
        self.assertTrue(item[2].exists())

    def test_corrupt_summary_lines_survive_the_rewrite(self):
        self._item('c1')
        summaries = self.state / 'summaries.jsonl'
        summaries.write_text('{not json' + chr(10))
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        lines = summaries.read_text().splitlines()
        self.assertIn('{not json', lines)
        self.assertEqual(len([line for line in lines if '"c1"' in line]), 1)

    def test_delivery_without_acceptance_columns_is_not_swept(self):
        worktree, home, transcript = self._item('c1')
        self.conn.execute('ALTER TABLE deliveries RENAME TO deliveries_full')
        self.conn.execute('CREATE TABLE deliveries(item TEXT, head TEXT)')
        self.conn.execute('INSERT INTO deliveries SELECT item, head FROM deliveries_full')
        self.conn.commit()
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            result = project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        self.assertEqual(result['status'], 'schema-mismatch')
        self.assertTrue(worktree.exists())
        self.assertTrue(home.exists())
        self.assertTrue(transcript.exists())

    def test_missing_spend_column_fails_closed_before_any_deletion(self):
        worktree, home, transcript = self._item('c1')
        self.conn.execute('ALTER TABLE requests RENAME TO requests_readonly')
        self.conn.execute('CREATE TABLE requests(run TEXT, amount REAL)')
        self.conn.execute("INSERT INTO requests VALUES ('run-c1', 2.0)")
        self.conn.commit()
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            result = project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        self.assertEqual(result['status'], 'schema-mismatch')
        self.assertFalse((self.state / 'summaries.jsonl').exists())
        self.assertTrue(worktree.exists())
        self.assertTrue(home.exists())
        self.assertTrue(transcript.exists())

    def test_non_numeric_spend_fails_closed_before_any_deletion(self):
        worktree, home, transcript = self._item('c1')
        self.conn.execute('ALTER TABLE requests RENAME TO requests_numeric')
        self.conn.execute('CREATE TABLE requests(run TEXT, cost TEXT)')
        self.conn.execute("INSERT INTO requests VALUES ('run-c1', 'n/a')")
        self.conn.commit()
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            result = project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        self.assertEqual(result['status'], 'schema-mismatch')
        self.assertFalse((self.state / 'summaries.jsonl').exists())
        self.assertTrue(worktree.exists())
        self.assertTrue(home.exists())
        self.assertTrue(transcript.exists())

    def test_transcript_attribution_requires_the_exact_run_name(self):
        self._item('c1')
        lookalike = self.state / 'step-run-c1.extra.log'
        lookalike.write_text(json.dumps({'event': 'step.started'}) + chr(10))
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        self.assertTrue(lookalike.exists())

    def test_unremovable_home_is_reported_as_a_partial_sweep(self):
        worktree, home, _ = self._item('c1')
        real_rmtree = project_gc.shutil.rmtree

        def flaky(path, *args, **kwargs):
            if Path(path) == home:
                raise OSError('locked')
            return real_rmtree(path, *args, **kwargs)

        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            with mock.patch('sofa.project_gc.shutil.rmtree', side_effect=flaky):
                result = project_gc.sweep(self.repo, self._settings(keep_count=1), self.conn)
        self.assertEqual(result['status'], 'partial')
        self.assertTrue(any('locked' in failure for failure in result['failed']))
        self.assertFalse(worktree.exists())
        self.assertTrue(home.exists())

    def test_unreadable_ledger_is_reported_not_silently_ok(self):
        worktree, home, transcript = self._item('c1')
        self.conn.execute('DROP TABLE runs')
        self.conn.commit()
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            result = project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        self.assertEqual(result['status'], 'schema-mismatch')
        self.assertFalse((self.state / 'summaries.jsonl').exists())
        self.assertTrue(worktree.exists())
        self.assertTrue(home.exists())
        self.assertTrue(transcript.exists())

    def test_null_spend_fails_closed_before_any_deletion(self):
        worktree, home, transcript = self._item('c1')
        self.conn.execute("UPDATE requests SET cost=NULL WHERE run='run-c1'")
        self.conn.commit()
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            result = project_gc.sweep(self.repo, self._settings(keep_count=0), self.conn)
        self.assertEqual(result['status'], 'schema-mismatch')
        self.assertFalse((self.state / 'summaries.jsonl').exists())
        self.assertTrue(worktree.exists())
        self.assertTrue(home.exists())
        self.assertTrue(transcript.exists())

    def test_missing_ledger_path_is_reported_without_creating_it(self):
        worktree, home, transcript = self._item('c1')
        missing = self.state / 'missing.db'
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            result = project_gc.sweep(self.repo, self._settings(keep_count=1), str(missing))
        self.assertEqual(result['status'], 'ledger-unavailable')
        self.assertFalse(missing.exists())
        self.assertTrue(worktree.exists())
        self.assertTrue(home.exists())
        self.assertTrue(transcript.exists())

    def test_keep_count_protects_newest_even_when_older_than_max_age(self):
        worktree, home, transcript = self._item('c1')
        old = project_gc.time.time() - 5000
        project_gc.os.utime(str(transcript), (old, old))
        settings = {'project_retention': {'enabled': True, 'keep_count': 1, 'max_age': 1}}
        with mock.patch('sofa.project_gc.state_dir', return_value=str(self.state)):
            project_gc.sweep(self.repo, settings, self.conn)
        self.assertTrue(worktree.exists() is False)
        self.assertTrue(home.exists() is False)
        self.assertTrue(transcript.exists())

