'''Bounded garbage collection for Sofa project state.'''
from __future__ import annotations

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


class _SchemaError(Exception):
    '''The ledger schema cannot supply a fact the summary must record.'''


def _rows(conn, sql, params=()):
    cur = conn.execute(sql, params)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def _columns(conn, table):
    return {r['name'] for r in _rows(conn, 'PRAGMA table_info(%s)' % table)}


def _connect(ledger):
    if ledger is None:
        return None, False
    if isinstance(ledger, sqlite3.Connection) or hasattr(ledger, 'execute'):
        return ledger, False
    if isinstance(ledger, (str, os.PathLike)):
        return sqlite3.connect(str(ledger)), True
    for attr in ('path', 'db_path', 'database', 'db'):
        value = getattr(ledger, attr, None)
        if isinstance(value, (str, os.PathLike)):
            return sqlite3.connect(str(value)), True
        if isinstance(value, sqlite3.Connection):
            return value, False
    value = getattr(ledger, 'conn', None)
    if isinstance(value, sqlite3.Connection):
        return value, False
    value = getattr(ledger, 'connection', None)
    if callable(value):
        return value(), False
    return None, False


def _meta_next_step(metadata):
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except ValueError:
            return None
    if not isinstance(metadata, dict):
        return None
    value = metadata.get('sofa.next_step')
    if value is None:
        sofa = metadata.get('sofa')
        if isinstance(sofa, dict):
            value = sofa.get('next_step')
    return value


def _closed(status):
    return isinstance(status, str) and status.lower() in {'closed', 'closed-successful'}


def _beads_state(repo, issue_id):
    try:
        from . import beads
    except Exception:
        return None, None
    for name in ('show', 'get_issue', 'read_issue'):
        fn = getattr(beads, name, None)
        if fn is None:
            continue
        for args in ((repo, issue_id), (issue_id,)):
            try:
                item = fn(*args)
            except TypeError:
                continue
            except Exception:
                break
            if isinstance(item, dict):
                return item.get('status'), item.get('metadata')
    return None, None


def _deliveries(conn):
    out = {}
    if not _columns(conn, 'deliveries'):
        # fail loudly: an absent table must not read as 'nothing accepted'
        raise _SchemaError('deliveries table missing')
    for row in _rows(conn, 'SELECT * FROM deliveries'):
        issue = row.get('issue_id') or row.get('issue')
        head = row.get('head') or row.get('delivery_head')
        if not issue or not head:
            continue
        accepted = row.get('accepted')
        status = row.get('status') or row.get('state')
        if accepted is not None:
            ok = str(accepted).lower() in {'1', 'true', 'yes', 'accepted'}
        elif status is not None:
            ok = str(status).lower() in {'accepted', 'delivered', 'merged', 'closed-successful'}
        else:
            ok = False
        if ok:
            out[issue] = head
    return out


def _issues(conn):
    out = {}
    if not _columns(conn, 'issues'):
        raise _SchemaError('issues table missing')
    for row in _rows(conn, 'SELECT * FROM issues'):
        issue = row.get('issue_id') or row.get('id')
        if issue:
            out[issue] = row
    return out


def _runs(conn):
    out = {}
    if not _columns(conn, 'runs'):
        raise _SchemaError('runs table missing')
    for row in _rows(conn, 'SELECT * FROM runs'):
        run = row.get('run_id') or row.get('id')
        if run:
            out[run] = row
    return out


def _spend(conn):
    out = {}
    columns = _columns(conn, 'requests')
    if not columns:
        raise _SchemaError('requests table missing')
    amount = 'amount' if 'amount' in columns else ('spend' if 'spend' in columns else None)
    if not amount:
        raise _SchemaError('requests table has no amount/spend column')
    if 'issue_id' not in columns:
        raise _SchemaError('requests table has no issue_id column')
    for row in _rows(conn, 'SELECT issue_id, %s AS amount FROM requests' % amount):
        issue = row.get('issue_id')
        if not issue:
            continue
        try:
            value = float(row.get('amount') or 0)
        except (TypeError, ValueError) as exc:
            # an unusable spend value must abort the sweep, never archive 0.0
            raise _SchemaError('requests amount is not numeric: %s' % exc) from exc
        out[issue] = out.get(issue, 0.0) + value
    return out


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
    '''fsync a directory so the replacing rename of the summary is durable.'''
    try:
        fd = os.open(str(directory), os.O_RDONLY)
    except OSError:
        # platform without directory fds: file fsync above still stands
        return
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
                fh.write(json.dumps(item, sort_keys=True) + chr(10))
            for line in raw:
                fh.write(line + chr(10))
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
                return row.get('issue_id')
    return None


def _home_dirs(st, run_id):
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
    if not path.is_dir():
        return
    try:
        shutil.rmtree(path)
    except OSError as exc:
        failures.append('%s: %s' % (path.name, exc))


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
    conn, owned = _connect(ledger)
    if conn is None:
        return {'status': 'ledger-unavailable'}
    try:
        try:
            deliveries = _deliveries(conn)
            issues = _issues(conn)
            runs = _runs(conn)
            spend = _spend(conn)
        except _SchemaError as exc:
            return {'status': 'schema-mismatch', 'error': str(exc)}
        except sqlite3.Error as exc:
            return {'status': 'ledger-unavailable', 'error': str(exc)}
        eligible = {}
        for issue_id, head in deliveries.items():
            row = issues.get(issue_id) or {}
            status, metadata = row.get('status'), row.get('metadata')
            if status is None or metadata is None:
                b_status, b_meta = _beads_state(repo, issue_id)
                status = status if status is not None else b_status
                metadata = metadata if metadata is not None else b_meta
            if not _closed(status) or _meta_next_step(metadata) != 'closed-successful':
                continue
            issue_runs = [r for r in runs.values() if r.get('issue_id') == issue_id]
            eligible[issue_id] = {
                'issue_id': issue_id,
                'terminal_state': 'closed-successful',
                'cost_band': next((r.get('cost_band') for r in issue_runs if r.get('cost_band')), None),
                'actual_spend': spend.get(issue_id, 0.0),
                'run_ids': sorted({r.get('run_id') for r in issue_runs if r.get('run_id')}),
                'step_run_ids': sorted({r.get('step_run_id') for r in issue_runs if r.get('step_run_id')}),
                'delivery_head': head,
                'swept_at': time.time(),
            }
        if not eligible:
            return {'status': 'ok', 'swept': 0}
        existing, raw = _read_summaries(summaries)
        for issue_id, item in eligible.items():
            existing[issue_id] = item
        # durable summary first: nothing below deletes until os.replace succeeds
        _atomic_write(summaries, [existing[k] for k in sorted(existing)], raw)
        failures = []
        for issue_id in eligible:
            digest = hashlib.sha256(issue_id.encode()).hexdigest()[:32]
            _remove_tree(st / ('task-' + digest), failures)
        _prune_worktrees(st, failures)
        for run_id, row in runs.items():
            if row.get('issue_id') in eligible:
                for target in _home_dirs(st, run_id):
                    _remove_tree(target, failures)
        candidates = list(st.glob('step-*.log')) + list(st.glob('step-*.jsonl'))
        logs = st / 'logs'
        if logs.is_dir():
            candidates += list(logs.glob('step-*.log')) + list(logs.glob('step-*.jsonl'))
        attributed = []
        now = time.time()
        for path in candidates:
            issue_id = _transcript_issue(path, runs)
            if issue_id not in eligible:
                continue
            try:
                age = now - path.stat().st_mtime
            except OSError:
                continue
            attributed.append((age, path))
        # youngest first: index order is what lets keep_count protect the newest N
        attributed.sort(key=lambda item: item[0])
        # One named predicate. Precedence: keep_count protects the newest N
        # whatever their age; max_age applies only when keep_count is absent;
        # both bounds absent already returned 'no-bounds' before any deletion.
        for index, (age, path) in enumerate(attributed):
            beyond_keep = kept is not None and index >= kept
            too_old = kept is None and max_age_value is not None and age > max_age_value
            if beyond_keep or too_old:
                _unlink(path, failures)
        result = {'status': 'partial' if failures else 'ok', 'swept': len(eligible)}
        result['transcripts_eligible'] = len(attributed)
        if failures:
            result['failed'] = failures
        return result
    finally:
        if owned:
            conn.close()
