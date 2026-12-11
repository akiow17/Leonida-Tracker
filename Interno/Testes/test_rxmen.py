"""Regression test based on the RX-Men diagnostic and prior snapshot."""
import json, sys, threading, zipfile
from pathlib import Path
from test_reading_titles import build
from live_multi import discover, KNOWN, IDS, POINTS

def run(path):
    with zipfile.ZipFile(path) as z:
        d=json.loads(z.read('relatorio.json'))
    baseline=json.loads((Path(__file__).resolve().parent.parent/'Diagnosticos'/'RX-Men'/'baseline.json').read_text())
    assert d['changes']==[{'id':'224543af','index':0,'relative_index':'12','before':0,'after':5,'raw':d['second']['12']['raw']}]
    keys=[k for k,p in POINTS['reading'].items() if p['name'].lower().startswith('rx-men')]
    assert len(keys)==1 and KNOWN['reading'][keys[0]]=='224543af'
    counts=[]
    for snap in (baseline,d['first'],d['second']):
        m=build(snap,d['pid']);layout=discover(m,threading.Event(),'reading',lambda _:None);rows=layout.read(m)
        assert set(rows)==IDS['reading'] and all(r['found'] is not None for r in rows.values())
        counts.append(sum(r['found'] for r in rows.values()))
        assert rows[KNOWN['reading'][keys[0]]]['found']==(len(counts)>1)
    assert counts==[10,11,11],counts
    m=build(d['second'],999,0x100000);layout=discover(m,threading.Event(),'reading',lambda _:None)
    assert layout.read(m)==rows
    print('RX-Men: counts',counts,'; map binding and simulated relocation OK')
if __name__=='__main__':run(sys.argv[1])
