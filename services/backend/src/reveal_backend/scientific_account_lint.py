"""One scientific-account linter shared by agent feedback and backend validation.

The upstream DAPPER modules run in a fresh interpreter so another imported
schema snapshot cannot leak into validation of this release.
"""
from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reveal_backend.dapper_release import verify_release
from reveal_backend.evidence_package import EvidenceBuildError, canonical_json, decode, require, sha256
from reveal_backend.source_validation import source_findings, ledger_sources, exact_document

ACCEPTANCE_POLICY = 'reveal.scientific-account/2'
MINTED = re.compile(r'dapper:[A-Za-z][A-Za-z0-9]*\.[A-Za-z0-9_-]{32}')
# What the pinned release says about a Claim an EvidenceItem names in source_claims without the document containing it.
UNRESOLVED_REFERENCE = re.compile(r'reference to (dapper:Claim\.[A-Za-z0-9_-]+) does not resolve to any node in this document')
UNRESOLVED_SOURCE_CLAIM = re.compile(r'(dapper:Claim\.[A-Za-z0-9_-]+) must resolve to Claim; found no local record')
# Frozen reference-evidence capture formats (reveal.reference-evidence.mysql-capture/<version>): version -> (the capture's
# identity key, the tables a SQL capture may read). /1 read a reference generation's tables; /2 reads the environment's
# reference release (reference_evidence, and the release tables later readers capture). scientific_reuse shares it.
REFERENCE_CAPTURES = {
    '1': ('generation_id', frozenset({'reference_factors', 'kpn_traits', 'eaggl_factors', 'eaggl_genes', 'eaggl_gene_loadings',
                                      'factor_gene_set_projections', 'cfde_gene_sets', 'cfde_gene_set_collections'})),
    '2': ('release_id', frozenset({'reveal_ref_release', 'reveal_ref_factors', 'reveal_ref_traits', 'reveal_ref_factor_genes',
                                   'reveal_ref_projections', 'reveal_ref_gene_sets', 'reveal_ref_collections', 'reveal_ref_trait_gene_sets',
                                   'reveal_ref_factor_trait_links', 'reveal_ref_phenotypes'}))}


class AccountValidationError(ValueError):
    def __init__(self, report):
        self.report = report
        super().__init__('Scientific account failed validation; inspect report.findings')


def cfde_source_files(package, package_path):
    """Recognize frozen reference evidence across the HTTP and SQL collectors.

    A SQL-looking origin alone is not evidence. Bind its verified capture to the
    package's reference data (a generation's tables in format /1, the environment's
    reference release tables in format /2) and source envelope, and follow derived
    captures only when all their inputs are captured reference observations.
    """
    sources = package['source_artifacts']
    accepted = {key for key, source in sources.items() if isinstance(source.get('origin'), str)
                and source['origin'].startswith(('https://dev.cfdeknowledge.org/api/',
                                                  'https://cfde-dev.hugeampkpnbi.org/api/'))}
    pigean = package.get('pigean', {})
    generations = {node.get('fit', {}).get('upstream_build') for node in pigean.get('mechanisms', {}).values()}
    if pigean.get('model') == 'eaggl-capped-v1' and len(generations) == 1:
        generation = next(iter(generations))
        if isinstance(generation, str) and re.fullmatch(r'[a-f0-9]{64}', generation):
            reference, derived = set(), {}
            root = Path(package_path).resolve().parent
            for key, source in sources.items():
                origin = source.get('origin')
                if source.get('format') != 'json' or not isinstance(origin, str) or not origin.startswith(('mysql:', 'mysql-derived:')):
                    continue
                path = (root / source['path']).resolve()
                require(path.is_relative_to(root), 'Source artifact path escape')
                raw = path.read_bytes()
                require(sha256(raw) == source['sha256'], 'Captured source checksum changed')
                capture = decode(raw)
                provenance = capture.get('source', {})
                kind = provenance.get('kind')
                names = provenance.get('tables' if kind == 'mysql' else 'derived_from')
                version = capture.get('format').rsplit('/', 1)[-1] if isinstance(capture.get('format'), str) else None
                if version not in REFERENCE_CAPTURES: continue
                field, tables = REFERENCE_CAPTURES[version]
                if (capture.get(field) != generation or capture.get('model') != 'eaggl-capped-v1'
                        or not isinstance(names, list) or not names or not all(isinstance(name, str) for name in names)
                        or origin != f"{kind}:{'+'.join(names)}?{field}={generation}"):
                    continue
                if kind == 'mysql' and capture.get('format') == 'reveal.reference-evidence.mysql-capture/' + version and set(names) <= tables:
                    reference.add(key)
                elif kind == 'mysql-derived' and capture.get('format') == 'reveal.reference-evidence.derived-capture/' + version:
                    derived[key] = set(names)
            while added := {key for key, dependencies in derived.items() if key not in reference and dependencies <= reference}:
                reference.update(added)
            accepted.update(reference)
    result = {sources[key]['dapper_file_id'] for key in accepted}
    context = package.get('validation_context', {})
    if context.get('format') == 'reveal.validation-context/1':
        captured = {value['dapper_file_id'] for value in sources.values()}
        result.update(set(context.get('cfde_source_ids', [])) & captured)
    return result


def draft_id_collisions(identities):
    """{unminted node id: longer node ids containing it}, shortest first.

    DAPPER assign_ids counts any known id inside a hashable value as a reference
    (`c in value`), so a synthesis claim-1 citing claim-10 cannot be minted.
    """
    ordered = sorted({i for i in identities if isinstance(i, str)}, key=lambda i: (len(i), i))
    found = {}
    for index, short in enumerate(ordered):
        longer = [] if MINTED.fullmatch(short) else [other for other in ordered[index + 1:] if short in other]
        if longer: found[short] = longer
    return found


def repository_claims(document, ledger_path):
    """Claims of the claims repository this document may name without containing them: those REVEAL resolved there
    and listed in its own lint view of the ledger (source_evidence.ledger_view), and that the document names only in
    an EvidenceItem's source_claims. A research run's ledger lists none."""
    if not ledger_path:
        return frozenset()
    listed = decode(Path(ledger_path).read_bytes()).get('repository_claims')
    resolved = {value for value in listed if isinstance(value, str)} if isinstance(listed, list) else set()
    if not resolved:
        return frozenset()
    from reveal_backend.box_claims import repository_references
    cited, misplaced = repository_references(document)
    return frozenset(resolved & set(cited) - set(misplaced))


def repository_reference_finding(finding, resolved):
    """True for a pinned-release finding that only says a resolved repository Claim is not in the document."""
    check, message = finding.get('check'), finding.get('message') or ''
    if check == 'refs':
        match = UNRESOLVED_REFERENCE.match(message)
    elif check == 'scientific-content' and str(finding.get('where', '')).endswith('.source_claims'):
        match = UNRESOLVED_SOURCE_CLAIM.fullmatch(message)
    else:
        return False
    return bool(match) and match.group(1) in resolved


def eligible_source_files(package, package_path, ledger_path=None):
    """Authoritative source inventory, excluding the bundled authoring kit.

    The backend constructs this inventory; a submitted document cannot extend
    it. Legacy packages retain their captured CFDE and uploaded source paths.
    """
    result = cfde_source_files(package, package_path)
    artifacts = package['source_artifacts']
    captured = {value['dapper_file_id'] for value in artifacts.values()}
    # Frozen seeds already contain independent scientific captures, including
    # selected DisMech records, before any progressive receipt is requested.
    result.update(set(package.get('eligible_source_ids', [])) & captured)
    context = package.get('validation_context', {})
    if context.get('format') == 'reveal.validation-context/1':
        result.update(set(context.get('eligible_source_ids', [])) & captured)
    for upload in package.get('user_inputs', {}).get('uploads', []):
        result.update(value for value in (upload.get('original_file_id'), upload.get('extraction_file_id')) if value in captured)
    authoring = package.get('authoring', {})
    instructions = [authoring.get('skill', {}), authoring.get('contract', {}), *authoring.get('references', []),
                    *package.get('authoring_kit', {}).get('files', [])]
    excluded = {artifacts[item['artifact_id']]['dapper_file_id'] for item in instructions
                if isinstance(item, dict) and item.get('artifact_id') in artifacts}
    result.difference_update(excluded)
    return result, ledger_sources(ledger_path or None)


def lint_scientific_account(document, *, dapper_root, release_lock, evidence_package=None, ledger_path=None, mode='draft', strict=False, timeout=120):
    """Return a machine-readable report. Files are read, never minted or edited."""
    command = [sys.executable, '-I', '-B', str(Path(__file__).resolve()), '--internal',
               str(Path(document).resolve()), str(Path(dapper_root).resolve()), str(Path(release_lock).resolve()),
               str(Path(evidence_package).resolve()) if evidence_package else '', mode, 'strict' if strict else 'normal',
               str(Path(ledger_path).resolve()) if ledger_path else '']
    environment = dict(os.environ)
    environment.pop('PYTHONPATH', None); environment['PYTHONDONTWRITEBYTECODE'] = '1'
    try:
        process = subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=environment)
        require(process.returncode == 0, f'Account linter process failed: {process.stderr.strip()}')
        report = decode(process.stdout.encode())
        require(report.get('report_version') == 'reveal.account-lint/1', 'Unexpected account linter report')
        return report
    except (OSError, subprocess.TimeoutExpired, EvidenceBuildError) as exc:
        return runtime_failure(exc, mode)


def runtime_failure(exc, mode=None):
    """The linter-runtime report: with its mode when the linter could not run, without it when it raised."""
    return {'report_version': 'reveal.account-lint/1', **({} if mode is None else {'mode': mode}), 'valid': False, 'operational_error': True,
            'findings': [{'severity': 'error', 'check': 'linter-runtime', 'where': 'runtime', 'message': str(exc), 'why': ''}]}


def lint_in_helper(document, *, dapper_root, release_lock, evidence_package=None, ledger_path=None, mode='draft', strict=False, timeout=120):
    """lint_scientific_account's report from this process's warm DAPPER helper, which runs the same _lint.

    The release is verified here first, as for every helper request; the helper verifies it again inside _lint.
    """
    from reveal_backend import dapper_helper   # backend only: never part of the agent bundle
    try:
        require(mode in ('draft', 'final', 'profile-only'), 'Unknown account lint mode')
        require(mode == 'profile-only' or evidence_package, 'REVEAL linting requires the frozen evidence package')
        release = verify_release(dapper_root, release_lock)
    except Exception as exc:
        return runtime_failure(exc)
    arguments = {'document': str(Path(document).resolve()), 'lock': str(Path(release_lock).resolve()),
                 'package': str(Path(evidence_package).resolve()) if evidence_package else '', 'mode': mode, 'strict': strict,
                 'ledger': str(Path(ledger_path).resolve()) if ledger_path else ''}
    try:
        ok, report = dapper_helper.request(dapper_root, release, 'lint_account', arguments, timeout)
        require(ok, f'Account linter process failed: {str(report).strip()}')
        require(isinstance(report, str), 'Unexpected account linter report')
        report = decode(report.encode())
        require(report.get('report_version') == 'reveal.account-lint/1', 'Unexpected account linter report')
        return report
    except (OSError, subprocess.TimeoutExpired, EvidenceBuildError) as exc:
        return runtime_failure(exc, mode)


def frames_gap(account, gap):
    """The account addresses the selected KnowledgeGap: DAPPER 0.2's `question`, or first in 0.3's `framing`."""
    framing = account.get('framing') if isinstance(account, dict) else None
    return isinstance(account, dict) and (account.get('question') == gap or (isinstance(framing, list) and framing[:1] == [gap]))


def validate_scientific_account(document, *, dapper_root, release_lock, evidence_package, ledger_path=None, strict=False):
    """Backend gate: rerun the same linter on actual output, in final mode.

    Passing this gate verifies structure and source fidelity, not scientific acceptance.
    Never accept an agent-written report as a replacement for this invocation.
    The warm DAPPER helper serves it unless REVEAL_DAPPER_HELPER=0.
    """
    from reveal_backend import dapper_helper
    linter = lint_in_helper if dapper_helper.enabled() else lint_scientific_account
    report = linter(document, dapper_root=dapper_root, release_lock=release_lock,
                    evidence_package=evidence_package, ledger_path=ledger_path, mode='final', strict=strict)
    if not report['valid']:
        raise AccountValidationError(report)
    return report


def _lint(document_path, dapper_root, lock_path, package_path, mode, strict, ledger_path=None, *, preloaded=None):
    """preloaded=(sv, vocabulary, validator, lint, DOC_GROUPS) of this release, from a warm DAPPER helper."""
    require(mode in ('draft', 'final', 'profile-only'), 'Unknown account lint mode')
    require(mode == 'profile-only' or package_path, 'REVEAL linting requires the frozen evidence package')
    release = verify_release(dapper_root, lock_path)
    raw = Path(document_path).read_bytes()
    document = decode(raw, 'yaml' if Path(document_path).suffix in ('.yaml', '.yml') else 'json')
    require(isinstance(document, dict), 'Account document must be a mapping')
    unbound = []
    if mode != 'profile-only':
        # An author quotes a source and says what was asked; REVEAL ties the quote to the source that holds it and
        # checks that copy. A document that already names its source Files is unchanged by this.
        from reveal_backend.source_validation import bind_sources
        document, unbound = bind_sources(document, decode(Path(package_path).read_bytes(), 'yaml' if Path(package_path).suffix in ('.yaml', '.yml') else 'json'),
                                         package_path, ledger_path or None)
    if preloaded is None:
        from reveal_backend.dapper_release import runtime_paths
        paths = runtime_paths(dapper_root)
        sys.path[:0] = [str(entry) for entry in paths['path']]
        import yaml
        from lint_provenance import Vocabulary, build_validator, lint
        from dapper_identity import DOC_GROUPS, load_schema
        sv = load_schema(paths['schema'])
        vocabulary = Vocabulary.build(sv, yaml.safe_load(paths['profiles'].read_text()))
        from reveal_backend.dapper_release import merged_validator
        validator = merged_validator(paths['schema'])
    else:
        sv, vocabulary, validator, lint, DOC_GROUPS = preloaded
    # Validate the exact parsed bytes; do not reread a file the agent may edit mid-check.
    with tempfile.TemporaryDirectory(prefix='reveal-account-lint-') as directory:
        frozen = Path(directory) / 'account.json'; frozen.write_bytes(canonical_json(document))
        upstream = lint(frozen, vocabulary, sv, validator, profile_name='scientific-account')
    # A repository Claim an EvidenceItem builds on is named by id, not copied in: the pinned release reports it as an
    # unresolved reference, and REVEAL has resolved it in the repository instead.
    resolved = repository_claims(document, ledger_path) if mode != 'profile-only' else frozenset()
    findings = [finding for finding in map(asdict, upstream.findings) if not repository_reference_finding(finding, resolved)] + unbound
    advisories, structure = [], None
    def error(check, where, message):
        findings.append({'severity': 'error', 'check': check, 'where': where, 'message': message, 'why': ''})
    package_hash = None
    if mode != 'profile-only':
        package_raw = Path(package_path).read_bytes()
        package = decode(package_raw, 'yaml' if Path(package_path).suffix in ('.yaml', '.yml') else 'json')
        package_hash = sha256(package_raw)
        lock = decode(Path(lock_path).read_bytes())
        require(package['package_version'] == 'reveal.evidence-package/0.2-draft', 'Unsupported evidence package')
        require(package['dapper_pin']['snapshot_sha256'] in lock['compatible_input_snapshots'], 'Evidence-package DAPPER pin is not approved for the release')
        expected_gap = package['selection']['knowledge_gap_id']
        nodes = {n['id']: (DOC_GROUPS[group], n) for group, rows in document.items() if group in DOC_GROUPS and isinstance(rows, list)
                 for n in rows if isinstance(n, dict) and isinstance(n.get('id'), str)}
        trusted = {n['id']: n for group, rows in package['dapper_context'].items() if group in DOC_GROUPS
                   for n in rows}
        require(expected_gap in trusted, 'Frozen gap is missing from trusted inputs')
        for identity, (_, node) in nodes.items():
            if identity in trusted and node != trusted[identity]:
                error('trusted-input', identity, 'Saved input payload differs from the frozen evidence package')
        for identity, longer in draft_id_collisions(nodes).items():
            findings.append({'severity': 'error', 'check': 'draft-id-collision', 'where': identity,
                'message': f'Node id is contained in {len(longer)} longer node id(s), first {longer[0]}; renumber this kind at one width '
                           '(for example claim-01 to claim-30) so no node id contains another',
                'why': 'Trusted DAPPER minting reads an id embedded in a longer id as a reference, so the draft can fail identity assembly with a reference cycle.'})
        for account in document.get('scientific_accounts', []) if isinstance(document.get('scientific_accounts'), list) else []:
            if not isinstance(account, dict):
                continue
            identity = account.get('id', 'scientific_accounts')
            if not frames_gap(account, expected_gap):
                error('selected-gap', identity, ('Account.framing must start with' if 'question' not in account else 'Account.question must reference')
                      + ' the exact selected KnowledgeGap (question_id in account-request.json)')
            if nodes.get(expected_gap, (None,))[0] != 'KnowledgeGap':
                error('selected-gap', identity, 'Hydrate the selected KnowledgeGap in this account document')
            if not isinstance(account.get('closing_remarks'), str) or not account['closing_remarks'].strip():
                error('account-synthesis', identity, 'A nonempty closing_remarks synthesis is required')
        # Source ancestry is explicit evidence lineage, not shared Activity inputs.
        cfde_files = cfde_source_files(package, package_path)
        eligible, captured = eligible_source_files(package, package_path, ledger_path)
        for identity, (cls, node) in nodes.items():
            source = captured.get(node.get('sha256')) if cls == 'File' else None
            if source and node.get('size_in_bytes') == source['size_bytes']:
                eligible.add(identity)
        derivations = {}
        for edge in document.get('was_derived_from_edges', []):
            if isinstance(edge, dict) and isinstance(edge.get('object'), str):
                derivations.setdefault(edge.get('subject'), []).append(edge['object'])
        def evidence_lineage(identity, seen, allowed, repository=frozenset()):
            if identity in repository:
                return True   # a Claim the claims repository holds: evidence by reference, checked by REVEAL
            if identity in allowed:
                if identity not in trusted:
                    return identity in nodes and identity in eligible and identity not in cfde_files
                return identity in nodes and identity in trusted and nodes[identity][1] == trusted[identity]
            if identity in seen or identity not in nodes:
                return False
            seen = seen | {identity}; _, node = nodes[identity]
            refs = []
            for field in ('has_evidence', 'source_claims', 'was_derived_from'):
                value = node.get(field, [])
                if isinstance(value, list): refs.extend(r for r in value if isinstance(r, str))
            refs.extend(derivations.get(identity, []))
            return any(evidence_lineage(r, seen, allowed, repository) for r in refs)
        for account in document.get('scientific_accounts', []) if isinstance(document.get('scientific_accounts'), list) else []:
            if not isinstance(account, dict): continue
            grounded = False
            for claim_id in account.get('component_claims', []) if isinstance(account.get('component_claims'), list) else []:
                if not isinstance(claim_id, str) or claim_id not in nodes: continue
                claim = nodes[claim_id][1]
                if not isinstance(claim.get('has_evidence'), list) or not claim['has_evidence']:
                    error('claim-evidence', claim_id, 'Account Claims require explicit EvidenceItems assessing their proposition')
                if not evidence_lineage(claim_id, set(), eligible, resolved):
                    error('source-ancestry', claim_id, 'Account Claim lacks explicit evidence lineage to an unchanged eligible scientific source')
                grounded = grounded or evidence_lineage(claim_id, set(), cfde_files)
                for evidence_id in claim.get('has_evidence', []) if isinstance(claim.get('has_evidence'), list) else []:
                    if not isinstance(evidence_id, str) or evidence_id not in nodes: continue
                    item = nodes[evidence_id][1]
                    if item.get('target_proposition') != claim.get('proposition'):
                        error('evidence-target', evidence_id, 'Evidence target must match its owning Claim proposition')
                    for field in ('direction', 'context', 'explanation'):
                        if not isinstance(item.get(field), str) or not item[field].strip():
                            error('evidence-interpretation', evidence_id, f'EvidenceItem requires nonempty {field}')
            if not grounded:
                advisories.append({'severity': 'advisory', 'check': 'cfde-grounding-missing',
                    'where': account.get('id', 'scientific_accounts'),
                    'message': 'Consider a relevant CFDE evidence connection, or explain why none is defensible. CFDE grounding is encouraged, not required.',
                    'why': 'This guidance does not affect validation, including strict mode.'})
        findings.extend(source_findings(document, package, package_path, ledger_path or None,
            authored_exact=exact_document(raw, 'yaml' if Path(document_path).suffix in ('.yaml', '.yml') else 'json')))
        from reveal_backend.relationship_provenance import relationship_advisories
        advisories.extend(relationship_advisories(document, package, package_path))
        # Advisory claim-structure suggestions never change validity, errors or warnings, even if they fail.
        try:
            from reveal_backend.claim_suggestions import claim_structure
            suggested = claim_structure(document, package)
            structure = suggested['summary']; advisories.extend(suggested['suggestions'])
        except Exception as exc:
            structure = {'format': 'reveal.claim-structure/1', 'unavailable': type(exc).__name__}
        if mode == 'final':
            for identity, (cls, _) in nodes.items():
                if cls in ('ScientificAccount', 'Claim', 'Proposition', 'EvidenceItem', 'KnowledgeGap') and not identity.startswith('dapper:' + cls + '.'):
                    error('final-identity', identity, 'Final scientific nodes must have verified DAPPER digest IDs; mint authored nodes in trusted assembly')
    errors = sum(f['severity'] == 'error' for f in findings)
    warnings = sum(f['severity'] == 'warning' for f in findings)
    return {'report_version': 'reveal.account-lint/1', 'mode': mode, 'profile': 'scientific-account',
            'valid': errors == 0 and (not strict or warnings == 0), 'strict': strict,
            'document_sha256': sha256(raw), 'evidence_package_sha256': package_hash,
            'dapper_release': release, 'counts': {**upstream.counts, 'errors': errors, 'warnings': warnings},
            'findings': findings, 'advisories': advisories, **({'claim_structure': structure} if structure else {}),
            'acceptance_policy': ACCEPTANCE_POLICY,
            'scientific_grounding_evaluated': False,
            'remaining_acceptance_checks': ['trusted attribution and job ownership',
                                           'external-evidence ledger and tool policy']}


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 9 and sys.argv[1] == '--internal', 'Use scripts/lint_scientific_account.py')
        result = _lint(*sys.argv[2:7], strict=sys.argv[7] == 'strict', ledger_path=sys.argv[8])
    except Exception as exc:
        result = {'report_version': 'reveal.account-lint/1', 'valid': False, 'operational_error': True,
                  'findings': [{'severity': 'error', 'check': 'linter-runtime', 'where': 'runtime', 'message': str(exc), 'why': ''}]}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
