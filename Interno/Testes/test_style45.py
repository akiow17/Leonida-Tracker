import unittest,json,struct,threading,zipfile,sys
from pathlib import Path
from live_magazines import discover,KNOWN,GROUP_IDS
from test_live_cards import FakeMemory

def check(report):
    states=[]
    for snapshot,pid,shift in [(report['first'],report['pid'],0),(report['second'],report['pid'],0),(report['second'],999,0x100000)]:
        m=FakeMemory([],pid=pid)
        for r in snapshot:
            b=bytearray.fromhex(r['raw']);struct.pack_into('<2Q',b,0,r['vtable']+shift,r['metadata']+shift)
            m.write(r['address']+shift,b);m.write(r['metadata']+shift,struct.pack('<2Q',r['metadata_vtable']+shift,int(r['id'],16)))
        layout=discover(m,threading.Event(),print);out=layout.read(m);states.append(out)
        assert len(out)==45 and all(v['found'] is not None for v in out.values())
        assert sum(out[k]['found'] for k in GROUP_IDS['style-magazines'])==3
        assert out[KNOWN['style-magazines']['game:style-magazines-308cd762']]['found'] is True
        m.write(layout.rows[0]['metadata']+8,b'\0'*8)
        try:layout.read(m)
        except ValueError:pass
        else:raise AssertionError('invalid identity')
    assert states[0]==states[1]==states[2]
    print('45 registros reais, 3 estilos concluidos, Magazine 12, realocacao e identidade: OK')
if __name__=='__main__':check(json.loads(zipfile.ZipFile(sys.argv[1]).read('relatorio.json')))
