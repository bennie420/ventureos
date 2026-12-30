import json, re
from pathlib import Path
p=Path(__file__).parent
r=json.loads((p/'VENTUREOS_MASTER_DOCUMENT_REGISTRY_v1.1.json').read_text())
items=r['definitions'];ids=[x['id'] for x in items]
assert len(items)==81 and len(ids)==len(set(ids))
assert {x['id'] for x in items}=={f'DOC-{i:03d}' for i in range(1,82)}
paths=[x['canonical_path'] for x in r['canonical_skill_artifacts']]
assert len(paths)==25 and len(set(paths))==25
assert sum(bool(re.match(r'^\d\d_',x)) for x in paths if not x.startswith('99_'))==17
assert sum(x.startswith('appendices/') for x in paths)==5
assert '99_Open_Items_Summary.md' in paths
assert 'scripts/check_packet.py JSON Report' in paths
assert 'final ZIP package' in paths
for c in r['canonical_skill_artifacts']:
 assert c['original_specification_text'] and c['mapped_document_ids']
 assert all(i in ids for i in c['mapped_document_ids'])
assert r['global_skill_gates']['retry_limit']==2
assert (p/'original_skill_snapshot/scripts/check_packet.py').is_file()
assert (p/'original_skill_snapshot/references/financial-reconciliation.md').is_file()
print('PASS: 81 registry definitions; 25 canonical outputs; 17 core + 5 appendices + terminal + QA + ZIP; original skill snapshot present')
