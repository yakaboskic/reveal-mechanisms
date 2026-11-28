#!/usr/bin/env python3
"""Build REVEAL's in-process DAPPER snapshot (data/dapper/<version>) from a vendored release.

The snapshot is what evidence packages, catalogues and reference releases are minted with in process
(evidence_package.DapperRuntime): a copy of the release's schema, identity, lint and tools files, and snapshot.json
naming each file's SHA-256 and the snapshot's digest (SHA-256 of the sorted compact JSON file-hash mapping with a
trailing newline). Usage: scripts/build_dapper_snapshot.py services/backend/vendor/dapper-0.3.0-a1 data/dapper/0.3.0-a1
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

SUFFIXES = ('.py', '.yaml', '.yml', '.json')


def main(vendor, target):
    vendor, target = Path(vendor).resolve(), Path(target)
    recorded = json.loads((vendor / 'VENDOR.json').read_text())
    if target.exists():
        shutil.rmtree(target)
    files = {}
    for path in sorted(vendor.rglob('*')):
        if not path.is_file() or path.suffix not in SUFFIXES or path.name == 'VENDOR.json' or '__pycache__' in path.parts:
            continue
        relative = str(path.relative_to(vendor))
        destination = target / 'snapshot' / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(path.read_bytes())
        files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    shutil.copyfile(vendor / 'LICENSE', target / 'LICENSE')
    digest = hashlib.sha256((json.dumps(files, sort_keys=True, separators=(',', ':')) + '\n').encode()).hexdigest()
    root_schema = files['schema/dapper.yaml']
    manifest = {'format': 'reveal.dapper-snapshot/1', 'source': recorded['repository'], 'tag': recorded['version'],
                'base_commit': recorded['commit'], 'tag_object': recorded['commit'], 'working_tree_status': [],
                'files': files, 'root_schema_sha256': root_schema, 'snapshot_sha256': digest,
                'snapshot_digest_format': 'SHA-256 of sorted compact UTF-8 JSON file-hash mapping with trailing newline',
                'source_stable_during_capture': True, 'vendored_from': str(Path(sys.argv[1]))}
    (target / 'snapshot.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(digest)


if __name__ == '__main__':
    main(*sys.argv[1:3])
