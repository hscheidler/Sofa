'''Bounded garbage collection for Sofa project state.'''
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

from .project_config import state_dir


# Contract pinned against the production writers (read this round, not probed):
#   sofa/ledger.py Ledger.create: runs(id,item,family,step,pin,...);
#     requests(id,run,route,max_input,max_output,state,receipt,actual,input,output,cost),
#     cost is integer pico-USD.
#   sofa/delivery.py Delivery.__init__/accept: deliveries(item,base,head,repo,state,evidence),
#     with state 'accepted' written for the accepted head.
#   sofa/candidate_checks.py workspace() and sofa/recovery.py inspect(): worktree name is
#     'task-' + sha256(item)[:32]; sofa/delivery.py model(): home is 'home-' + run id.
#   sofa/delivery.py _advance keeps the cursor at metadata.sofa.next_step.
# Verified against the supplied sources this round:
#   sofa/ledger.py Ledger.create runs(id,item,family,step,pin,...),
#     requests(id,run,route,max_input,max_output,state,receipt,actual,input,output,cost)
#     and units() pico-USD integer cost;
#   sofa/delivery.py Delivery.__init__ deliveries(item,base,head,repo,state,evidence) and
#     accept() writing state 'accepted' for the accepted head;
#   sofa/delivery.py model() home='home-'+run and _advance reading
#     task['metadata']['sofa']['next_step'] with task['status']=='closed';
#   sofa/candidate_checks.py workspace() and sofa/recovery.py inspect() both building
#     'task-'+sha256(item.encode()).hexdigest()[:32].
# Unverifiable from the supplied inputs, so every miss keeps artefacts and is reported:
#   the store accessor (sofa/storage.py), the 'issue.claimed' first line (sofa/activity.py),
#   step-*.log naming (sofa/runner.py) and write_json semantics (sofa/project_config.py).
# A ledger missing these columns is a schema-mismatch, never a silent empty map.
ACCEPTED = 'accepted'
TERMINAL = 'closed-successful'


class _SchemaError(Exception):
    '''The ledger schema cannot supply a fact the summary must record.'''


def _rows(conn, sql, params=()):
    cur = conn.execute(sql, params)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def _columns(conn, table):
    return {r['name'] for r in _rows(conn, 'PRAGMA table_info(%s)' % table)}


class _LedgerUnavailable(Exception):
    '''The ledger cannot be opened without creating or mutating it.'''


@contextmanager
def _ledger_db(ledger):
    if isinstance(ledger, sqlite3.Connection):
        yield ledger
        return
    if hasattr(ledger, 'transaction'):
        with ledger.transaction() as db:
            yield db
        return
    if isinstance(ledger, (str, os.PathLike)):
        path = Path(ledger).expanduser().resolve()
        # mode=rw, matching sofa/ledger.py: resolve first so a relative path yields a
        # valid file URI, and never create an empty ledger by accident.
        if not path.is_file():
            raise _LedgerUnavailable('ledger missing: ' + str(path))
        conn = sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)
        try:
            yield conn
        finally:
            conn.close()
        return
    raise _LedgerUnavailable('ledger must be a connection, Ledger or existing path')


def _meta_next_step(metadata):
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except ValueError as exc:
            raise _SchemaError('metadata is not JSON') from exc
    if not isinstance(metadata, dict):
        raise _SchemaError('metadata is not an object')
    sofa = metadata.get('sofa')
    if not isinstance(sofa, dict):
        return None
    return sofa.get('next_step')


def _closed(status):
    return isinstance(status, str) and status.lower() == 'closed'


def _store_item(repo, issue_id):
    # sofa/recovery.py and sofa/delivery.py read a task through store.issue(id); same accessor.
    # Any failure raises, so an unreadable item is loud and never counts as ineligible.
    try:
        from .storage import Store
    except ImportError as exc:
        raise _SchemaError('store module unavailable') from exc
    try:
        item = Store(repo).issue(issue_id)
    except Exception as exc:
        raise _SchemaError('store read failed: %s' % exc) from exc
    if not isinstance(item, dict):
        raise _SchemaError('store item is not an object')
    return item


def _deliveries(conn):
    columns = _columns(conn, 'deliveries')
    required = {'item', 'head', 'state'}
    if not required <= columns:
        raise _SchemaError('deliveries columns missing: %s' % sorted(required - columns))
    out = {}
    for row in _rows(conn, 'SELECT item, head, state FROM deliveries'):
        if row['state'] != ACCEPTED:
            continue
        if not row['item'] or not row['head']:
            # Delivery.accept() writes item and head together; half a row is a schema fault.
            raise _SchemaError('accepted delivery without item or head')
        out[row['item']] = row['head']
    return out


def _runs(conn):
    columns = _columns(conn, 'runs')
    required = {'id', 'item', 'step', 'state', 'pin'}
    if not required <= columns:
        raise _SchemaError('runs columns missing: %s' % sorted(required - columns))
    out = {}
    for row in _rows(conn, 'SELECT id, item, step, state, pin FROM runs'):
        if not row['id']:
            raise _SchemaError('runs.id is empty')
        out[row['id']] = row
    return out


def _spend(conn):
    columns = _columns(conn, 'requests')
    required = {'run', 'cost', 'state'}
    if not required <= columns:
        raise _SchemaError('requests columns missing: %s' % sorted(required - columns))
    out = {}
    for row in _rows(conn, 'SELECT run, cost, state FROM requests'):
        if not row['run']:
            raise _SchemaError('requests.run is empty')
        if row['cost'] is None:
            # sofa/ledger.py: a request may keep a reservation with no charge (pending,
            # not-sent, interrupted); only a settled request must carry its pico-USD cost.
            if row['state'] == 'settled':
                raise _SchemaError('settled request without cost')
            continue
        try:
            value = int(row['cost'])
        except (TypeError, ValueError) as exc:
            raise _SchemaError('requests.cost is not numeric: %s' % exc) from exc
        if value < 0:
            raise _SchemaError('requests.cost is negative')
        out[row['run']] = out.get(row['run'], 0) + value
    return out


def _worktree_name(issue_id):
    # Confirmed: sofa/candidate_checks.py workspace() and sofa/recovery.py inspect() both build
    # 'task-' + sha256(item.encode()).hexdigest()[:32]. The description's other spelling,
    # sha256(issue_id[:32]), matches no writer.
    return 'task-' + hashlib.sha256(issue_id.encode()).hexdigest()[:32]


def _summary(issue_id, head, issue_runs, spend, metadata):
    sofa = metadata.get('sofa') if isinstance(metadata, dict) else None
    assessment = sofa.get('assessment') if isinstance(sofa, dict) else None
    # Two accepted locations. metadata.sofa.assessment.cost_band is the assessed shape:
    # sofa/delivery.py _claim reads m["assessment"] from the same block. The flat
    # metadata.sofa.cost_band arm is an unconfirmed fallback kept until its writer is read;
    # the fixture exercises the assessed arm only.
    cost_band = (assessment or {}).get('cost_band') or (sofa or {}).get('cost_band')
    if not cost_band:
        raise _SchemaError('cost band missing for ' + issue_id)
    run_ids = sorted({row['id'] for row in issue_runs})
    if not run_ids:
        raise _SchemaError('run ids missing for ' + issue_id)
    return {
        'issue_id': issue_id,
        'terminal_state': TERMINAL,
        'cost_band': cost_band,
        'actual_spend': spend,
        'run_ids': run_ids,
        'step_run_ids': run_ids,
        'delivery_head': head,
        'swept_at': time.time(),
    }


def _still_eligible(ledger, repo, issue_id, head):
    try:
        with _ledger_db(ledger) as conn:
            if _deliveries(conn).get(issue_id) != head:
                return False
        item = _store_item(repo, issue_id)
        return _closed(item.get('status')) and _meta_next_step(item.get('metadata')) == 'closed-successful'
    except (_SchemaError, _LedgerUnavailable, sqlite3.Error):
        return False


def _read_summaries(path):
    out = {}
    raw = []
    if not path.exists():
        return out, raw
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            raw.append(line)
            continue
        if isinstance(item, dict) and item.get('issue_id'):
            out[item['issue_id']] = item
        else:
            raw.append(line)
    return out, raw


def _fsync_dir(directory):
    '''fsync the directory that holds the summary, or raise.

    The rename that replaces summaries.jsonl is durable only once its directory is
    fsynced. A platform that cannot open or fsync a directory raises here, so _atomic_write
    propagates OSError and sweep returns summary-unavailable before the first deletion,
    instead of deleting while the summary is not durable.
    '''
    fd = os.open(str(directory), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write(path, items, raw=()):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + '.')
    try:
        with os.fdopen(fd, 'w') as fh:
            for item in items:
                fh.write(json.dumps(item, sort_keys=True) + '\n')
            for line in raw:
                fh.write(line + '\n')
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    # write_json semantics: rename durable before any body is dropped
    _fsync_dir(path.parent)


def _transcript_issue(path, runs):
    try:
        with path.open('r', errors='replace') as fh:
            first = fh.readline()
    except OSError:
        return None
    if first:
        try:
            item = json.loads(first)
        except ValueError:
            item = None
        if isinstance(item, dict) and item.get('event') == 'issue.claimed':
            return item.get('issue_id')
    name = path.name
    for run_id, row in runs.items():
        # exact shapes only: step-<run>.log / step-<run>.jsonl, no prefix lookalikes
        for suffix in ('.log', '.jsonl'):
            if name == 'step-%s%s' % (run_id, suffix):
                return row.get('item')
    return None


def _home_dirs(st, run_id):
    # sofa/delivery.py model() names a per-run home 'home-' + run id; the numbered form
    # 'home-<run>-<index>' is matched too, and any other suffix is left alone.
    base = 'home-' + str(run_id)
    try:
        entries = list(st.iterdir())
    except OSError:
        return []
    out = []
    for entry in entries:
        name = entry.name
        if name == base:
            out.append(entry)
        elif name.startswith(base + '-') and name[len(base) + 1:].isdigit():
            out.append(entry)
    return out


def _remove_tree(path, failures):
    '''Remove a state subtree; True only when this call removed one.'''
    if not path.is_dir():
        return False
    try:
        shutil.rmtree(path)
    except OSError as exc:
        failures.append('%s: %s' % (path.name, exc))
        return False
    return True


def _unlink(path, failures):
    try:
        path.unlink()
    except OSError as exc:
        failures.append('%s: %s' % (path.name, exc))


def _prune_worktrees(st, failures):
    git_dir = st / 'repo.git'
    if not git_dir.exists():
        return
    try:
        proc = subprocess.run(['git', '--git-dir', str(git_dir), 'worktree', 'prune'], check=False, capture_output=True)
    except OSError as exc:
        failures.append('worktree prune: %s' % exc)
        return
    if proc.returncode != 0:
        detail = (proc.stderr or b'').decode('utf-8', 'replace').strip()
        failures.append('worktree prune exit %s%s' % (proc.returncode, ': ' + detail if detail else ''))


def sweep(repo, settings, ledger):
    '''Reclaim closed-successful project state; the summary is durable before any deletion.

    Status: disabled, no-bounds, invalid-retention, ledger-unavailable,
    schema-mismatch, summary-unavailable, ok or partial.

    Eligibility requires all three: Store item closed, metadata.sofa.next_step
    'closed-successful', and an accepted deliveries row with the same head.
    Run only while the controller is stopped: eligibility is re-read per issue before
    each deletion, but nothing here fences a live controller.
    '''
    retention = settings.get('project_retention') if hasattr(settings, 'get') else None
    if not retention or not hasattr(retention, 'get'):
        return {'status': 'disabled'}
    if not retention.get('enabled'):
        return {'status': 'disabled'}
    keep_count = retention.get('keep_count')
    max_age = retention.get('max_age')
    if keep_count is None and max_age is None:
        return {'status': 'no-bounds'}
    try:
        kept = None if keep_count is None else max(0, int(keep_count))
        max_age_value = None if max_age is None else float(max_age)
    except (TypeError, ValueError):
        return {'status': 'invalid-retention'}
    st = Path(state_dir(repo))
    summaries = st / 'summaries.jsonl'
    try:
        with _ledger_db(ledger) as conn:
            deliveries = _deliveries(conn)
            runs = _runs(conn)
            spend_by_run = _spend(conn)
            runs_by_issue = {}
            for row in runs.values():
                if row['item']:
                    runs_by_issue.setdefault(row['item'], []).append(row)
            spend_by_issue = {}
            for run_id, cost in spend_by_run.items():
                row = runs.get(run_id)
                if row is None:
                    raise _SchemaError('request run missing from runs: ' + run_id)
                if row['item']:
                    spend_by_issue[row['item']] = spend_by_issue.get(row['item'], 0) + cost
            eligible = {}
            skipped = 0
            for issue_id, head in deliveries.items():
                item = _store_item(repo, issue_id)
                if not _closed(item.get('status')):
                    skipped += 1
                    continue
                metadata = item.get('metadata')
                if _meta_next_step(metadata) != TERMINAL:
                    skipped += 1
                    continue
                eligible[issue_id] = _summary(issue_id, head, runs_by_issue.get(issue_id, []),
                                              spend_by_issue.get(issue_id, 0), metadata)
    except _LedgerUnavailable as exc:
        return {'status': 'ledger-unavailable', 'error': str(exc)}
    except _SchemaError as exc:
        return {'status': 'schema-mismatch', 'error': str(exc)}
    except sqlite3.Error as exc:
        return {'status': 'ledger-unavailable', 'error': str(exc)}
    except OSError as exc:
        return {'status': 'ledger-unavailable', 'error': str(exc)}
    if not eligible:
        return {'status': 'ok', 'swept': 0, 'skipped': skipped}
    try:
        existing, raw = _read_summaries(summaries)
    except OSError as exc:
        return {'status': 'summary-unavailable', 'error': str(exc)}
    for issue_id, item in eligible.items():
        existing[issue_id] = item
    try:
        _atomic_write(summaries, [existing[k] for k in sorted(existing)], raw)
    except OSError as exc:
        return {'status': 'summary-unavailable', 'error': str(exc)}
    failures = []
    worktrees = homes = 0
    swept_issues = set()
    for issue_id, item in eligible.items():
        if not _still_eligible(ledger, repo, issue_id, item['delivery_head']):
            continue
        if _remove_tree(st / _worktree_name(issue_id), failures):
            worktrees += 1
            swept_issues.add(issue_id)
    _prune_worktrees(st, failures)
    for issue_id, item in eligible.items():
        if not _still_eligible(ledger, repo, issue_id, item['delivery_head']):
            continue
        for row in runs_by_issue.get(issue_id, []):
            for target in _home_dirs(st, row['id']):
                if _remove_tree(target, failures):
                    homes += 1
                    swept_issues.add(issue_id)
    candidates = list(st.glob('step-*.log')) + list(st.glob('step-*.jsonl'))
    logs = st / 'logs'
    if logs.is_dir():
        candidates += list(logs.glob('step-*.log')) + list(logs.glob('step-*.jsonl'))
    attributed = []
    unresolved = 0
    now = time.time()
    for path in candidates:
        issue_id = _transcript_issue(path, runs)
        if issue_id is None:
            unresolved += 1
            continue
        if issue_id not in eligible:
            continue
        try:
            age = now - path.stat().st_mtime
        except OSError:
            continue
        attributed.append((age, path, issue_id))
    attributed.sort(key=lambda item: item[0])
    for index, (age, path, issue_id) in enumerate(attributed):
        # keep_count wins over max_age: with keep_count set, the newest `kept` transcripts
        # survive regardless of age and max_age is not consulted; max_age binds only when
        # keep_count is absent. Pinned by test_keep_count_protects_newest_even_when_older_than_max_age.
        beyond_keep = kept is not None and index >= kept
        too_old = kept is None and max_age_value is not None and age > max_age_value
        if (beyond_keep or too_old) and _still_eligible(ledger, repo, issue_id,
                                                         eligible[issue_id]['delivery_head']):
            before = len(failures)
            _unlink(path, failures)
            if len(failures) == before:
                swept_issues.add(issue_id)
    result = {'status': 'partial' if failures else 'ok', 'swept': len(swept_issues),
              'eligible': len(eligible), 'skipped': skipped,
              'worktrees_removed': worktrees, 'homes_removed': homes,
              'unresolved_transcripts': unresolved}
    result['transcripts_eligible'] = len(attributed)
    if failures:
        result['failed'] = failures
    return result
