"""The generated API contract (api/openapi.json) carries the DAPPER 0.3.1 schemas with their own rules.

A ScientificAccount must say its account_kind, and a ClaimScore needs a value or one of its statistics. A class's
"at least one of these" rule is kept inside allOf, so the generated TypeScript types keep every property.
Regenerate the contract with scripts/build_openapi.py after changing them.
"""
import json
import sys
import unittest

from jsonschema import Draft202012Validator

from reveal_backend.runtime_config import ROOT

CONTRACT = json.loads((ROOT / 'api/openapi.json').read_text())
SCHEMAS = CONTRACT['components']['schemas']
ACCOUNT = {'id': 'dapper:ScientificAccount.' + 'A' * 32, 'framing': ['dapper:KnowledgeGap.' + 'G' * 32],
           'component_claims': ['dapper:Claim.' + 'C' * 32], 'was_generated_by': 'dapper:Activity.' + 'J' * 32,
           'was_attributed_to': ['dapper:Agent.' + 'R' * 32]}
SCORE = {'id': 'dapper:ClaimScore.' + 'S' * 32, 'interpretation': 'Difference in glucose output between knockout and control mice.'}


def errors(value, name):
    return [error.message for error in Draft202012Validator({'$ref': '#/components/schemas/' + name, **CONTRACT}).iter_errors(value)]


class DapperContractTests(unittest.TestCase):
    def test_the_contract_is_built_from_dapper_0_3_1(self):
        snapshot = json.loads((ROOT / 'data/dapper/0.3.1/snapshot.json').read_text())
        self.assertEqual(json.loads((ROOT / 'api/manifest.json').read_text())['dapper_snapshot_sha256'], snapshot['snapshot_sha256'])

    def test_an_account_must_say_its_kind(self):
        self.assertTrue(any('account_kind' in message for message in errors(ACCOUNT, 'DapperScientificAccount')))
        self.assertEqual(errors({**ACCOUNT, 'account_kind': 'REPORT'}, 'DapperScientificAccount'), [])
        self.assertTrue(errors({**ACCOUNT, 'account_kind': 'ESSAY'}, 'DapperScientificAccount'))

    def test_a_score_needs_a_value_or_a_statistic(self):
        self.assertEqual(errors({**SCORE, 'p_value': 0.001}, 'DapperClaimScore'), [])
        self.assertEqual(errors({**SCORE, 'value': 0.25, 'metric': 'loading', 'score_kind': 'LOADING'}, 'DapperClaimScore'), [])
        self.assertTrue(errors(SCORE, 'DapperClaimScore'))
        self.assertTrue(errors({**SCORE, 'value': 0.25}, 'DapperClaimScore'))          # a value needs its metric and kind

    def test_no_schema_puts_an_any_of_beside_its_properties(self):
        # openapi-typescript would read such an anyOf as a union of its branches alone, dropping every property.
        self.assertEqual([name for name, schema in SCHEMAS.items() if 'anyOf' in schema and 'properties' in schema], [])
        for name in ('DapperClaimScore', 'DapperQuantityValue', 'DapperValueDerivation', 'PackageClaimScore'):
            self.assertTrue(any('anyOf' in rule for rule in SCHEMAS[name]['allOf']), name)

    def test_only_a_rule_over_declared_slots_is_moved(self):
        sys.path.insert(0, str(ROOT / 'scripts'))
        try:
            from build_openapi import any_of_in_all_of
        finally:
            sys.path.remove(str(ROOT / 'scripts'))
        rule = {'type': 'object', 'properties': {'a': {}, 'b': {}}, 'anyOf': [{'required': ['a']}, {'required': ['b']}]}
        self.assertEqual(any_of_in_all_of(rule), {'type': 'object', 'properties': {'a': {}, 'b': {}},
                                                  'allOf': [{'anyOf': [{'required': ['a']}, {'required': ['b']}]}]})
        union = {'anyOf': [{'type': 'string'}, {'type': 'null'}]}
        self.assertIs(any_of_in_all_of(union), union)
        with self.assertRaises(AssertionError):
            any_of_in_all_of({'properties': {'a': {}}, 'anyOf': [{'required': ['c']}]})
