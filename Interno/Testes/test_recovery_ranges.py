"""Replay real captured layouts moved outside the old fixed address windows."""
import json,zipfile,threading,sys
from pathlib import Path
from test_live_flamingos import memory as flame_memory
from test_live_basketball import memory as hoop_memory
from test_live_cards import FakeMemory
import live_flamingos as f,live_basketball as b,live_multi as m
from tag_search import SCOPES,RECOVERY_SCOPES
from unittest.mock import patch

def run(flame,hoop):
    d=json.loads(zipfile.ZipFile(flame).read('relatorio.json'))
    stage=d['captures'][-1]; stop=threading.Event()
    shift=0x10000000
    original=flame_memory(stage,999)
    shifted=flame_memory(stage,998,shift)
    assert f.discover(original,stop,print).read(original)==f.discover(shifted,stop,print).read(shifted)
    data=json.loads(zipfile.ZipFile(hoop).read('relatorio.json'))['after3']
    original=hoop_memory(data);shifted=hoop_memory(data,shift)
    assert b.discover(original,stop).read(original)==b.discover(shifted,stop,print).read(shifted)
    seed=json.loads((m.ROOT/'multi_seed.json').read_text())['rows']['doubloons']
    import struct
    def doub(offset):
        mem=FakeMemory([],pid=987)
        for row in seed:
            v,mv,v2=row['types'];a=row['address']+offset;p=row['meta']+offset
            raw=bytearray(80)
            for off,n in ((0,v),(16,v2),(24,m.TAG),(48,p)):struct.pack_into('<Q',raw,off,n)
            mem.write(a,raw);mem.write(p,struct.pack('<2Q',mv,int(row['id'],16)))
        return mem
    a=doub(0);z=doub(shift)
    assert m.discover(a,stop,'doubloons',print).read(a)==m.discover(z,stop,'doubloons',print).read(z)
    print('PASS: real flamingo/hoop capture replay and doubloon seed identities in expanded ranges')
if __name__=='__main__':run(*sys.argv[1:])
