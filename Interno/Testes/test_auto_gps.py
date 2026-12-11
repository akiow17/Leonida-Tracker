import unittest, struct, threading, time
import auto_gps as g

class Memory:
    def __init__(self,pid,positions):
        self.pid=pid;self.active=True;self.data=bytearray(512);self.base=g.QUICK_RANGE[0]+0x1000;self.closed=False
        for offset,xyz in positions:
            self.data[offset:offset+12]=struct.pack('<fff',*xyz)
            self.data[offset+g.OFFSET:offset+g.OFFSET+16]=g.PATTERN
    def read(self,a,n):
        o=a-self.base
        return bytes(self.data[o:o+n]) if self.active and 0<=o<=len(self.data)-n else None
    def regions(self,bounds=None):return [(self.base,len(self.data))]
    def alive(self):return self.active
    def close(self):self.closed=True
class API:
    def __init__(self):self.mem=None
    def pids(self,processo=None):return [self.mem.pid] if self.mem and self.mem.active and self.processo_atual(processo) else []
    def open(self,pid,processo=None):return self.mem
    def processo_atual(self,processo):
        # Em testes sem nome definido no Memory, aceita qualquer nome pedido.
        esperado=getattr(self.mem,'processo',None)
        return esperado is None or processo is None or esperado==processo

def until(fn, timeout=4):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if fn():return True
        time.sleep(.01)
    return False

class Tests(unittest.TestCase):
    def test_scan_and_filter(self):
        m=Memory(1,[(16,(-2600,-6200,5)),(160,(0,0,0)),(300,(float('nan'),-6000,3))])
        hits,count=g.scan(m,threading.Event());self.assertEqual(hits,[m.base+16]);self.assertEqual(count,3)
    def test_chunk_boundary(self):
        old=g.CHUNK;g.CHUNK=64
        try:
            m=Memory(1,[(72,(-2600,-6200,5))])
            self.assertEqual(g.scan(m,threading.Event()),([m.base+72],1))
        finally:g.CHUNK=old
    def test_ambiguity(self):
        m=Memory(1,[(16,(-2600,-6200,5)),(160,(-2700,-6100,6))]);api=API();api.mem=m
        a=g.AutoGPS(api,retry=.05,poll_interval=.02)
        try:
            self.assertTrue(until(lambda:a.poll().get('candidates')==2 and not a.poll().get('searching')));self.assertFalse(a.poll()['ok'])
        finally:a.close()
    def test_reconnect_and_move(self):
        api=API();api.mem=Memory(1,[(16,(-2600,-6200,5))]);a=g.AutoGPS(api,retry=.05,poll_interval=.02)
        try:
            self.assertTrue(until(lambda:a.poll()['ok']));self.assertEqual(a.poll()['address'],f'{api.mem.base+16:X}')
            api.mem.data[16:28]=struct.pack('<fff',-2601,-6205,5)
            self.assertTrue(until(lambda:a.poll().get('position',{}).get('x')==-2601))
            old=api.mem;old.active=False;api.mem=Memory(2,[(160,(-2700,-6100,6))])
            self.assertTrue(until(lambda:a.poll().get('ok') and a.poll().get('pid')==2));self.assertEqual(a.poll()['address'],f'{api.mem.base+160:X}');self.assertTrue(old.closed)
        finally:a.close()
    def test_fast_scope(self):
        m=Memory(1,[(16,(-2600,-6200,5))]);m.base=g.QUICK_RANGE[0]+0x1000
        hits,count,scope=g.locate(m,threading.Event())
        self.assertEqual((hits,count,scope),([m.base+16],1,'rápida'))
    def test_full_opt_in(self):
        m=Memory(1,[(16,(-2600,-6200,5))]);m.base=g.WIDE_RANGE[0]+0x1000
        hits,count,scope=g.locate(m,threading.Event(),allow_full=True)
        self.assertEqual((hits,count,scope),([m.base+16],1,'completa'))
    def test_signature_invalidated(self):
        m=Memory(1,[(16,(-2600,-6200,5))]);self.assertIsNotNone(g.candidate(m,m.base+16));m.data[64]=0xff;self.assertIsNone(g.candidate(m,m.base+16))
    def test_late_load(self):
        m=Memory(5,[]);m.base=g.QUICK_RANGE[0]+0x1000
        api=API();api.mem=m
        a=g.AutoGPS(api,retry=.05,poll_interval=.02)
        try:
            self.assertTrue(until(lambda:a.poll().get('scope')=='aguardando carregamento'))
            m.data[16:28]=struct.pack('<fff',-2600,-6200,5)
            m.data[64:80]=g.PATTERN
            self.assertTrue(until(lambda:a.poll()['ok'],2))
            self.assertEqual(a.poll()['scope'],'rápida')
        finally:a.close()
    def test_default_never_reads_outside_quick_range(self):
        class Outside(Memory):
            def read(self,a,n):
                raise AssertionError('read outside quick range')
        m=Outside(3,[]);m.base=g.QUICK_RANGE[1]+0x1000
        self.assertEqual(g.locate(m,threading.Event()),([],0,'rápida'))
    def test_idle_no_memory_reads(self):
        class CountMemory(Memory):
            def __init__(self):super().__init__(5,[]);self.reads=0
            def read(self,a,n):self.reads+=1;return super().read(a,n)
        m=CountMemory();api=API();api.mem=m
        a=g.AutoGPS(api,retry=.4,poll_interval=.02)
        try:
            self.assertTrue(until(lambda:a.poll().get('waiting')))
            reads=m.reads
            time.sleep(.15)
            self.assertEqual(m.reads,reads)
            self.assertTrue(until(lambda:m.reads>reads,1))
        finally:a.close()
    def test_full_first_attempt(self):
        class CountMemory(Memory):
            def __init__(self):super().__init__(5,[]);self.full=0
            def regions(self,bounds=None):
                if bounds is None:self.full+=1
                return super().regions(bounds)
        m=CountMemory();api=API();api.mem=m
        a=g.AutoGPS(api,retry=.3,allow_full=True)
        try:
            self.assertTrue(until(lambda:m.full==1))  # --gps-ampla: tenta completa ja na abertura do processo
            time.sleep(.1)
            self.assertEqual(m.full,1)  # ainda dentro do 1o intervalo de espera, nao repete de novo tao cedo
        finally:a.close()
    def test_full_auto_escala_sem_flag(self):
        # Mesmo sem --gps-ampla, depois de repetidas falhas da busca rapida (posicao saiu da faixa
        # conhecida), tenta uma busca completa sozinho - nao fica preso para sempre.
        class CountMemory(Memory):
            def __init__(self):super().__init__(5,[]);self.full=0
            def regions(self,bounds=None):
                if bounds is None:self.full+=1
                return super().regions(bounds)
        m=CountMemory();api=API();api.mem=m
        a=g.AutoGPS(api,retry=.02,poll_interval=.02)
        try:
            self.assertTrue(until(lambda:m.full>=1,2))
            self.assertTrue(until(lambda:m.full>=2,3))  # repete periodicamente, nao so uma vez
        finally:a.close()
    def test_recupera_fora_da_faixa_rapida(self):
        # Caso real reportado: achou a posicao certinho na faixa rapida, depois ela "mudou de lugar"
        # (carregamento/viagem rapida/respawn) e so existe fora da faixa - antes ficava preso para
        # sempre; agora deve se recuperar sozinho via busca completa automatica.
        class Reloc(Memory):
            def __init__(self):
                super().__init__(9,[(16,(-2600,-6200,5))])
                self.base_w=g.WIDE_RANGE[0]+0x2000;self.data_w=bytearray(512)
            def regions(self,bounds=None):
                regs=[(self.base,len(self.data))]
                if bounds is None:regs.append((self.base_w,len(self.data_w)))
                return regs
            def read(self,a,n):
                if self.base<=a<self.base+len(self.data):return super().read(a,n)
                o=a-self.base_w
                return bytes(self.data_w[o:o+n]) if self.active and 0<=o<=len(self.data_w)-n else None
        m=Reloc();api=API();api.mem=m
        a=g.AutoGPS(api,retry=.02,poll_interval=.02)
        try:
            self.assertTrue(until(lambda:a.poll()['ok']));self.assertEqual(a.poll()['scope'],'rápida')
            m.data[64]=0xff  # corrompe a assinatura antiga: a posicao "mudou de lugar"
            self.assertTrue(until(lambda:not a.poll()['ok']))
            m.data_w[16:28]=struct.pack('<fff',-2800,-5900,4)
            m.data_w[16+g.OFFSET:16+g.OFFSET+16]=g.PATTERN  # a posicao "nova" so existe fora da faixa rapida
            self.assertTrue(until(lambda:a.poll().get('ok') and a.poll().get('scope')=='completa',3))
            self.assertAlmostEqual(a.poll()['position']['x'],-2800)
        finally:a.close()
    def test_trocar_processo(self):
        m1=Memory(1,[(16,(-2600,-6200,5))]);m1.processo='larp.exe'
        api=API();api.mem=m1
        a=g.AutoGPS(api,retry=.05,poll_interval=.02,processo='larp.exe')
        try:
            self.assertTrue(until(lambda:a.poll()['ok']));self.assertEqual(a.poll()['processo'],'larp.exe')
            a.trocar('vodka')  # sem .exe: normaliza sozinho
            self.assertTrue(until(lambda:a.poll()['processo']=='vodka.exe'))
            self.assertTrue(until(lambda:not a.poll()['ok']))  # larp.exe nao atende por 'vodka.exe'
            m1.active=False;m2=Memory(2,[(16,(-2700,-6100,6))]);m2.processo='vodka.exe';api.mem=m2
            self.assertTrue(until(lambda:a.poll().get('ok') and a.poll().get('pid')==2))
        finally:a.close()
    def test_normalizar_processo(self):
        self.assertEqual(g.normalizar_processo('Vodka'),'vodka.exe')
        self.assertEqual(g.normalizar_processo(' LARP.EXE '),'larp.exe')
        self.assertEqual(g.normalizar_processo(''),'larp.exe')
        self.assertEqual(g.normalizar_processo(None),'larp.exe')
        with self.assertRaises(ValueError):g.normalizar_processo('jogo/../malicioso')
if __name__=='__main__':unittest.main()
