"""A scientific_account job that authors its account in DAPPER 0.3.1, end to end and offline: the draft and lint tools
check it against the vendored 0.3.1 release, the gate mints and lints it with that release, and the deposit form is the
account as written (minted and checked, not converted), passing the deposit screen."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from reveal_backend.evidence_package import canonical_json

VERSION = '0.3.1'


def draft03(run, proposition_id, gap_id):
    """run.draft's sources and evidence, written as a 0.3 account: framed by the question and a Hypothesis, with a
    causal model of two variables and one link, a Claim on the requester's claim and one on the link, a gap on the link
    and an experiment that would close it."""
    document = run.draft(proposition_id, gap_id)
    account = document['scientific_accounts'][0]
    account.pop('framing', None)
    # No Claim carries a score or assesses a RESULT: the skill's rule makes it an APPRAISAL.
    account.update(account_kind='APPRAISAL', framing=[gap_id, 'urn:draft:hypothesis-1'], explanatory_model='urn:draft:graph-1',
                   component_claims=['urn:draft:claim-1', 'urn:draft:claim-2'], conclusion_claims=['urn:draft:claim-2'],
                   identified_gaps=['urn:draft:gap-1'], proposed_experiments=['urn:draft:experiment-1'])
    mouse = [{'context_type': 'OrganismContext', 'organism': 'NCBITaxon:10090'}]
    human_liver = [{'context_type': 'OrganismContext', 'organism': 'NCBITaxon:9606'},
                   {'context_type': 'TissueContext', 'tissue': 'UBERON:0002107'}]
    document['causal_variables'] = [
        {'id': 'urn:draft:var-lepr', 'description': 'LEPR signalling activity in hepatocytes', 'entity': 'HGNC.SYMBOL:LEPR', 'aspect': 'ACTIVITY'},
        {'id': 'urn:draft:var-insulin', 'description': 'Hepatic insulin receptor signalling', 'entity': 'GO:0008286', 'aspect': 'RATE'}]
    document['causal_links'] = [
        {'id': 'urn:draft:link-1', 'statement': 'Lower hepatocyte LEPR activity lowers hepatic insulin receptor signalling.',
         'relation_kind': 'CAUSATION', 'cause': 'urn:draft:var-lepr', 'effect': 'urn:draft:var-insulin',
         'causal_relation': 'CONTRIBUTES_TO', 'effect_direction': 'INCREASES', 'contexts': human_liver}]
    document['causal_graphs'] = [
        {'id': 'urn:draft:graph-1', 'description': 'Hepatocyte LEPR sustains hepatic insulin signalling.',
         'variables': ['urn:draft:var-lepr', 'urn:draft:var-insulin'],
         'links': [{'link': 'urn:draft:link-1', 'link_type': 'INDIRECT_UNKNOWN_INTERMEDIATES'}]}]
    document['propositions'] = [
        {'id': 'urn:draft:prop-hypothesis', 'statement': 'Hepatocyte LEPR loss lowers hepatic insulin signalling and so causes insulin resistance.',
         'relation_kind': 'CAUSATION', 'proposition_kind': 'BIOLOGICAL_INTERPRETATION', 'explanatory_model': 'urn:draft:graph-1'}]
    document['hypotheses'] = [{'id': 'urn:draft:hypothesis-1', 'proposition': 'urn:draft:prop-hypothesis'}]
    document['knowledge_gaps'] = [
        {'id': 'urn:draft:gap-1', 'text': 'Does LEPR act on insulin signalling in human hepatocytes?',
         'gap_description': 'Only mouse knockouts link LEPR to hepatic insulin signalling.', 'gap_kind': 'KNOWLEDGE_GAP',
         'concerns': ['urn:draft:link-1']}]
    for item in document['evidence_items']:
        item.update(evidence_design='EXPERIMENTAL_INTERVENTION', contexts=mouse)
    on_link = {**document['evidence_items'][0], 'id': 'urn:draft:evidence-3', 'target_proposition': 'urn:draft:link-1',
               'measured_variables': ['urn:draft:var-lepr', 'urn:draft:var-insulin'],
               'explanation': 'A mouse hepatocyte knockout lowers insulin signalling: the link, shown in another organism.'}
    document['evidence_items'].append(on_link)
    document['claims'][0]['evidence_basis'] = 'BY_ANALOGY'
    document['claims'].append({'id': 'urn:draft:claim-2', 'proposition': 'urn:draft:link-1', 'direction': 'SUPPORTS',
                               'evidence_basis': 'BY_ANALOGY', 'status': 'proposed',
                               'statement': 'Shown in mouse hepatocytes only; untested in human liver.',
                               'has_evidence': ['urn:draft:evidence-3']})
    document['causal_estimands'] = [
        {'id': 'urn:draft:estimand-1', 'statement': 'In human hepatocytes, the average effect of knocking down LEPR rather than not on insulin receptor signalling.',
         'relation_kind': 'CAUSATION', 'estimand_kind': 'AVERAGE_EFFECT', 'explanatory_model': 'urn:draft:graph-1',
         'treatment': 'urn:draft:var-lepr', 'outcome': 'urn:draft:var-insulin', 'predicted_change': 'DECREASES', 'effect_scale': 'DIFFERENCE',
         'interventions': [{'variable': 'urn:draft:var-lepr', 'value': 'knocked down', 'reference_value': 'control'}]}]
    document['discriminating_experiments'] = [
        {'id': 'urn:draft:experiment-1', 'description': 'LEPR knockdown in primary human hepatocytes, with a scrambled control; read out insulin-stimulated AKT phosphorylation.',
         'tests': ['urn:draft:link-1'], 'addresses_gaps': ['urn:draft:gap-1'], 'evidence_design': 'EXPERIMENTAL_INTERVENTION',
         'estimands': ['urn:draft:estimand-1'],
         'predictions': [{'estimand': 'urn:draft:estimand-1', 'proposition': 'urn:draft:link-1', 'predicted_change': 'DECREASES'},
                         {'estimand': 'urn:draft:estimand-1', 'proposition': 'urn:draft:link-1', 'proposition_holds': False, 'predicted_change': 'NO_CHANGE'}],
         'contexts': human_liver}]
    return document


class Dapper03AccountJobTests(unittest.TestCase):
    def test_a_03_account_is_drafted_linted_accepted_and_deposited_as_written(self):
        from reveal_backend import account_deposit, agent_account, box_agent, box_remote
        from reveal_backend.box_mcp import Ledger
        import test_source_evidence as run
        lock = Path(account_deposit.__file__).resolve().parents[2] / 'agent-runtime/dapper-release.json'
        claim_text = 'Loss of hepatocyte LEPR reduces hepatic insulin signalling.'
        with patch.dict(os.environ, {'REVEAL_ACCOUNT_DAPPER_VERSION': VERSION}):
            account = agent_account.build('Does loss of LEPR signalling cause hepatic insulin resistance?',
                                          [box_agent.claim_entry({'statement': claim_text})])
        self.assertEqual(account['dapper_version'], VERSION)
        box_agent.validate_account({'deliverable': 'scientific_account', 'account': account})
        gap_id, proposition_id = account['package']['selection']['knowledge_gap_id'], account['claims'][0]['proposition_id']
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory); state = base / 'state'; output = base / 'output'
            state.mkdir(); output.mkdir()
            package_path = base / 'evidence-package.json'; package_path.write_bytes(canonical_json(account['package']))
            attribution = {'organizations': [{'id': 'urn:reveal:runtime:executor', 'name': 'REVEAL Mechanisms runtime executor'}],
                           'activities': [{'id': 'urn:reveal:runtime:execution:job:1', 'name': 'Claude Code research execution',
                                           'command': 'reveal Box scientific-account authoring', 'software_name': 'Claude Code'}]}
            (state / 'runtime.json').write_bytes(canonical_json({
                'dapper_root': str(account_deposit.DEPOSIT_VENDOR), 'dapper_lock': str(lock), 'account_dapper': VERSION,
                'evidence_package': str(package_path), 'deliverable': 'scientific_account', 'draft_attribution': attribution}))
            ledger = Ledger(state / 'ledger', 'account-job', 1)
            run.save_sources(output, ledger)
            document = draft03(run, proposition_id, gap_id)
            with patch.object(box_remote, 'BASE', base), patch.object(box_remote, 'STATE', state), patch.object(box_remote, 'OUTPUT', output), \
                    patch.object(box_remote.pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid())):
                tools = box_remote.agent_tools([], ledger, {'limits': {'tool_calls': 30}}, account_dapper=VERSION,
                                               lint=lambda filename: box_remote.lint_tool(filename, ledger), write_draft=box_remote.write_draft_tool)
                offered = json.dumps(tools.definitions())
                self.assertIn('causal_links', offered); self.assertIn('DAPPER ' + VERSION, offered); self.assertIn('account_kind', offered)
                saved = tools.call('write_account_draft', {'filename': 'account-1.json', 'document': document})
                self.assertFalse(saved.get('isError'), saved)
                report = json.loads(tools.call('lint_account', {'filename': 'account-1.json'})['content'][0]['text'])
                self.assertTrue(report['valid'], report.get('findings'))
                # A 0.2 field is refused by the 0.3 structure check.
                old = json.loads(json.dumps(document)); old['scientific_accounts'][0]['question'] = gap_id
                refused = tools.call('write_account_draft', {'filename': 'account-1.json', 'document': old})
                self.assertTrue(refused.get('isError'))
                # 0.3.1 requires account_kind: an account without one is refused when it is saved.
                unkinded = json.loads(json.dumps(document)); del unkinded['scientific_accounts'][0]['account_kind']
                refused = tools.call('write_account_draft', {'filename': 'account-1.json', 'document': unkinded})
                self.assertTrue(refused.get('isError')); self.assertIn('account_kind', json.dumps(refused))
                # ...and so when the saved draft is edited to drop it, which the agent may do: lint refuses it too.
                tools.call('write_account_draft', {'filename': 'account-1.json', 'document': document})
                saved_path = output / 'account-1.json'
                edited = json.loads(saved_path.read_text()); del edited['scientific_accounts'][0]['account_kind']
                saved_path.write_text(json.dumps(edited))
                report = json.loads(tools.call('lint_account', {'filename': 'account-1.json'})['content'][0]['text'])
                self.assertFalse(report['valid']); self.assertIn('account_kind', json.dumps(report['findings']))
                # A describing kind holds no Claims: DAPPER's checks refuse it.
                display = json.loads(json.dumps(document)); display['scientific_accounts'][0]['account_kind'] = 'DISPLAY'
                refused = tools.call('write_account_draft', {'filename': 'account-1.json', 'document': display})
                self.assertTrue(refused.get('isError'))
                self.assertEqual([(f['check'], f['where']) for f in refused['structuredContent']['findings']],
                                 [('scientific-content', 'scientific_accounts[0]')])
                tools.call('write_account_draft', {'filename': 'account-1.json', 'document': document})
            ledger.freeze()
            requester = {'user_id': '11111111-1111-4111-8111-111111111111', 'principal_kind': 'registered', 'display_name': 'Test Requester',
                         'orcid': None, 'orcid_authenticated': False}
            work = base / 'work'; work.mkdir()
            captured = SimpleNamespace(account_paths=(output / 'account-1.json',), ledger_manifest_path=state / 'ledger/manifest.json')
            record = agent_account.accept(work, {'id': 'account-job'}, 1, account, requester, captured, output)
            data, _ = agent_account.stored(work, record)
            deposited = json.loads(data)
            self.assertEqual(record['dapper_version'], VERSION)
            self.assertNotIn('causal_steps', deposited)                                      # written in 0.3, not converted
            self.assertEqual((record['screen']['outcome'], record['screen']['check']), ('passed', None))
            self.assertNotIn('urn:draft', data.decode()); self.assertNotIn('urn:reveal', data.decode())
            account_node = deposited['scientific_accounts'][0]
            self.assertEqual(account_node['framing'][0], gap_id)
            self.assertEqual([len(deposited[group]) for group in ('causal_variables', 'causal_links', 'causal_graphs', 'hypotheses',
                                                                  'discriminating_experiments', 'causal_estimands')], [2, 1, 1, 1, 1, 1])
            link = deposited['causal_links'][0]
            self.assertEqual({v['id']: v['aspect'] for v in deposited['causal_variables']}[link['cause']], 'ACTIVITY')
            experiment = deposited['discriminating_experiments'][0]
            self.assertEqual(experiment['tests'], [link['id']])
            gaps = {node['id']: node for node in deposited['knowledge_gaps']}
            self.assertEqual(gaps[experiment['addresses_gaps'][0]]['concerns'], [link['id']])
            self.assertEqual({claim['proposition'] for claim in deposited['claims']} - {proposition_id}, {link['id']})
            self.assertEqual(record['requested_claims'][0]['assessed'], True)


if __name__ == '__main__':
    unittest.main()
