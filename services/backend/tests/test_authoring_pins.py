"""Frozen v2 contract bytes win over later deployment prose; no remote clone."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from reveal_backend.dapper_release import prepare_agent_workspace
from reveal_backend.dispatch_view import (CLAIM_STRUCTURE_PATH, KIT_V2, KIT_V3, KIT_V3_1, KIT_V4, KIT_V5, QUOTE_WORDING, file_input_manifest, pinned_claim_structure_sha256,
                                          pinned_contract_sha256, pinned_kit_version, pinned_skeleton_sha256, research_prompt, validate_file_input)
from reveal_backend.authoring_contract import SKELETON_PATH
from reveal_backend.evidence_package import canonical_json, EvidenceBuildError, sha256
from reveal_backend.research_seed import prepare_research_seed
from reveal_backend.runtime_config import ROOT
import test_research_data as research_fixtures


class AuthoringPinTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        runtime, frozen, binding = research_fixtures.SeedTests().inputs()
        self.built = prepare_research_seed(frozen, binding, dapper=runtime, project_root=ROOT,
                                           output=self.root/'seed')
        self.package = self.root/'seed/evidence-package.json'
        self.lock = ROOT/'services/backend/agent-runtime/dapper-release.json'

    def changed_runtime(self):
        original = Path.read_bytes
        changed = {ROOT/'docs/authoring-contract.md': b'A later deployment changed the scientific instructions.\n',
            ROOT/CLAIM_STRUCTURE_PATH: b'A later deployment changed the claim structure.\n',
            ROOT/'services/backend/agent-skills/construct-scientific-account/SKILL.md': b'A later deployment skill.\n',
            ROOT/'services/backend/agent-runtime/authoring-schema-excerpt.yaml': b'changed: schema\n',
            ROOT/'services/backend/agent-runtime/authoring-skeleton.json': b'{"changed":true}\n',
            ROOT/'services/backend/agent-runtime/authoring-examples.json': b'{"changed":true}\n'}
        return patch.object(Path, 'read_bytes', lambda path: changed.get(path.resolve(), original(path)))

    def test_frozen_contract_hash_generates_same_prompt_after_runtime_prose_changes(self):
        raw = self.package.read_bytes()
        manifest = file_input_manifest(raw)
        contract = pinned_contract_sha256(self.built.package)
        with self.changed_runtime():
            self.assertEqual(file_input_manifest(raw), manifest)
            prompt = research_prompt([], progressive=True, contract_sha256=contract, skeleton_sha256=pinned_skeleton_sha256(self.built.package),
                                     claim_structure_sha256=pinned_claim_structure_sha256(self.built.package), kit_version=pinned_kit_version(self.built.package))
            validate_file_input(raw, manifest, prompt)
            self.assertIn(contract, prompt)
            self.assertIn(pinned_claim_structure_sha256(self.built.package), prompt)

    def test_bootstrap_uses_exact_pinned_docs_skills_schema_and_examples(self):
        with self.changed_runtime(), patch('reveal_backend.dapper_release.clone_release', return_value={'commit':'isolated-fixture'}), \
                patch('reveal_backend.dapper_release.version', return_value='1.11.1'):
            runtime = prepare_agent_workspace(self.root/'workspace', ROOT, self.package, self.lock)
        work = Path(runtime['working_directory'])
        for entry in self.built.package['authoring_kit']['files']:
            if entry['path'].endswith('.md') or entry['path'].startswith('input/package-sections/'):
                source = self.built.package['source_artifacts'][entry['artifact_id']]
                self.assertEqual((work/entry['path']).read_bytes(), self.built.files[source['path']])
        self.assertEqual(runtime['authoring_instructions']['source'], 'frozen authoring kit')
        self.assertEqual(runtime['authoring_instructions']['updates_from_package'], [])
        pinned_skill = (work/'services/backend/agent-skills/construct-scientific-account/SKILL.md').read_text()
        self.assertEqual((work/'.claude/skills/construct-scientific-account/SKILL.md').read_text(),
                         pinned_skill.replace('../../../../docs/', '../../../docs/'))
        self.assertEqual(sha256((work/'docs/authoring-contract.md').read_bytes()), pinned_contract_sha256(self.built.package))
        self.assertEqual(sha256((work/SKELETON_PATH).read_bytes()),pinned_skeleton_sha256(self.built.package))

    def test_new_skeleton_is_instruction_only_and_prompt_requires_early_draft(self):
        import json
        from jsonschema import Draft202012Validator
        from reveal_backend.research_seed import validate_seed_shape
        validate_seed_shape(self.built.package,self.package.parent)
        schema=json.loads((ROOT/'schema/evidence-package.schema.json').read_bytes())
        authoring_schema=schema['$defs']['EPAuthoring']
        self.assertEqual(set(self.built.package['authoring']),set(authoring_schema['properties']))
        # Seeds use the existing research-seed builder pin rather than the
        # eager package's evidence-builder pin. Validate the new reference
        # against the unchanged canonical wire type, plus seed shape above.
        Draft202012Validator({'$defs':schema['$defs'],**authoring_schema['properties']['references']}).validate(self.built.package['authoring']['references'])
        pin=pinned_skeleton_sha256(self.built.package)
        source=self.built.package['source_artifacts']['authoring-skeleton']
        self.assertNotIn(source['dapper_file_id'],self.built.package['eligible_source_ids'])
        self.assertNotIn(source['dapper_file_id'],self.built.package['cfde_source_ids'])
        for progressive in (False,True):
            prompt=research_prompt([],progressive=progressive,skeleton_sha256=pin)
            self.assertIn(SKELETON_PATH,prompt);self.assertIn(pin,prompt)
            self.assertIn('first third',prompt);self.assertIn('"target_proposition"',prompt)
            self.assertIn('"proposition"',prompt);self.assertIn('"direction"',prompt)
            self.assertIn('"framing"',prompt);self.assertIn('"was_derived_from"',prompt)
            self.assertNotIn('SKILL.md and relevant pinned schema only as needed',prompt)

    def test_historical_kit_does_not_receive_current_skeleton(self):
        import json
        package=self.built.package
        package['authoring']['references']=[entry for entry in package['authoring']['references'] if entry['path']!=SKELETON_PATH]
        package['authoring_kit']['files']=[entry for entry in package['authoring_kit']['files'] if entry['path']!=SKELETON_PATH]
        package['authoring_kit']['kit_sha256']=sha256(canonical_json(package['authoring_kit']['files']))
        self.package.write_bytes(canonical_json(package))
        self.assertIsNone(pinned_skeleton_sha256(package))
        with patch('reveal_backend.dapper_release.clone_release',return_value={'commit':'isolated-fixture'}),patch('reveal_backend.dapper_release.version',return_value='1.11.1'):
            runtime=prepare_agent_workspace(self.root/'historical-workspace',ROOT,self.package,self.lock)
        work=Path(runtime['working_directory'])
        self.assertFalse((work/SKELETON_PATH).exists())
        self.assertFalse((work/'services/backend/agent-runtime/authoring-skeleton.json').exists())

    def test_skeleton_reference_and_source_tampering_fail_closed(self):
        from copy import deepcopy
        for mode in ('reference','source','missing'):
            package=deepcopy(self.built.package)
            if mode=='reference':
                next(entry for entry in package['authoring']['references'] if entry['path']==SKELETON_PATH)['sha256']='f'*64
            elif mode=='source':package['source_artifacts']['authoring-skeleton']['sha256']='f'*64
            else:
                package['authoring_kit']['files']=[entry for entry in package['authoring_kit']['files'] if entry['path']!=SKELETON_PATH]
                package['authoring_kit']['kit_sha256']=sha256(canonical_json(package['authoring_kit']['files']))
            with self.subTest(mode=mode),self.assertRaises(EvidenceBuildError):pinned_skeleton_sha256(package)

    def test_historical_prompts_without_skeleton_pin_retain_exact_bytes(self):
        hashes={(False,False):'58e7a4f06df1901ea01c905776dc0a207e013613e00ddc97c9a04ae77fede4c7',
                (False,True):'2acd3f123a275648a880bdb7a89e040f6945676c4e468381cc6e6f121a673c8d',
                (True,False):'6eaf70b13d533b701122d1e5d5344fd78b3879967dc32e0e6c4053b242a24916',
                (True,True):'bf52608778488a74de11f9d014744f30594f46213e2bc355267ed87f47f108e0'}
        for (progressive,graph),expected in hashes.items():
            prompt=research_prompt(['prokn'] if graph else [],progressive=progressive,
                contract_sha256='f82a9c846c6f2681851ed9fa41f7845619d5a261dde88d46bf77460a6285c50c')
            self.assertEqual(sha256(prompt.encode()),expected)

    def frozen_kit(self, version, *, drop_claim_structure):
        """The built seed rewritten as an older (v2) or damaged frozen kit, published to its package path."""
        package = self.built.package
        if drop_claim_structure:
            for entries in (package['authoring']['references'], package['authoring_kit']['files']):
                entries[:] = [entry for entry in entries if entry['path'] != CLAIM_STRUCTURE_PATH]
        package['authoring_kit'].update(version=version, kit_sha256=sha256(canonical_json(package['authoring_kit']['files'])))
        self.package.write_bytes(canonical_json(package))
        return package

    def workspace(self, name):
        with self.changed_runtime(), patch('reveal_backend.dapper_release.clone_release', return_value={'commit':'isolated-fixture'}), \
                patch('reveal_backend.dapper_release.version', return_value='1.11.1'):
            return Path(prepare_agent_workspace(self.root/name, ROOT, self.package, self.lock)['working_directory'])

    def test_new_seed_pins_claim_structure_reference_prefixes_and_prompt(self):
        from reveal_backend.research_seed import CLAIM_PREFIXES
        package = self.built.package
        self.assertEqual(package['authoring_kit']['version'], KIT_V5)
        self.assertEqual(pinned_kit_version(package), KIT_V5)
        pin = pinned_claim_structure_sha256(package)
        self.assertEqual(pin, sha256((ROOT/CLAIM_STRUCTURE_PATH).read_bytes()))
        self.assertIn(CLAIM_STRUCTURE_PATH, [entry['path'] for entry in package['authoring']['references']])
        for prefixes in (package['prefixes'], package['dapper_context']['prefixes']):
            self.assertEqual({name: prefixes[name] for name in CLAIM_PREFIXES}, CLAIM_PREFIXES)
        skeleton = pinned_skeleton_sha256(package)
        for progressive in (False, True):
            prompt = research_prompt([], progressive=progressive, skeleton_sha256=skeleton, claim_structure_sha256=pin, kit_version=KIT_V5)
            self.assertIn(CLAIM_STRUCTURE_PATH + ' (SHA-256 ' + pin + ')', prompt)
            self.assertIn('atomic RESULT Claim: a Proposition with subject_entity, relation and object_entity', prompt)
            self.assertIn('through EvidenceItem.source_claims', prompt)
            self.assertIn('has_score referencing claim_scores', prompt)
            self.assertIn('copy the source row or passage verbatim into snippet, and say in context what you asked', prompt)
            self.assertIn('Soft targets, not quotas', prompt)
            self.assertNotIn('separate source-result Claims are optional', prompt)
            self.assertNotIn('a Claim per row', prompt)
            v4 = research_prompt([], progressive=progressive, skeleton_sha256=skeleton, claim_structure_sha256=pin, kit_version=KIT_V4)
            self.assertIn('put the exact locator in EvidenceItem.context', v4)

            # v4: the release gene set-trait betas and factor-trait links, their exclusions and the posterior-probability kind.
            for text in ('gene set–trait or factor–trait fact', 'get_trait_gene_sets and get_gene_set_traits', 'get_factor_trait_links and get_trait_factor_links',
                         'beta_uncorrected of exactly 0', 'without a KPN trait id', "within the factor's fit", 'EFFECT_ESTIMATE|POSTERIOR_PROBABILITY'):
                self.assertIn(text, prompt)
            self.assertNotIn('trace_provenance', prompt)
        work = self.workspace('v4-workspace')
        source = package['source_artifacts'][next(entry['artifact_id'] for entry in package['authoring_kit']['files'] if entry['path'] == CLAIM_STRUCTURE_PATH)]
        self.assertEqual((work/CLAIM_STRUCTURE_PATH).read_bytes(), self.built.files[source['path']])


    V4_PROMPTS = {(False, False, False): '4653b6024391b0e4f8fd159205b9e42db1ab10129dadfe1f52313c8b2956c7fb',
                  (False, True, False): '8040136d34b03f165b6f53d8a5f7145c30712c19bbab0a0854958e39d67a5371',
                  (True, False, False): '10251fa21f19924e4c8224d158943eb8d404e5695d7edf252c1704a364f5734c',
                  (True, False, True): '10c78edbe97e99c24904cb444438e710b25b752025eaf85918d3e8151e7dff59',
                  (True, True, False): 'dabab255ad8fe60616d37daed922aca0211c89041e6ccc172f4767a42d138b21',
                  (True, True, True): '2875a2043b5a6765995ca4ba00358ffa44d48b8afeb4be9cd0a8799ee5c504a6'}

    def test_v4_kit_keeps_its_exact_prompt_bytes_and_v5_asks_for_no_file_checksum_or_locator(self):
        # v4 prompts as generated before the v5 kit existed: a frozen v4 dispatch validates against these bytes.
        arguments = dict(skeleton_sha256='e'*64, claim_structure_sha256='c'*64,
                         contract_sha256='f82a9c846c6f2681851ed9fa41f7845619d5a261dde88d46bf77460a6285c50c')
        every_v4 = ''
        for (progressive, graph, audit), expected in self.V4_PROMPTS.items():
            v4 = research_prompt(['prokn'] if graph else [], kit_version=KIT_V4, progressive=progressive, lightning_audit=audit, **arguments)
            self.assertEqual(sha256(v4.encode()), expected)
            every_v4 += v4
            v5 = research_prompt(['prokn'] if graph else [], kit_version=KIT_V5, progressive=progressive, lightning_audit=audit,
                                 feedback=['Reviewer feedback is passed through as written: File, locator.'], **arguments)
            self.assertNotEqual(sha256(v5.encode()), expected)
            self.assertTrue(v5.count('Reviewer feedback is passed through as written: File, locator.') == 1)
            authored = v5.replace('Reviewer feedback is passed through as written: File, locator.', '')
            # The author is never told to track a source File, a checksum, a locator or the ledger. What is left names
            # the reading tool's own arguments (the eager reader) and the GeneSet, a scientific object.
            for banned in ('TRUSTED_CAPTURE_FILE_ID', 'EXACT_CAPTURE_LOCATOR', 'capture descriptor', 'source-File', 'source Files',
                           'captured Files', 'source locator', 'exact locator', 'evidence File', 'extraction File', 'ledger records'):
                self.assertNotIn(banned, authored)
            self.assertEqual(authored.count('was_derived_from'), 1 if 'has_score referencing claim_scores' in authored else 0)
            self.assertIn('list the exact trusted GeneSet in was_derived_from', authored)
            self.assertIn('"snippet":"VERBATIM_SOURCE_ROW_OR_PASSAGE"', authored)
        # Every v5 rewording replaces text a v4 prompt really contains, so none has gone stale.
        for old, new in QUOTE_WORDING:
            self.assertIn(old, every_v4)
            self.assertNotIn(old, new)

    # The QA release branch has no v4: its quotation kit is v3.1. The same hashes are pinned there, so the name means
    # one prompt on both branches and a seed frozen on QA still validates when this branch is released.
    V3_1_PROMPTS = {(False, False, False): 'e2891ee71154ef64c4bcc3e37566f25fca7694bd0c4336ba2c40c251b9764cf2',
                    (False, True, False): 'c7f206264bf78f61879fe96d049c7a625e36aaff3308b0df3e2195d1e99a94cd',
                    (True, False, False): '76beafd09a6dc9ba938e2d2cc79065c53e7b26458971f19953600a465ddd4241',
                    (True, False, True): '3854d35b88172fccc6195252755be2186293a21a8967ccb085e859308179f99f',
                    (True, True, False): '94d6c1e9948bf9a930ce1c277059e64796e951d1c96f5e419c6f2a48cc6c1145',
                    (True, True, True): '482ac676bd6d5b4798b212380d10baed22a92ec64da21854bf7e4b6465a425d2'}

    def test_v3_1_kit_is_the_v3_prompt_citing_by_quotation_with_the_bytes_the_release_branch_pins(self):
        arguments = dict(skeleton_sha256='e'*64, claim_structure_sha256='c'*64,
                         contract_sha256='f82a9c846c6f2681851ed9fa41f7845619d5a261dde88d46bf77460a6285c50c')
        for (progressive, graph, audit), expected in self.V3_1_PROMPTS.items():
            prompt = research_prompt(['prokn'] if graph else [], kit_version=KIT_V3_1, progressive=progressive, lightning_audit=audit, **arguments)
            self.assertEqual(sha256(prompt.encode()), expected)
            self.assertNotIn('get_trait_gene_sets', prompt)                  # no v4 release tools
            self.assertIn('"snippet":"VERBATIM_SOURCE_ROW_OR_PASSAGE"', prompt)

    def test_v2_kit_still_installs_without_the_reference_and_keeps_exact_prompt_bytes(self):
        package = self.frozen_kit(KIT_V2, drop_claim_structure=True)
        self.assertIsNone(pinned_claim_structure_sha256(package))
        self.assertIsNotNone(pinned_skeleton_sha256(package))
        work = self.workspace('v2-workspace')
        self.assertFalse((work/CLAIM_STRUCTURE_PATH).exists())
        self.assertTrue((work/'docs/authoring-contract.md').exists())
        raw = self.package.read_bytes(); manifest = file_input_manifest(raw)
        validate_file_input(raw, manifest, research_prompt([], progressive=True, contract_sha256=pinned_contract_sha256(package),
                                                           skeleton_sha256=pinned_skeleton_sha256(package)))
        # v2 prompts with a skeleton pin, as generated before the claim-structure guidance existed.
        hashes={(False,False):'3fa8e82e26a1d7fd17c9ff3749c258c774602d237599bf2181d527c6d996accf',
                (False,True):'1feeddd4e72a9c61b85ee052c1cdd0e1057a4c23205c5838e8db58355e33b946',
                (True,False):'95be78cb7e2f5f6f9d735246147299c194fa08a92ee52dc7b4a020f66e34c599',
                (True,True):'158196711abe6ea40fc4f38d28cf7b3aeb40df789a40aab33fac9e5033ee7d41'}
        for (progressive,graph),expected in hashes.items():
            prompt=research_prompt(['prokn'] if graph else [],progressive=progressive,skeleton_sha256='e'*64,
                contract_sha256='f82a9c846c6f2681851ed9fa41f7845619d5a261dde88d46bf77460a6285c50c')
            self.assertEqual(sha256(prompt.encode()),expected)

    def test_v3_kit_keeps_its_exact_prompt_bytes(self):
        # v3 prompts (claim-structure pin, no release families), as generated before the v4 kit existed.
        hashes = {(False, False): 'e1ef9937ae13b5cf4af2d10a10f74269df630e888159e6f6827a1a357199d08f',
                  (False, True): '9b545f0489831985dbb09343147acad1588522244f6c9ed5e0402f8c99e1c438',
                  (True, False): '9642eafb52add1f356a51127feb5ca325d9cd70a0b77d2a1d3673c5c51cb381a',
                  (True, True): '7e6bcf6f4c347bf901e5cdeb457557a8800945ecdfe74df1c2dce284ba8f2a93'}
        for (progressive, graph), expected in hashes.items():
            arguments = dict(progressive=progressive, skeleton_sha256='e'*64, claim_structure_sha256='c'*64,
                             contract_sha256='f82a9c846c6f2681851ed9fa41f7845619d5a261dde88d46bf77460a6285c50c')
            for version in (None, KIT_V2, KIT_V3):
                self.assertEqual(sha256(research_prompt(['prokn'] if graph else [], kit_version=version, **arguments).encode()), expected)
            self.assertNotEqual(sha256(research_prompt(['prokn'] if graph else [], kit_version=KIT_V4, **arguments).encode()), expected)
        # A frozen v3 seed validates against the prompt it was measured with, which names no release tool.
        package = self.frozen_kit(KIT_V3, drop_claim_structure=False)
        self.assertEqual((pinned_kit_version(package), pinned_claim_structure_sha256(package)), (KIT_V3, sha256((ROOT/CLAIM_STRUCTURE_PATH).read_bytes())))
        raw = self.package.read_bytes(); manifest = file_input_manifest(raw)
        prompt = research_prompt([], progressive=True, contract_sha256=pinned_contract_sha256(package), skeleton_sha256=pinned_skeleton_sha256(package),
                                 claim_structure_sha256=pinned_claim_structure_sha256(package))
        validate_file_input(raw, manifest, prompt)
        self.assertNotIn('get_trait_gene_sets', prompt)
        with self.assertRaises(EvidenceBuildError):
            validate_file_input(raw, manifest, research_prompt([], progressive=True, contract_sha256=pinned_contract_sha256(package),
                skeleton_sha256=pinned_skeleton_sha256(package), claim_structure_sha256=pinned_claim_structure_sha256(package), kit_version=KIT_V4))
        self.assertIsNone(pinned_kit_version({'authoring_kit': {'version': 'reveal.research-authoring-kit/1'}}))

    def test_v3_kit_without_or_with_a_tampered_reference_fails_closed(self):
        from copy import deepcopy
        tampered = deepcopy(self.built.package)
        entry = next(item for item in tampered['authoring_kit']['files'] if item['path'] == CLAIM_STRUCTURE_PATH)
        tampered['source_artifacts'][entry['artifact_id']]['sha256'] = 'f'*64
        with self.assertRaisesRegex(EvidenceBuildError, 'source differs'): pinned_claim_structure_sha256(tampered)
        package = self.frozen_kit(KIT_V3, drop_claim_structure=True)
        with self.assertRaisesRegex(EvidenceBuildError, 'absent or ambiguous'): pinned_claim_structure_sha256(package)
        with self.assertRaisesRegex(EvidenceBuildError, 'missing required file: ' + CLAIM_STRUCTURE_PATH):
            self.workspace('broken-workspace')

    def test_tampered_contract_source_binding_fails_closed(self):
        package = self.built.package
        entry = next(item for item in package['authoring_kit']['files'] if item['path']=='docs/authoring-contract.md')
        entry['sha256'] = 'f'*64
        package['authoring_kit']['kit_sha256'] = sha256(canonical_json(package['authoring_kit']['files']))
        with self.assertRaisesRegex(EvidenceBuildError, 'source differs'):
            pinned_contract_sha256(package)

    def test_current_modes_allow_independent_evidence(self):
        for progressive in (False, True):
            prompt = research_prompt([], progressive=progressive)
            self.assertNotIn('required CFDE lineage', prompt)
            self.assertNotIn('cannot substitute for that requirement', prompt)
            self.assertIn('advisory', prompt)

    def test_hosted_reader_response_preserves_numeric_and_quote_tokens(self):
        import json
        from reveal_backend.box_mcp import Ledger, ScopedTools
        from reveal_backend.evidence_reader import read_artifact
        raw = b'{"result":{"items":[{"loading":0.10000000000000000000009,"tiny":1.2300e-40,"label":"quoted \\"word\\""}]}}'
        # Build valid quoted JSON while keeping the number lexemes untouched.
        raw = raw.replace(b'\\\\"', b'\\"')
        descriptor = {'artifact_id':'exact', 'sha256':sha256(raw), 'size_bytes':len(raw)}
        args = {'artifact_id':'exact', 'sha256':sha256(raw), 'pointer':'/result/items/0'}
        expected = read_artifact(raw, descriptor, **args)
        tools = ScopedTools((), Ledger(self.root/'ledger', 'fixture', 1),
                            read_evidence=lambda **arguments: read_artifact(raw, descriptor, **arguments))
        response = tools.call('read_evidence', args)
        self.assertEqual(response['structuredContent'], expected)
        self.assertEqual(json.loads(response['content'][0]['text']), expected)
        self.assertIn('0.10000000000000000000009', expected['content_json'])
        self.assertIn('1.2300e-40', expected['content_json'])
        self.assertEqual(tools.tool_calls, 0)
        from reveal_backend.source_validation import observation_findings
        from reveal_backend.evidence_reader import parse
        doc = {'evidence_items':[{'id':'evidence', 'was_derived_from':['source'],
                                 'context':'Exact source /result/items/0.', 'snippet':expected['content_json']}]}
        self.assertEqual(observation_findings(doc, {'source':json.loads(raw)}, exact_observed={'source':parse(raw)}), [])
        doc['evidence_items'][0]['snippet'] = expected['content_json'].replace('0.10000000000000000000009', '0.1')
        self.assertIn('evidence-snippet', {row['check'] for row in observation_findings(doc, {'source':json.loads(raw)}, exact_observed={'source':parse(raw)})})


if __name__ == '__main__': unittest.main()
