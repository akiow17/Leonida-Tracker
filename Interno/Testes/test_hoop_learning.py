from pathlib import Path
from tempfile import TemporaryDirectory
import json,math
from live_basketball import HoopLearner, POINTS, KNOWN, ID_KEYS
from app_paths import BASE
ROOT=BASE
e=json.loads((ROOT/'basketball_mapping_evidence.json').read_text())
assert len(KNOWN)==len(POINTS)==len(ID_KEYS)==100
assert set(KNOWN.values())==ID_KEYS
assert all(KNOWN[k]==v for k,v in e['controls'].items())
assert len(e['rows'])==100
for i,r in enumerate(e['rows']):
    p=POINTS[r['point']]; assert KNOWN[r['point']]==r['id']
    assert r['id_address']-r['coordinate_address']==128
    if i:assert r['coordinate_address']-e['rows'][i-1]['coordinate_address']==224
    assert math.hypot(p['x']-r['xyz'][0],p['y']-r['xyz'][1])<.66
assert KNOWN['game:basketball-a546df13']=='b36945d9'
with TemporaryDirectory() as td:
    path=Path(td)/'basketball_links.json'
    path.write_text(json.dumps({'game:basketball-a546df13':next(k for k in ID_KEYS if k!='b36945d9')}))
    l=HoopLearner(path);assert l.links==KNOWN
    before={i:{'found':False,'timestamp':0} for i in ID_KEYS}
    after={**before,'b36945d9':{'found':True,'timestamp':1}}
    l.observe(after,POINTS['game:basketball-a546df13']);assert l.links==KNOWN
print('100 vínculos, 12 controles, coordenadas, precedência sobre vínculo incorreto e coleta anterior: OK')
