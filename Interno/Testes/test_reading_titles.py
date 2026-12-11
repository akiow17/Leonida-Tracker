import json,struct,threading,zipfile,sys,tempfile
from pathlib import Path
from live_multi import ROOT,READING_SEED,KNOWN,IDS,discover,Learner,POINTS
from test_live_cards import FakeMemory

def build(snap,pid,shift=0):
    m=FakeMemory([],pid=pid)
    for r in snap.values():
        b=bytearray.fromhex(r['raw']);struct.pack_into('<2Q',b,0,r['vtable']+shift,r['meta']+shift)
        m.write(r['address']+shift,b);m.write(r['meta']+shift,struct.pack('<2Q',r['meta_vtable']+shift,int(r['id'],16)))
    return m

def run(path):
    d=json.loads(zipfile.ZipFile(path).read('relatorio.json'))
    snapshots=[d['baseline']]+[s for t in d['tests'] for s in t['snapshots']]
    counts=[]
    for s in snapshots:
        m=build(s,d['pid']);l=discover(m,threading.Event(),'reading',print);r=l.read(m)
        assert len(r)==26 and all(v['found'] is not None for v in r.values());counts.append(sum(v['found'] for v in r.values()))
    assert counts[0]==8 and counts[-1]==10,counts
    m=build(snapshots[-1],999,0x100000);l=discover(m,threading.Event(),'reading',print);assert l.read(m)==r
    key=next(k for k,v in KNOWN['reading'].items() if v=='970debe3');assert r[KNOWN['reading'][key]]['found'] is True
    assert sum(v=='970debe3' for v in KNOWN['reading'].values())==4
    assert sum(v=='f23c4e7e' for v in KNOWN['reading'].values())==5
    assert sum(v=='01832c64' for v in KNOWN['reading'].values())==6
    assert not r['73cf7b3a']['found']
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'reading_links.json';p.write_text(json.dumps({key:'73cf7b3a'}));learner=Learner('reading',p);assert learner.links==KNOWN['reading']
    row=l.rows[0];m.write(row['meta']+8,b'\0'*8)
    try:l.read(m)
    except ValueError:pass
    else:raise AssertionError('Invalid identity accepted')
    print('Real snapshots:',counts,'; relocation, repeated titles, old links, invalid identity: OK')
if __name__=='__main__':run(sys.argv[1])
