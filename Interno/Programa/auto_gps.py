"""Experimental LarpCity 1.3.0 GPS: read-only, local, Windows x64."""
import ctypes as c
import math
import os
import re
import struct
import threading
import time

PATTERN = bytes.fromhex('00 00 80 48 00 00 80 48 00 C0 A8 46 00 00 80 48')
OFFSET = 0x30
CHUNK = 4 * 1024 * 1024
# Observed in three confirmed sessions of LarpCity 1.3.0, not a fixed address.
QUICK_RANGE = (0x12C000000, 0x130000000)
WIDE_RANGE = (0x100000000, 0x200000000)
SEM_PROCESSO = 'Digite o executável do jogo abaixo'
PROCURANDO = 'Procurando sua posição no jogo…'
ESPERANDO_PERSONAGEM = 'Aguardando o personagem carregar…'
# Busca completa (lê toda a memória do jogo, ~1 min): quando a rápida falha 3 vezes. Se a completa também
# não achar nada (ex.: ainda no menu), a próxima espera mais: 1, 2, 4 e no máximo 5 minutos.
PAUSA_COMPLETA = (60, 120, 240, 300)
PROCESSO_RE = re.compile(r'^[a-z0-9_.\- ]{1,64}$')


def normalizar_processo(nome):
    """Nome do executável a procurar (ex.: vodka.exe). Minúsculo, com .exe no final.
    Vazio = nenhum ainda: o GPS espera o usuário digitar o nome no painel do mapa."""
    nome = str(nome or '').strip().lower()
    if not nome:
        return ''
    if not nome.endswith('.exe'):
        nome += '.exe'
    if not PROCESSO_RE.match(nome):
        raise ValueError('Nome de executável inválido.')
    return nome


def position(raw):
    if raw is None or len(raw) != 12:
        return None
    x, y, z = struct.unpack('<fff', raw)
    if not (all(math.isfinite(v) for v in (x,y,z)) and abs(x)<15000 and abs(y)<15000 and abs(z)<500 and abs(x)+abs(y)>100):
        return None
    return dict(x=x,y=y,z=z)


def candidate(mem, address):
    # Recheck the signature and XYZ in the same read; avoid stale scan hits.
    if address <= 0: return None
    raw = mem.read(address, OFFSET + len(PATTERN))
    if raw is None or raw[OFFSET:] != PATTERN: return None
    return position(raw[:12])


def scan(mem, stop, progress=lambda n: None, bounds=None, detail=None):
    hits=set(); count=0; scanned=0; skipped=0; last_update=0
    started=time.monotonic()
    def report(force=False):
        nonlocal last_update
        now=time.monotonic()
        if force or now-last_update>=.5:
            progress(count)
            if detail: detail(count,len(hits),scanned,skipped,now-started)
            last_update=now
    for base, size in mem.regions(bounds):
        if stop.is_set() or not mem.alive(): return None, count
        end=base+size
        if bounds:
            base=max(base,bounds[0]);end=min(end,bounds[1])
        if end<=base: continue
        size=end-base
        tail=b''
        for off in range(0,size,CHUNK):
            if stop.is_set() or not mem.alive(): return None, count
            n=min(CHUNK,size-off)
            raw=mem.read(base+off,n)
            if raw is None:
                tail=b'';skipped+=n
            else:
                block=tail+raw; origin=base+off-len(tail)
                i=block.find(PATTERN)
                while i>=0:
                    match=origin+i
                    if match%4==0:
                        count+=1
                        a=match-OFFSET
                        if candidate(mem,a) is not None: hits.add(a)
                    i=block.find(PATTERN,i+1)
                tail=block[-(len(PATTERN)-1):]
                scanned+=n
            report()
            if stop.wait(.001): return None,count
    hits=sorted(a for a in hits if candidate(mem,a) is not None)
    report(True)
    return hits,count


def locate(mem, stop, progress=lambda *args: None, allow_full=False):
    """One bounded probe. Full search only by explicit opt-in, no nested rechecks."""
    def run_scope(name,bounds):
        progress(name,0,0,0,0,0)
        return scan(mem,stop,bounds=bounds,
            detail=lambda n,h,b,k,t:progress(name,n,h,b,k,t))
    hits,count=run_scope('rápida',QUICK_RANGE)
    if hits is None or hits or not allow_full:
        return hits,count,'rápida'
    hits,count=run_scope('completa',None)
    return hits,count,'completa'


class WindowsAPI:
    def __init__(self):
        if os.name!='nt' or c.sizeof(c.c_void_p)!=8:
            raise RuntimeError('GPS automático exige Windows e Python de 64 bits.')
        from ctypes import wintypes as w
        self.w=w;self.k=k=c.WinDLL('kernel32',use_last_error=True)
        class Entry(c.Structure):
            _fields_=[('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ProcessID',w.DWORD),('th32DefaultHeapID',c.c_size_t),('th32ModuleID',w.DWORD),('cntThreads',w.DWORD),('th32ParentProcessID',w.DWORD),('pcPriClassBase',w.LONG),('dwFlags',w.DWORD),('szExeFile',w.WCHAR*260)]
        class MBI(c.Structure):
            _fields_=[('BaseAddress',c.c_void_p),('AllocationBase',c.c_void_p),('AllocationProtect',w.DWORD),('PartitionId',w.WORD),('RegionSize',c.c_size_t),('State',w.DWORD),('Protect',w.DWORD),('Type',w.DWORD)]
        self.Entry=Entry;self.MBI=MBI
        assert c.sizeof(MBI)==48 and c.sizeof(Entry)==568
        def bind(name,args,ret):
            f=getattr(k,name);f.argtypes=args;f.restype=ret
        bind('CreateToolhelp32Snapshot',[w.DWORD,w.DWORD],w.HANDLE)
        bind('Process32FirstW',[w.HANDLE,c.POINTER(Entry)],w.BOOL)
        bind('Process32NextW',[w.HANDLE,c.POINTER(Entry)],w.BOOL)
        bind('OpenProcess',[w.DWORD,w.BOOL,w.DWORD],w.HANDLE)
        bind('CloseHandle',[w.HANDLE],w.BOOL)
        bind('QueryFullProcessImageNameW',[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)],w.BOOL)
        bind('ReadProcessMemory',[w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t)],w.BOOL)
        bind('VirtualQueryEx',[w.HANDLE,c.c_void_p,c.POINTER(MBI),c.c_size_t],c.c_size_t)
        bind('WaitForSingleObject',[w.HANDLE,w.DWORD],w.DWORD)
    def pids(self,processo=''):
        k=self.k; snap=k.CreateToolhelp32Snapshot(2,0)
        if not snap or snap==c.c_void_p(-1).value: raise OSError(c.get_last_error(),'Falha ao listar processos.')
        try:
            e=self.Entry();e.dwSize=c.sizeof(e);pids=[]
            if not k.Process32FirstW(snap,c.byref(e)): raise OSError(c.get_last_error(),'Falha ao enumerar processos.')
            while True:
                if e.szExeFile.lower()==processo:pids.append(int(e.th32ProcessID))
                if not k.Process32NextW(snap,c.byref(e)):break
            return pids
        finally:k.CloseHandle(snap)
    def open(self,pid,processo=''):return WindowsMemory(self,pid,processo)


class WindowsMemory:
    def __init__(self,api,pid,processo=''):
        self.api=api; self.k=k=api.k;self.pid=pid;self.processo=processo;self.handle=None
        # SYNCHRONIZE | PROCESS_QUERY_INFORMATION | PROCESS_VM_READ.
        h=k.OpenProcess(0x100000|0x400|0x10,False,pid)
        if not h:raise OSError(c.get_last_error(),f'Não foi possível ler {processo}. Confira permissões.')
        self.handle=h
        try:
            buf=c.create_unicode_buffer(32768);n=api.w.DWORD(len(buf))
            if not k.QueryFullProcessImageNameW(h,0,buf,c.byref(n)):raise OSError(c.get_last_error(),'Falha ao verificar executável.')
            if os.path.basename(buf.value).lower()!=processo:raise ValueError(f'Processo não é {processo}.')
        except BaseException:self.close();raise
    def alive(self):return bool(self.handle and self.k.WaitForSingleObject(self.handle,0)==0x102)
    def close(self):
        if self.handle:self.k.CloseHandle(self.handle);self.handle=None
    def read(self,a,n):
        if not self.handle:return None
        buf=c.create_string_buffer(n);got=c.c_size_t()
        if not self.k.ReadProcessMemory(self.handle,c.c_void_p(a),buf,n,c.byref(got)) or got.value!=n:return None
        return buf.raw
    def regions(self,bounds=None):
        a,limit=bounds if bounds else (0,0x800000000000)
        m=self.api.MBI()
        while a<limit:
            if not self.k.VirtualQueryEx(self.handle,c.c_void_p(a),c.byref(m),c.sizeof(m)):break
            base=m.BaseAddress or 0;size=m.RegionSize;end=base+size
            if end<=a:break
            # Committed writable pages only, no guard/noaccess; +W as in CE.
            if m.State==0x1000 and not m.Protect&0x100 and (m.Protect&0xff) in (4,8,0x40,0x80):yield base,size
            a=end


# Direção da câmera (para onde o jogador está olhando): vetor unitário (x, y) a +0x380 do endereço da posição.
# Achado gravando a memória com o jogo aberto: parado e girando só a câmera, ele dá voltas completas; andando,
# acompanha o movimento. Se não parecer um vetor unitário, cai no cálculo pelo movimento (classe Rumo).
CAMERA_OFFSET = 0x380


def direcao_camera(mem, address):
    raw = mem.read(address + CAMERA_OFFSET, 8)
    if raw is None:
        return None
    x, y = struct.unpack('<ff', raw)
    if not (math.isfinite(x) and math.isfinite(y)) or abs(math.hypot(x, y) - 1) > 0.05:
        return None
    return round(math.degrees(math.atan2(x, y)) % 360, 1)


class Rumo:
    """Direção do personagem calculada pelo movimento (o jogo não guarda a direção junto da posição).
    0° = norte (para cima no mapa), sentido horário. Parado: mantém a última direção."""
    MIN_DIST = 1.5     # metros andados antes de confiar na direção (evita tremer parado)
    JANELA = 1.2       # segundos de histórico usados no cálculo
    SALTO = 150        # metros de uma leitura para outra = teleporte/carregamento: recomeça
    def __init__(self):
        self.hist = []; self.graus = None
    def atualizar(self, pos, agora=None):
        agora = time.monotonic() if agora is None else agora
        x, y = pos['x'], pos['y']
        if self.hist and math.hypot(x - self.hist[-1][1], y - self.hist[-1][2]) > self.SALTO:
            self.hist.clear()
        self.hist.append((agora, x, y))
        while len(self.hist) > 2 and agora - self.hist[1][0] >= self.JANELA:
            self.hist.pop(0)
        t0, x0, y0 = self.hist[0]
        dx, dy = x - x0, y - y0
        andando = math.hypot(dx, dy) >= self.MIN_DIST
        if andando:
            self.graus = round(math.degrees(math.atan2(dx, dy)) % 360, 1)
            self.hist = [h for h in self.hist if agora - h[0] < self.JANELA / 2] or [self.hist[-1]]
        return self.graus, andando


class AutoGPS:
    def __init__(self,api=None,retry=5,poll_interval=1/30,allow_full=False,processo=None):
        self.lock=threading.Lock();self.stop=threading.Event();self.restart=threading.Event();self.retry=retry;self.interval=poll_interval
        self.allow_full=allow_full
        self.processo=normalizar_processo(processo)
        self.state={'enabled':True,'ok':False,'mode':'auto','error':f'Aguardando {self.processo}…' if self.processo else SEM_PROCESSO}
        self.api=api;self.thread=threading.Thread(target=self.run,daemon=True,name='GPS automático');self.thread.start()
    def set(self,**state):
        with self.lock:self.state={'enabled':True,'ok':False,'mode':'auto',**state}
    def poll(self):
        with self.lock:return {**self.state,'processo':self.processo}
    def trocar(self,nome):
        """Troca o executável monitorado sem reiniciar o Tracker. Pode ser chamado a qualquer momento,
        inclusive com o mapa aberto; a busca reinicia sozinha pelo novo nome em instantes."""
        nome=normalizar_processo(nome)
        with self.lock:
            mudou=nome!=self.processo
            self.processo=nome
        if mudou:self.restart.set()
        return nome
    def close(self):self.stop.set();self.thread.join(3)
    def wait_probe(self,mem,seconds):
        # No ReadProcessMemory during this interval; only handle-liveness checks.
        deadline=time.monotonic()+seconds
        while not self.stop.is_set() and not self.restart.is_set() and mem.alive():
            left=deadline-time.monotonic()
            if left<=0:return True
            if self.stop.wait(min(.5,left)):return False
        return False
    def run(self):
        try:api=self.api or WindowsAPI()
        except Exception as e:self.set(error=str(e));return
        while not self.stop.is_set():
            with self.lock:processo=self.processo
            self.restart.clear()
            mem=None
            if not processo:
                self.set(error=SEM_PROCESSO)
                while not self.stop.is_set() and not self.restart.is_set():self.stop.wait(.5)
                continue
            try:
                pids=api.pids(processo)
                if len(pids)!=1:
                    self.set(error=f'Aguardando {processo}…' if not pids else f'Mais de um {processo} aberto. Feche os extras.')
                else:
                    pid=pids[0];mem=api.open(pid,processo)
                    print(f'[GPS] Novo processo ({processo}): PID {pid:X}',flush=True)
                    # Busca completa: sob pedido explicito (--gps-ampla) na abertura do processo, e depois
                    # automaticamente se a rapida errar repetidas vezes (posicao saiu da faixa conhecida,
                    # ex. apos carregamento, viagem rapida, respawn) - nao fica presa pra sempre esperando.
                    full=self.allow_full;faltas=0;completas_vazias=0;proxima_completa=0.0
                    while not self.stop.is_set() and not self.restart.is_set() and mem.alive():
                        def progress(scope,n,h,b,k,t):
                            self.set(error=PROCURANDO,pid=pid,
                                     matches=n,candidates=h,scope=scope,scanned_mib=round(b/1048576),
                                     skipped_mib=round(k/1048576),elapsed=round(t,1),searching=True)
                        completa_ok=full or (faltas>=3 and time.monotonic()>=proxima_completa)
                        hits,count,scope=locate(mem,self.stop,progress,allow_full=completa_ok)
                        full=False
                        if scope=='completa':
                            faltas=0
                            if hits:completas_vazias=0
                            elif hits is not None:
                                proxima_completa=time.monotonic()+PAUSA_COMPLETA[min(completas_vazias,len(PAUSA_COMPLETA)-1)]
                                completas_vazias+=1
                        elif hits is not None and not hits:faltas+=1
                        else:faltas=0
                        print(f'[GPS] PID {pid:X} | busca {scope} | {count} assinaturas | candidatos: '+
                              (', '.join(f'{a:X}' for a in hits[:30]) if hits else 'nenhum'),flush=True)
                        if hits is None or not mem.alive() or self.stop.is_set() or self.restart.is_set():break
                        if len(hits)==1:
                            a=hits[0];completas_vazias=0;proxima_completa=0.0;rumo=Rumo()
                            while not self.stop.is_set() and not self.restart.is_set() and mem.alive():
                                pos=candidate(mem,a)
                                if pos is None:break
                                graus,andando=rumo.atualizar(pos)
                                camera=direcao_camera(mem,a)
                                fonte='camera' if camera is not None else 'movimento'
                                if camera is not None:graus=camera
                                self.set(ok=True,position=pos,heading=graus,heading_source=fonte,moving=andando,pid=pid,address=f'{a:X}',matches=count,candidates=1,scope=scope)
                                if self.stop.wait(self.interval):break
                            if self.stop.is_set() or self.restart.is_set() or not mem.alive():break
                            message='GPS indisponível. Aguardando nova verificação…'
                        elif hits:
                            message=f'{len(hits)} candidatos GPS. Aguardando posição única…'
                        else:
                            message=ESPERANDO_PERSONAGEM
                        self.set(error=message,pid=pid,matches=count,candidates=len(hits),scope='aguardando carregamento',
                                 waiting=True,retry_seconds=self.retry,searching=False)
                        if not self.wait_probe(mem,self.retry):break
                    if self.restart.is_set():self.set(error=f'Trocando para {self.processo}…')
                    elif not self.stop.is_set():self.set(error='Jogo fechado. Aguardando reconexão…')
            except Exception as e:self.set(error=str(e))
            finally:
                if mem is not None:mem.close()
            if not self.restart.is_set():self.stop.wait(1)
