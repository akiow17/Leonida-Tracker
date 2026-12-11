import threading,time,unittest
from unittest.mock import patch
import live_multi as m
from scan_gate import discover_serial

class GPS:
    def __init__(self):self.pid=1
    def poll(self):return dict(ok=True,pid=self.pid,position=None)
class Memory:
    def __init__(self,g,pid):self.g=g;self.pid=pid
    def alive(self):return self.g.pid==self.pid
    def close(self):pass
class API:
    def __init__(self,g):self.g=g
    def open(self,pid):return Memory(self.g,pid)
class Layout:
    def __init__(self,g,values):self.g=g;self.values=values
    def read(self,mem):return {k:dict(found=self.values[self.g],timestamp=0) for k in m.IDS[self.g]}

def until(fn,timeout=5):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if fn():return True
        time.sleep(.025)
    return False

class Tests(unittest.TestCase):
    def test_group_poll_during_other_discovery_and_reconnect(self):
        gps=GPS();values={k:False for k in m.GROUPS};release=threading.Event();reading_ready=threading.Event();blocked=threading.Event();active=0;peak=0;lock=threading.Lock()
        # Force the other groups to wait until reading has published its first state.
        def discover(mem,stop,k,progress):
            nonlocal active,peak
            with lock:active+=1;peak=max(peak,active)
            try:
                if k=='doubloons' and mem.pid==1:
                    blocked.set();release.wait(5)
                return Layout(k,values)
            finally:
                with lock:active-=1
        real=m.discover_serial
        def gate(fn,mem,stop,k,progress):
            if k!='reading' and mem.pid==1:reading_ready.wait(5)
            return real(fn,mem,stop,k,progress)
        with patch.object(m,'discover',discover),patch.object(m,'discover_serial',gate):
            worker=m.LiveMulti(gps,gps,API(gps))
            try:
                self.assertTrue(until(lambda:'reading' in worker.poll()['groups']))
                reading_ready.set();self.assertTrue(blocked.wait(5))
                values['reading']=True
                self.assertTrue(until(lambda:worker.poll()['groups']['reading']['found']==len(m.IDS['reading'])))
                self.assertNotIn('doubloons',worker.poll()['groups'])
                release.set();self.assertTrue(until(lambda:len(worker.poll()['groups'])==4))
                gps.pid=2
                self.assertNotIn('reading',worker.poll()['groups'])
                self.assertTrue(until(lambda:len(worker.poll()['groups'])==4))
                self.assertEqual(worker.poll()['pid'],2);self.assertEqual(peak,1)
            finally:reading_ready.set();release.set();worker.close()
    def test_gate_releases_after_failure(self):
        g=GPS();mem=Memory(g,1);stop=threading.Event()
        def fail(*args):raise ValueError('test')
        with self.assertRaises(ValueError):discover_serial(fail,mem,stop)
        self.assertEqual(discover_serial(lambda *_:123,mem,stop),123)
        stop.set()
        with self.assertRaises(RuntimeError):discover_serial(lambda *_:123,mem,stop)

if __name__=='__main__':unittest.main()
