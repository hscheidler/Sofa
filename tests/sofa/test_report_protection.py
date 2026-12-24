'''Regression guards for the gateway-catalog provider normalisation in sofa.report.

Added by the protect-tests step for task sofa-c7becb0bb3ee932b8c17795edd300b82,
before the change exists. Each case pins one promised behaviour and carries the
mutation recorded for it in the protect step result. The implementing step may
not edit this file.
'''

import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import project_config, report

# Every `openrouter/` route of the installed gateway catalog (gateway/strata.yaml),
# keyed by model_name. `strata` is served by an `openrouter/` route too (the classification route was moved off the
# operator's local qwen host), so it maps to `openrouter` like the others.
EXPECTED_PROVIDERS = {
    'deepseek/deepseek-v4.1-flash-1214': 'openrouter',
    'subquadratic/subq-savant-1.5': 'openrouter',
}

# Unreadable catalog: the duplicate top-level key makes profile.load_yaml raise,
# which the helper must turn into an empty map.
DUPLICATE_KEY_CATALOG = '''\
model_list:
  - model_name: alpha
    litellm_params:
      model: openrouter/alpha
model_list:
  - model_name: beta
    litellm_params:
      model: openrouter/beta
'''


@contextlib.contextmanager
def _patched(name, value):
    '''Patch `name` on sofa.project_config and on sofa.report when the report
    module bound its own copy at import time, so either binding style is covered.'''
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(project_config, name, value))
        if hasattr(report, name):
            stack.enter_context(mock.patch.object(report, name, value))
        yield


@contextlib.contextmanager
def _ledger_db(rows, runs=()):
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / 'ledger.db'
        con = sqlite3.connect(db)
        try:
            con.execute('CREATE TABLE runs (state TEXT)')
            con.execute('CREATE TABLE requests (route TEXT, input INTEGER, output INTEGER, cost REAL)')
            con.executemany('INSERT INTO runs VALUES (?)', [(state,) for state in runs])
            con.executemany('INSERT INTO requests VALUES (?, ?, ?, ?)', rows)
            con.commit()
        finally:
            con.close()
        yield db


class _FakeStore:
    '''A store whose list()/ready() report no issues and no ready tasks.'''

    def list(self, **kw):
        return []

    def ready(self, **kw):
        return []


class UpstreamProviderTests(unittest.TestCase):
    def test_upstream_providers_maps_openrouter_aliases_from_the_installed_catalog(self):
        calls = []
        real = project_config.local_file

        def spy(folder, name):
            calls.append((Path(folder).name, name))
            return real(folder, name)

        with _patched('local_file', spy):
            first = report._upstream_providers()
        self.assertEqual(set(calls), {('gateway', 'strata.yaml')})
        self.assertEqual(first, EXPECTED_PROVIDERS)
        # Idempotent: a second call agrees with the first.
        self.assertEqual(report._upstream_providers(), EXPECTED_PROVIDERS)

    def test_upstream_providers_missing_or_unreadable_catalog_is_an_empty_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with _patched('SHARED', root):
                self.assertEqual(report._upstream_providers(), {})
            (root / 'gateway').mkdir()
            (root / 'gateway' / 'strata.yaml').write_text(DUPLICATE_KEY_CATALOG, encoding='utf-8')
            with _patched('SHARED', root):
                self.assertEqual(report._upstream_providers(), {})


class ProviderRewriteTests(unittest.TestCase):
    ROWS = [
        ('{"provider":"recorded-gw","model":"deepseek/deepseek-v4.1-flash-1214"}', 1, 2, 4.0),
        ('{"provider":"recorded-gw","model":"subquadratic/subq-savant-1.5"}', 1, 1, 2.0),
        ('{"provider":"recorded-gw","model":"totally/unknown-model"}', 0, 0, 1.0),
    ]

    def _build(self):
        with tempfile.TemporaryDirectory() as log_dir:
            with _ledger_db(self.ROWS) as db:
                return report.build(_FakeStore(), db, Path(log_dir), 'protection')

    def test_build_rewrites_known_alias_provider_to_openrouter(self):
        cost = self._build()['ledger']['cost']
        self.assertEqual(cost[0], {'provider': 'openrouter', 'model': 'deepseek/deepseek-v4.1-flash-1214',
                                   'requests': 1, 'tokens': 3, 'pico_usd': 4.0})

    def test_build_keeps_recorded_provider_for_unknown_alias(self):
        cost = self._build()['ledger']['cost']
        by_model = {row['model']: row['provider'] for row in cost}
        # A canonical installed route's recorded provider is rewritten to `openrouter`...
        self.assertEqual(by_model['subquadratic/subq-savant-1.5'], 'openrouter')
        # ...whereas an alias the catalogue does not know keeps whatever the run recorded.
        self.assertEqual(by_model['totally/unknown-model'], 'recorded-gw')


class LedgerContractTests(unittest.TestCase):
    def test_ledger_groups_recorded_route_columns_and_totals(self):
        rows = [
            ('{"provider":"litellm","model":"strata"}', 10, 20, 1.0),
            ('{"provider":"litellm","model":"gemma-4-31b-free"}', 5, 5, 2.0),
            ('{"provider":"litellm","model":"gemma-4-31b-free"}', 5, 5, 2.0),
            ('{"provider":null,"model":"orphan"}', None, 7, 3.0),
        ]
        with _ledger_db(rows, runs=('done', 'done', 'done', 'failed')) as db:
            ledger = report._ledger(db)
        self.assertEqual(ledger['runs'], {'done': 3, 'failed': 1})
        self.assertEqual(ledger['cost'], [
            {'provider': 'litellm', 'model': 'gemma-4-31b-free', 'requests': 2, 'tokens': 20, 'pico_usd': 4.0},
            {'provider': None, 'model': 'orphan', 'requests': 1, 'tokens': 0, 'pico_usd': 3.0},
            {'provider': 'litellm', 'model': 'strata', 'requests': 1, 'tokens': 30, 'pico_usd': 1.0},
        ])
        self.assertEqual(ledger['requests'], 4)
        self.assertEqual(ledger['spent_pico_usd'], 8.0)
