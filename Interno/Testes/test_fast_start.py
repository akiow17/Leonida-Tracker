"""Regression: shared candidate index, verified layout and priority ordering."""
import json,threading,time,unittest,zipfile,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import fast_types as f
import live_multi as m
import live_ahol as a
from test_reading_titles import build
from test_live_ahol import memory
from scan_gate import discover_serial

class PriorityTest(unittest.TestCase):
    def test_waiting_flamingos_before_doubloons(self):
        import scan_gate as q
        mem=SimpleNamespace(pid=1,alive=lambda:True);stop=threading.Event();hold=threading.Event();started=threading.Event();order=[]
        def blocker(*_):started.set();hold.wait(3)
        def flame(*_):order.append('flamingos')
        def doub(*_):order.append('doubloons')
        flame.__module__='live_flamingos';doub.__module__='live_multi'
        ts=[threading.Thread(target=discover_serial,args=(blocker,mem,stop))]
        ts[0].start();self.assertTrue(started.wait(1))
        for fn,args in [(doub,('doubloons',)),(flame,())]:
            t=threading.Thread(target=discover_serial,args=(fn,mem,stop,*args));ts.append(t);t.start()
        deadline=time.monotonic()+1
        while time.monotonic()<deadline:
            with q._COND:
                if len(q._QUEUE)==2:break
            time.sleep(.01)
        hold.set()
        for t in ts:t.join(3)
        self.assertEqual(order,['flamingos','doubloons'])

def replay(books,art):
    d=json.loads(zipfile.ZipFile(books).read('relatorio.json'));e=json.loads(zipfile.ZipFile(art).read('relatorio.json'))
    shift=0x100000;mem=build(d['second'],999,shift);other=memory(e['after3'],999,shift)
    for k,v in other.pages.items():
        assert k not in mem.pages;mem.pages[k]=v
    card=SimpleNamespace(rows={1:(0,0,f._CARD_TYPES[0]+shift,f._CARD_TYPES[1]+shift)})
    f.remember_cards(mem,card)
    with patch.object(m,'search',side_effect=AssertionError('unnecessary slow scan')),patch.object(a,'search',side_effect=AssertionError('unnecessary slow scan')):
        r=m.discover(mem,threading.Event(),'reading',print).read(mem)
        h=a.discover(mem,threading.Event(),print).read(mem)
    assert sum(x['found'] is True for x in r.values())==11
    assert sum(x['found'] is True for x in h.values())==1
    assert len(r)==26 and len(h)==112
    # Incorrect module offset must fall back to normal discovery, rather than publish stale state.
    wrong=SimpleNamespace(rows={1:(0,0,f._CARD_TYPES[0]+shift+0x1000,f._CARD_TYPES[1]+shift+0x1000)})
    f.remember_cards(mem,wrong)
    assert m.discover(mem,threading.Event(),'reading',print).read(mem)==r
    mem.active=False
    print('Índice compartilhado: 26 publicações + 112 AHOL, fallback e validação OK')
if __name__=='__main__':replay(*sys.argv[1:]);unittest.main(argv=[sys.argv[0]])
