import unittest,struct
import probe_collectibles as p
from tracker import MemoryWatch,DATA
class FakeMemory:
    def __init__(self):self.base=0x100000;self.buf=bytearray(262144)
    def alive(self):return True
    def regions(self):return [(self.base,len(self.buf))]
    def read(self,a,n):
        i=a-self.base
        return bytes(self.buf[i:i+n]) if 0<=i and i+n<=len(self.buf) else None
class TestProbe(unittest.TestCase):
    def test_scan_table_and_diff(self):
        m=FakeMemory();offset=32768;stride=16
        for i,id in enumerate(p.REF['I']):struct.pack_into('<I',m.buf,offset+i*stride,id)
        a=p.anchors(0x08fb3d65);hits,counts,n=p.scan(m,a);tables=p.locate_tables(m,hits)
        self.assertEqual(tables,[{'table':'I','address':m.base+offset,'stride':16,'records':887}]);self.assertEqual(n,len(m.buf))
        areas=p.windows(tables,hits);before=p.capture(m,areas);m.buf[offset+418*stride+4]=5;after=p.capture(m,areas);self.assertEqual(p.summary(before,after)[0],1)
    def test_false_match(self):
        m=FakeMemory();struct.pack_into('<I',m.buf,4096,p.REF['I'][0]);hits,_,_=p.scan(m,p.anchors());self.assertEqual(p.locate_tables(m,hits),[])
    def test_no_save(self):
        self.assertFalse(MemoryWatch().poll()['ok']);self.assertEqual(MemoryWatch().poll()['mode'],'memory')
        self.assertEqual(len(DATA['points']),10254);self.assertEqual(len({r['category'] for r in DATA['points']}),99)
if __name__=='__main__':unittest.main()
