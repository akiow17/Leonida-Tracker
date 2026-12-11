import json, tempfile
from pathlib import Path
from live_multi import KNOWN, IDS, POINTS, Learner
from live_magazines import KNOWN as M, GROUP_IDS, load_links
from app_paths import BASE
R=BASE
E=json.loads((R/'mapping_audit_evidence.json').read_text())
a={r['point']:r['id'] for r in E['waink'] if r['active']}
assert len(a)==68 and a==KNOWN['waink-scans'] and set(a.values())<=IDS['waink-scans']
assert len(E['waink'])==89 and len({r['id'] for r in E['waink']})==89
assert all(r['distance']<=5 and r['second']>=3*r['distance'] for r in E['waink'] if r['active'])
assert len(M['style-magazines'])==15 and set(M['style-magazines'].values())<=GROUP_IDS['style-magazines']
assert M['style-magazines']['game:style-magazines-e5572dd0']=='a7da339a'
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'links.json';k=next(iter(a));p.write_text(json.dumps({k:'00000000'}));assert Learner('waink-scans',p).links[k]==a[k]
 k=next(iter(M['style-magazines']));p.write_text(json.dumps({k:'00000000'}));assert load_links(p,'style-magazines')[k]==M['style-magazines'][k]
print('68 WAiNK, 14 cabelo, controles e prioridade dos vinculos fixos: OK')
