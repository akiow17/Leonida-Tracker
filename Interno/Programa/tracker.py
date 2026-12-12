"""Read-only experimental GTA VI tracker. No game files are modified."""
import argparse, ctypes, json, shutil, tempfile, zipfile, urllib.parse, struct, re, threading, time, webbrowser, hashlib, math, os, sys, subprocess, urllib.request, urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import lz4.block
from gps import GPS
from auto_gps import AutoGPS, normalizar_processo
from hotkey import Hotkey
from app_paths import BASE, USER_DATA, WEB, INSTALL, INTERNAL
VERSION="0.6.40"
ROOT=BASE
DATA=json.loads((ROOT/'data.json').read_text(encoding='utf-8'))
IDS={p['save_id'] for p in DATA['cards']}
MAX=64*1024*1024
TILE_ORIGIN='https://fbritoferreira.github.io/gta6/tiles/'
TILE_DIR=USER_DATA/'tiles'
TILE_RE=re.compile(r'^/tiles/(night|day)/([0-5])/([0-5]),(\d{1,3}),(\d{1,3})\.webp$')
TILE_CAP=700*1024*1024

class TileCache:
    """Guarda as imagens do mapa em Dados/tiles. Evita o limite de acessos do site de origem
    e faz o mapa funcionar sem internet depois da primeira vez. Licenca CC BY 4.0: credito na pagina."""
    def __init__(self):
        self.lock=threading.Lock();self.cool=0;self.nao_existe=set();self.gate=threading.Semaphore(4);self.bytes=None
    def size(self):
        if self.bytes is None:
            try:self.bytes=sum(f.stat().st_size for f in TILE_DIR.rglob('*.webp'))
            except OSError:self.bytes=0
        return self.bytes
    def path(self,style,z,y,x):return TILE_DIR/style/str(z)/f'{z},{y},{x}.webp'
    def get(self,style,z,y,x):
        f=self.path(style,z,y,x)
        try:return f.read_bytes(),'cache'
        except OSError:pass
        with self.lock:
            if (style,z,y,x) in self.nao_existe:return None,'erro 404'
            if time.time()<self.cool:return None,'limite'
        url=f'{TILE_ORIGIN}{style}/{z}/{z},{y},{x}.webp'
        with self.gate:
            try:
                req=urllib.request.Request(url,headers={'User-Agent':'LeonidaTracker/'+VERSION,'Accept':'image/webp'})
                with urllib.request.urlopen(req,timeout=10) as r:
                    data=r.read(4*1024*1024)
            except urllib.error.HTTPError as e:
                if e.code in (429,403):
                    with self.lock:self.cool=time.time()+120
                    return None,'limite'
                if e.code==404:
                    with self.lock:self.nao_existe.add((style,z,y,x))
                return None,'erro '+str(e.code)
            except Exception:
                return None,'offline'
        if not data:return None,'vazio'
        if self.size()+len(data)<=TILE_CAP:
            try:
                f.parent.mkdir(parents=True,exist_ok=True)
                tmp=f.with_suffix('.part');tmp.write_bytes(data);tmp.replace(f)
                with self.lock:self.bytes=self.size()+len(data)
            except OSError:pass
        return data,'baixado'
def decode(raw):
    if not 0<len(raw)<=MAX: raise ValueError('Tamanho inválido')
    if raw[:4]==b'JSAV': return raw
    if len(raw)<0x190 or raw[:4]!=b'ASAV' or struct.unpack_from('<III',raw,4)!=(2,1,3): raise ValueError('Não é ASAV v2 compatível')
    _,_,_,_,header,clear,decoded=struct.unpack_from('<7I',raw,4)
    end=struct.unpack_from('<I',raw,0x168)[0]
    if header!=0x170 or not 0x190<end<=len(raw) or not 0x170<clear<=MAX or not 0x170<decoded<=MAX: raise ValueError('Cabeçalho ASAV inválido')
    key=bytes.fromhex('76a15074d1daeea87a1d19efac61e8bab3cce5a19658c5f5cb998d2261919eb2')
    iv=bytes.fromhex('6370edc3c58aa56eaac4550b68556e06')
    dec=Cipher(algorithms.AES(key),modes.CTR(iv)).decryptor(); b=dec.update(raw[0x170:end-32])+dec.finalize()
    if not b: raise ValueError('Dados incompletos')
    n=b[-1]
    if not 1<=n<=16 or b[-n:]!=bytes([n])*n: raise ValueError('Padding inválido')
    b=b[:-n]
    if len(b)!=clear-0x170: raise ValueError('Comprimento inválido')
    return lz4.block.decompress(b,uncompressed_size=decoded-0x170)

def joaat(name):
    h=0
    for c in name.encode():
        h=(h+c)&0xffffffff; h=(h+(h<<10))&0xffffffff; h^=h>>6
    h=(h+(h<<3))&0xffffffff; h^=h>>11
    return (h+(h<<15))&0xffffffff

def read_hoop_stats(obj):
    root=obj['$0x7a47cb05']['$0x0635cbd9']
    def arr(x): return x.get('$data',[]) if isinstance(x,dict) else x
    tables=[[v&0xffffffff for v in arr(root[k])] for k in ('$0x50983a95','$0x592f1d24','$0xe93457ea')]
    wanted={joaat('hoopfound'),joaat('hoopscored')}; owner=joaat('story000'); vals={}
    for g in root.values():
        if not isinstance(g,dict) or '$0x92f37a48' not in g:continue
        cols=[arr(g[k]) for k in ('$0x92f37a48','$0x4d20ff5b','$0x46be9d78','$0x450ce2f0')]
        if len({len(c) for c in cols})!=1:raise ValueError('Stats layout')
        for a,q,o,v in zip(*cols):
            if tables[0][a] in wanted and tables[2][o]==owner:
                k=(tables[0][a],tables[1][q]);
                if k in vals and vals[k]!=v:raise ValueError('Stats duplicadas')
                vals[k]=v
    scored=vals.get((joaat('hoopscored'),joaat('basketballhoopalllocations')))
    found=vals.get((joaat('hoopfound'),joaat('basketballhoopalllocations')))
    individual={f'{joaat("basketballhoop"+str(n)):08x}':vals.get((joaat('hoopscored'),joaat('basketballhoop'+str(n)))) for n in range(100)}
    if type(scored)!=int or not 0<=scored<=100 or type(found)!=int or not scored<=found<=100 or any(type(v)!=bool for v in individual.values()) or sum(individual.values())!=scored:raise ValueError('Contadores de basquete inconsistentes')
    return scored,found,individual

def read_all(raw):
    b=decode(raw)
    if len(b)<16 or b[:4]!=b'JSAV' or struct.unpack_from('<I',b,4)[0]!=3: raise ValueError('JSAV incompatível')
    n=sum(struct.unpack_from('<II',b,8)); last=16+n*20; seen=set(); target=None; stats=None
    if not 0<n<=4096 or last>len(b): raise ValueError('Índice inválido')
    for i in range(n):
        h,_,_,offset,size=struct.unpack_from('<IIIII',b,16+20*i)
        if h in seen or offset<last or size==0 or offset+size>len(b): raise ValueError('Seção inválida')
        seen.add(h);last=offset+size
        if h==0xe4fcc5fa:target=json.loads(b[offset:last])
        if h==0x0635cbd9:stats=json.loads(b[offset:last])
    if target is None:raise ValueError('Tabela de colecionáveis ausente')
    tables=target['$0x7a47cb05']['$0xe4fcc5fa']
    result={}
    for name,key,expected in [('U','$0xbc515b02',722),('I','$0xa474d047',887)]:
        table=tables[key]; keys=table['$0x2c99b768']['$data']; flags=table['$0xcab27d5f']['$data']; ts=table['$0xa7cc5745']['$data']
        counts=table['$0x69e24cfe']['$data'] if name=='I' else [None]*len(keys)
        if not len(keys)==len(flags)==len(ts)==len(counts)==expected: raise ValueError('Layout de colecionáveis desconhecido')
        state={}
        for k,f,c,t in zip(keys,flags,counts,ts):
            k=f'{int(k)&0xffffffff:08x}'
            entry={'found':f==5 if f in (0,5) else None,'count':c,'timestamp':t}
            if k in state:
                if state[k]!=entry: state[k]={'found':None,'count':None,'timestamp':None}
            else:state[k]=entry
        result[name]=state
    cards={k:result['I'][k] for k in IDS if k in result['I']}
    if set(cards)!=IDS or any(v['found'] is None for v in cards.values()): raise ValueError('IDs ou estados das cartas incompatíveis')
    groups={}
    for k,g in DATA['groups'].items():
        rows=[result[g['table']].get(i,{}).get('found') for i in g['ids']]
        groups[k]={'found':sum(v is True for v in rows),'total':len(rows),'unknown':sum(v is None for v in rows)}
    if stats is not None:
        try:
            scored,discovered,individual=read_hoop_stats(stats)
            for k,v in individual.items():
                if k in result['U']:result['U'][k]['found']=v
            groups['basketball'].update(found=scored,unknown=0,discovered=discovered,checklist_total=90,source='stats')
        except (ValueError,KeyError,TypeError,IndexError):
            groups['basketball']['source']='collectible-table'
    return cards,result,groups

def read_position(raw):
    # Last saved player position, not a live location or collectible coordinate.
    b=decode(raw)
    n=sum(struct.unpack_from('<II',b,8))
    for i in range(n):
        h,_,_,o,z=struct.unpack_from('<IIIII',b,16+20*i)
        if h==0xe528fe31:
            obj=json.loads(b[o:o+z])['$0x7a47cb05']['$0xe528fe31']['$0x0c928991']
            pos={axis:obj['$'+axis] for axis in ('x','y','z')}
            if all(type(v) in (int,float) and math.isfinite(v) and abs(v)<=16384 for v in pos.values()):return pos
    return None

def read_cards(raw): return read_all(raw)[0]

def find_save(root,slot):
    if root.is_file(): return root
    candidates=[]
    for p in root.rglob('0'):
        if p.is_file() and re.fullmatch(r'v\d+',p.parent.name) and p.parent.parent.name.startswith(slot+'~'):
            candidates.append((p.stat().st_mtime_ns,int(p.parent.name[1:]),p))
    if not candidates:
        for p in root.rglob(slot+'.asav'):
            if p.is_file():candidates.append((p.stat().st_mtime_ns,0,p))
    if not candidates:raise ValueError(f'Nenhum {slot} encontrado. Escolha a pasta saves ou 7952987A.')
    return max(candidates)[2]

PERFIL_RE=re.compile(r'^[a-z0-9_-]{1,40}$')

def normalizar_perfil(nome):
    """Nome do perfil de progresso (ligado ao save, não ao jogo). Minúsculo, sem espaços."""
    nome=str(nome or '').strip().lower().replace(' ','-')
    if not nome:nome='padrao'
    if not PERFIL_RE.match(nome):raise ValueError('Nome de perfil inválido (use letras, números, - ou _).')
    return nome

def arquivo_marcacoes(perfil):
    return USER_DATA/f'marcacoes_{"manuais" if perfil=="padrao" else perfil}.json'

def transparencia_overlay():
    try:t=json.loads((USER_DATA/'config.json').read_text(encoding='utf-8')).get('overlay_transparencia',0)
    except (OSError,ValueError,AttributeError):t=0
    try:return max(0,min(80,int(t)))
    except (TypeError,ValueError):return 0

def coletados_overlay():
    try:c=json.loads((USER_DATA/'config.json').read_text(encoding='utf-8')).get('overlay_coletados','verde')
    except (OSError,ValueError,AttributeError):c='verde'
    return c if c in ('verde','sumir') else 'verde'

def mover_overlay():
    try:return bool(json.loads((USER_DATA/'config.json').read_text(encoding='utf-8')).get('overlay_mover',False))
    except (OSError,ValueError,AttributeError):return False
def zoom_overlay():
    try:z=float(json.loads((USER_DATA/'config.json').read_text(encoding='utf-8')).get('overlay_zoom',0.16))
    except (OSError,ValueError,AttributeError,TypeError):z=0.16
    return max(0.05,min(0.6,z))

def gravar_config(**chaves):
    f=USER_DATA/'config.json'
    try:atual=json.loads(f.read_text(encoding='utf-8'))
    except (OSError,ValueError):atual={}
    if not isinstance(atual,dict):atual={}
    atual.update(chaves)
    try:
        tmp=f.with_suffix('.tmp');tmp.write_text(json.dumps(atual,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(f)
    except OSError:pass

class Perfis:
    """Qual 'perfil' (ligado ao save do usuário, não ao executável) está marcando colecionáveis agora.
    Cada perfil tem seu próprio Dados/marcacoes_<perfil>.json, então trocar de perfil troca o progresso
    mostrado sem apagar o dos outros. 'padrao' usa o arquivo marcacoes_manuais.json já existente."""
    def __init__(self,inicial):
        self.lock=threading.Lock();self.nome=normalizar_perfil(inicial)
    def trocar(self,nome):
        nome=normalizar_perfil(nome)
        with self.lock:self.nome=nome
        return nome
    def atual(self):
        with self.lock:return self.nome
    def listar(self):
        vistos={'padrao'}
        try:
            for f in USER_DATA.glob('marcacoes_*.json'):
                base=f.stem[len('marcacoes_'):]
                vistos.add('padrao' if base=='manuais' else base)
        except OSError:pass
        with self.lock:vistos.add(self.nome)
        return sorted(vistos)

OVERLAY_PATH=Path(__file__).resolve().parent/'overlay.py'

class Overlay:
    """Liga/desliga o minimapa flutuante (overlay.py) como um processo separado, a pedido do mapa no
    navegador. O overlay é uma janela tkinter própria do Windows; aqui só controlamos o processo."""
    def __init__(self,porta):
        self.lock=threading.Lock();self.proc=None;self.porta=porta
    def ligado(self):
        with self.lock:return self.proc is not None and self.proc.poll() is None
    def ligar(self):
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:return True,None
            gravar_config(overlay_porta=self.porta,overlay_mover=False)
            try:
                kwargs={'cwd':str(OVERLAY_PATH.parent)}
                exe=Path(sys.executable)
                if os.name=='nt':
                    # Sem janela de console: pythonw + CREATE_NO_WINDOW; avisos vao para Dados/minimapa.log.
                    if exe.with_name('pythonw.exe').is_file():exe=exe.with_name('pythonw.exe')
                    kwargs['creationflags']=subprocess.CREATE_NO_WINDOW
                self.proc=subprocess.Popen([str(exe),str(OVERLAY_PATH)],**kwargs)
                return True,None
            except OSError as e:
                self.proc=None;return False,str(e)
    def desligar(self):
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                try:self.proc.terminate()
                except OSError:pass
            self.proc=None
        return True

class ManualWatch:
    """Modo manual: nenhum leitor de memória de colecionáveis. Só GPS e a tecla de coleta.
    As marcações ficam no navegador e na cópia em Dados/marcacoes_manuais.json."""
    def __init__(self):self.fix=({},None)
    def card_fixes(self):
        # Correções de posição de cartas confirmadas em sessões anteriores.
        f=USER_DATA/'cartas_correcoes.json'
        try:sig=f.stat().st_mtime_ns
        except OSError:return {}
        if self.fix[1]!=sig:
            try:
                d=json.loads(f.read_text(encoding='utf-8'));self.fix=(d if isinstance(d,dict) else {},sig)
            except (OSError,ValueError):self.fix=({},sig)
        return self.fix[0]
    def poll(self):
        return {'ok':True,'mode':'manual','tables':{},'groups':{},'card_fixes':self.card_fixes()}

class Watch:
    def __init__(self,root,slot):self.root=root;self.slot=slot;self.state=None;self.sig=None;self.lock=threading.Lock()
    def poll(self):
        with self.lock:
            try:
                p=find_save(self.root,self.slot); st=p.stat(); raw=p.read_bytes(); after=p.stat()
                if (st.st_size,st.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or len(raw)!=st.st_size:raise ValueError('Save em gravação; tentando novamente')
                sig=(str(p),hashlib.sha256(raw).hexdigest())
                if self.sig!=sig:
                    cards,tables,groups=read_all(raw)
                    try:position=read_position(raw)
                    except (ValueError,KeyError,TypeError,IndexError,struct.error):position=None
                    self.state={'cards':cards,'tables':tables,'groups':groups,'position':position,'file':str(p),'updated':time.time(),'found':sum(v['found'] for v in cards.values())};self.sig=sig
                return {**self.state,'ok':True,'slot':self.slot}
            except Exception as e:return {**(self.state or {}),'ok':False,'error':str(e),'slot':self.slot}

ENCERRAR=[None]  # funcao que fecha o Tracker (janela ou servidor); definida no main
ENCERRANDO=threading.Event()

# Rodando da pasta do projeto (com .git): a atualizacao automatica ficaria por cima do codigo em teste.
PASTA_DEV=(INSTALL/'.git').exists()

def versao_tupla(v):
    return tuple(int(x) for x in re.findall(r'\d+',str(v))[:4]) or (0,)

class Atualizacao:
    """Procura versoes novas nos Releases do GitHub (repositorio em Interno/atualizacao.json) e aplica.
    O pacote de atualizacao e o proprio ZIP do instalador anexado ao release."""
    def __init__(self):
        self.lock=threading.Lock();self.info={'estado':'parado','atual':VERSION}
        try:cfg=json.loads((INTERNAL/'atualizacao.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):cfg={}
        self.repo=str(cfg.get('repositorio','')).strip().strip('/')
        if not re.fullmatch(r'[\w.-]+/[\w.-]+',self.repo):self.repo=''
    def status(self):
        with self.lock:return dict(self.info,repositorio=self.repo,dev=PASTA_DEV)
    def _set(self,**k):
        with self.lock:self.info.update(k)
    def verificar(self,forcar=False):
        with self.lock:
            if self.info['estado'] in ('verificando','baixando','instalando'):return
            if not forcar and self.info.get('verificado_em',0)>time.time()-3600:return
            self.info.update(estado='verificando')
        threading.Thread(target=self._verificar,daemon=True).start()
    def _verificar(self):
        if not self.repo:
            self._set(estado='sem_repositorio',verificado_em=time.time());return
        try:
            req=urllib.request.Request(f'https://api.github.com/repos/{self.repo}/releases/latest',headers={'User-Agent':'LeonidaTracker/'+VERSION,'Accept':'application/vnd.github+json'})
            with urllib.request.urlopen(req,timeout=10) as r:rel=json.loads(r.read(2*1024*1024))
            tag=str(rel.get('tag_name','')).lstrip('vV')
            asset=next((a for a in rel.get('assets',[]) if str(a.get('name','')).lower().endswith('.zip')),None)
            nova=bool(tag) and versao_tupla(tag)>versao_tupla(VERSION)
            self._set(estado='disponivel' if nova and asset else 'atualizado',nova=tag,notas=str(rel.get('body') or '')[:4000],
                      pagina=rel.get('html_url'),url=(asset or {}).get('browser_download_url'),tamanho=(asset or {}).get('size'),
                      verificado_em=time.time(),erro=None if (asset or not nova) else 'release sem arquivo .zip')
        except urllib.error.HTTPError as e:
            self._set(estado='erro',erro='sem releases publicados' if e.code==404 else f'GitHub respondeu {e.code}',verificado_em=time.time())
        except Exception as e:
            self._set(estado='erro',erro='sem conexão com o GitHub',verificado_em=time.time());print('[atualizacao] '+repr(e),flush=True)
    def instalar(self):
        if PASTA_DEV:
            return False,'Esta é a pasta do projeto (Git): atualize pelo Git, não pelo botão.'
        with self.lock:
            if self.info.get('estado')!='disponivel' or not self.info.get('url'):return False,'Nenhuma atualização disponível.'
            url=self.info['url'];versao=self.info.get('nova','')
            self.info.update(estado='baixando',progresso=0)
        host=urllib.parse.urlparse(url).hostname or ''
        if urllib.parse.urlparse(url).scheme!='https' or not (host=='github.com' or host.endswith('.githubusercontent.com')):
            self._set(estado='erro',erro='endereço de download inesperado');return False,'Endereço de download inesperado.'
        threading.Thread(target=self._instalar,args=(url,versao),daemon=True).start()
        return True,None
    def _instalar(self,url,versao):
        try:
            pasta=Path(tempfile.mkdtemp(prefix='leonida-atualizacao-'))
            destino_zip=pasta/'atualizacao.zip'
            req=urllib.request.Request(url,headers={'User-Agent':'LeonidaTracker/'+VERSION})
            with urllib.request.urlopen(req,timeout=30) as r,open(destino_zip,'wb') as f:
                total=int(r.headers.get('Content-Length') or 0);feito=0
                while True:
                    b=r.read(1<<20)
                    if not b:break
                    f.write(b);feito+=len(b)
                    if total:self._set(progresso=round(feito*100/total))
            with zipfile.ZipFile(destino_zip) as z:
                if z.testzip() is not None or not any(n.endswith('/app/Interno/Programa/tracker.py') for n in z.namelist()):
                    raise ValueError('o arquivo baixado não é uma versão válida do Leonida Tracker')
            # O atualizador roda de uma copia temporaria: pode substituir os arquivos do programa.
            script=pasta/'atualizador.py';shutil.copy2(INTERNAL/'Programa'/'atualizador.py',script)
            exe=Path(sys.executable)
            if os.name=='nt' and exe.with_name('pythonw.exe').is_file():exe=exe.with_name('pythonw.exe')
            subprocess.Popen([str(exe),str(script),'--zip',str(destino_zip),'--destino',str(INSTALL),'--pid',str(os.getpid()),'--versao',versao],
                             cwd=str(pasta),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self._set(estado='instalando',progresso=100)
            print(f'[atualizacao] versao {versao} baixada; fechando para aplicar.',flush=True)
            time.sleep(1.5)  # a pagina mostra "reiniciando" antes de fechar
            if ENCERRAR[0]:ENCERRAR[0]()
        except Exception as e:
            print('[atualizacao] erro: '+repr(e),flush=True)
            self._set(estado='erro',erro='download falhou: '+str(e))

# Item que o F3 marcaria agora (aberto no mapa ou o mais perto), informado pelo mapa; o minimapa mostra o nome.
ALVO_F3={'alvo':None}
ULTIMA_PAGINA=[0.0]  # momento da ultima consulta da pagina do mapa (/api/state)

def preparar_log(nome):
    """Sem janela de console (pythonw ou --janela): tudo que seria impresso vai para Dados/<nome>."""
    try:
        USER_DATA.mkdir(parents=True,exist_ok=True)
        f=open(USER_DATA/nome,'w',encoding='utf-8',buffering=1)
        sys.stdout=sys.stderr=f
    except OSError:pass

def aviso(msg,erro=False):
    """Caixa de mensagem do Windows (no modo janela nao ha console para mostrar avisos)."""
    print(msg,flush=True)
    if os.name=='nt':
        try:ctypes.windll.user32.MessageBoxW(0,msg,'Leonida Tracker',0x10 if erro else 0x40)
        except Exception:pass

def esperar_paginas_fechadas():
    """Modo reserva (sem pywebview): encerra quando nenhuma pagina do mapa consulta o Tracker ha 40 s."""
    inicio=time.time()
    while not ENCERRANDO.is_set():
        ENCERRANDO.wait(5)
        if ULTIMA_PAGINA[0] and time.time()-ULTIMA_PAGINA[0]>40:return
        if not ULTIMA_PAGINA[0] and time.time()-inicio>120:return  # a pagina nunca abriu

def janela_reserva(url):
    edge=None
    for base in (os.environ.get('ProgramFiles(x86)'),os.environ.get('ProgramFiles'),os.environ.get('LOCALAPPDATA')):
        if base and Path(base,'Microsoft','Edge','Application','msedge.exe').is_file():
            edge=Path(base,'Microsoft','Edge','Application','msedge.exe');break
    try:
        if edge:subprocess.Popen([str(edge),'--app='+url],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        else:webbrowser.open(url)
    except OSError:webbrowser.open(url)
    esperar_paginas_fechadas()

def abrir_janela(url):
    """Abre o mapa numa janela propria (WebView2 do Windows, via pywebview). Bloqueia ate a janela fechar."""
    try:
        import webview
    except ImportError as e:
        print('[janela] pywebview indisponivel ('+str(e)+'); abrindo no modo aplicativo do Edge.',flush=True)
        return janela_reserva(url)
    try:
        # Barra de tarefas: identidade e ícone do Leonida em vez do Python (ver identidade_windows.py).
        import identidade_windows as idw
        idw.definir_processo();idw.aplicar_icone('Leonida Tracker',WEB/'leonida.ico');idw.ajustar_atalhos_em_segundo_plano(INSTALL)
    except Exception as e:
        print('[janela] identidade do Windows: '+repr(e),flush=True)
    try:
        webview.create_window('Leonida Tracker',url,width=1440,height=900,min_size=(900,600),background_color='#0f1622',text_select=True)
        # private_mode=False + storage_path: categorias escolhidas e preferencias continuam entre aberturas.
        webview.start(private_mode=False,storage_path=str(USER_DATA/'janela'),icon=str(WEB/'leonida.ico'))
    except Exception as e:
        print('[janela] nao foi possivel abrir a janela propria: '+repr(e)+'; usando o modo aplicativo do Edge.',flush=True)
        janela_reserva(url)


def main():
    USER_DATA.mkdir(parents=True, exist_ok=True)
    ap=argparse.ArgumentParser();ap.add_argument('path',nargs='?');ap.add_argument('--slot',default='SARC0015',choices=['SARC0015','SARC0000']);ap.add_argument('--check',action='store_true');ap.add_argument('--port',type=int,default=8765);ap.add_argument('--no-browser',action='store_true');ap.add_argument('--janela',action='store_true',help='Abre o mapa numa janela propria, sem console'); mode=ap.add_mutually_exclusive_group();mode.add_argument('--gps',action='store_true',help='GPS manual');mode.add_argument('--no-gps',action='store_true',help='Somente saves');mode.add_argument('--gps-ampla',action='store_true',help='Autoriza uma busca completa por processo, se a rápida falhar'); ap.add_argument('--memoria',action='store_true',help='Sem acesso a saves; cartas diretamente da memória'); args=ap.parse_args()
    if args.janela or sys.stdout is None:preparar_log('tracker.log')
    if not args.path and not args.memoria:
        import tkinter as tk
        from tkinter import filedialog
        win=tk.Tk();win.withdraw();args.path=filedialog.askdirectory(title='Selecione a pasta de saves do LARP (7952987A ou saves)');win.destroy()
        if not args.path:return
    w=ManualWatch() if args.memoria else Watch(Path(args.path).expanduser().resolve(),args.slot)
    if args.check:
        result=w.poll(); print(json.dumps({k:v for k,v in result.items() if k not in ('cards','tables')}|{'found_ids':[k for k,v in result.get('cards',{}).items() if v['found']]},ensure_ascii=False));return
    try:cfg_inicial=json.loads((USER_DATA/'config.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):cfg_inicial={}
    if not isinstance(cfg_inicial,dict):cfg_inicial={}
    processo_inicial=cfg_inicial.get('processo')
    perfis=Perfis(cfg_inicial.get('perfil') or 'padrao')
    overlay=Overlay(args.port)
    gps=GPS() if args.gps or args.no_gps else AutoGPS(allow_full=args.gps_ampla,processo=processo_inicial)
    if args.gps:
        print('GPS experimental: confirme os valores atuais no Cheat Engine. Nao reutilize enderecos de uma sessao anterior.')
        try:
            pid=int(input('PID hexadecimal (antes de -larp.exe, ex. 00005AF4): ').strip(),16)
            address=int(input('Endereco X hexadecimal (ex. 1340CE570): ').strip(),16)
            if not 0<pid<=0xffffffff or not 0<address<=0x7fffffffffff-12:raise ValueError('PID ou endereco fora do intervalo')
            gps=GPS(pid,address)
            print('GPS:',gps.poll())
        except (ValueError,EOFError) as e:print('GPS nao iniciado:',e)
    hk=Hotkey(gps);tiles=TileCache();atualizacao=Atualizacao();atualizacao.verificar()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get('Host') not in {f'127.0.0.1:{args.port}',f'localhost:{args.port}'}:self.send_error(403);return
            if self.path=='/api/state': ULTIMA_PAGINA[0]=time.time(); content=json.dumps({**w.poll(),'version':VERSION,'hotkey':hk.poll()},ensure_ascii=False).encode();mime='application/json; charset=utf-8'
            elif self.path.startswith('/api/tecla?depois='):
                # Fica esperando o proximo aperto da tecla de coleta (ate 20 s) e responde na hora.
                try:depois=int(self.path.split('=',1)[1])
                except ValueError:self.send_error(400);return
                content=json.dumps(hk.esperar(depois),ensure_ascii=False).encode();mime='application/json; charset=utf-8'
            elif TILE_RE.match(self.path):
                style,z,_,y,x=TILE_RE.match(self.path).groups();z=int(z)
                if int(x)>=4*2**z or int(y)>=4*2**z:self.send_error(404);return
                data,how=tiles.get(style,z,int(y),int(x))
                if data is None:
                    self.send_response(503);self.send_header('Content-Type','text/plain; charset=utf-8')
                    self.send_header('Cache-Control','no-store');self.send_header('X-Tile',how);self.end_headers();self.wfile.write(how.encode());return
                self.send_response(200);self.send_header('Content-Type','image/webp')
                self.send_header('Cache-Control','public, max-age=604800');self.send_header('X-Tile',how)
                self.end_headers();self.wfile.write(data);return
            elif self.path=='/api/alvo':
                content=json.dumps(ALVO_F3,ensure_ascii=False).encode();mime='application/json; charset=utf-8'
            elif self.path=='/api/marcacoes':
                f=arquivo_marcacoes(perfis.atual())
                content=f.read_bytes() if f.is_file() else b'null';mime='application/json; charset=utf-8'
            elif self.path=='/api/perfis':
                content=json.dumps({'atual':perfis.atual(),'lista':perfis.listar()},ensure_ascii=False).encode();mime='application/json; charset=utf-8'
            elif self.path=='/api/gps':content=json.dumps(gps.poll(),ensure_ascii=False).encode();mime='application/json; charset=utf-8'
            elif self.path in ('/api/atualizacao','/api/atualizacao?verificar=1'):
                atualizacao.verificar(forcar=self.path.endswith('=1'))
                content=json.dumps(atualizacao.status(),ensure_ascii=False).encode();mime='application/json; charset=utf-8'
            elif self.path=='/api/overlay':content=json.dumps({'ligado':overlay.ligado(),'transparencia':transparencia_overlay(),'zoom':zoom_overlay(),'coletados':coletados_overlay(),'mover':mover_overlay()}).encode();mime='application/json; charset=utf-8'
            elif self.path in ('/data.json','/icon_manifest.json'):content=((ROOT if self.path=='/data.json' else WEB)/self.path[1:]).read_bytes();mime='application/json; charset=utf-8'
            elif self.path.startswith('/icons/') and self.path.count('/')==2 and self.path.endswith('.svg'):
                name=self.path.split('/')[-1]
                if not name[:-4].replace('-','').isalnum() or not (WEB/'icons'/name).is_file():self.send_error(404);return
                content=(WEB/'icons'/name).read_bytes();mime='image/svg+xml'
            elif self.path in ('/', '/?v='+VERSION):content=(WEB/'index.html').read_bytes();mime='text/html; charset=utf-8'
            else:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(content)
        def do_POST(self):
            # Copia das marcacoes manuais do mapa em Dados/marcacoes_manuais.json. Nada vai para o jogo.
            origin=self.headers.get('Origin')
            if self.headers.get('Host') not in {f'127.0.0.1:{args.port}',f'localhost:{args.port}'} or (origin and origin not in {f'http://127.0.0.1:{args.port}',f'http://localhost:{args.port}'}):self.send_error(403);return
            if self.path=='/api/gps/processo':
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    d=json.loads(self.rfile.read(n)) if 0<n<=256 else {}
                    nome=normalizar_processo(d.get('nome',''))
                except (ValueError,TypeError,KeyError):self.send_error(400);return
                if hasattr(gps,'trocar'):
                    nome=gps.trocar(nome);gravar_config(processo=nome)
                    content=json.dumps({'ok':True,'processo':nome},ensure_ascii=False).encode()
                else:
                    content=json.dumps({'ok':False,'erro':'Troca de executável não se aplica neste modo de GPS.'},ensure_ascii=False).encode()
                self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(content);return
            if self.path=='/api/alvo':
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    d=json.loads(self.rfile.read(n)) if 0<n<=2048 else {}
                    a=d.get('alvo')
                    ALVO_F3['alvo']=None if not isinstance(a,dict) else {k:str(a.get(k,''))[:120] for k in ('key','nome','categoria')}
                except (ValueError,TypeError):self.send_error(400);return
                self.send_response(204);self.send_header('Cache-Control','no-store');self.end_headers();return
            if self.path=='/api/perfil':
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    d=json.loads(self.rfile.read(n)) if 0<n<=256 else {}
                    nome=perfis.trocar(d.get('nome',''))
                except (ValueError,TypeError,KeyError):self.send_error(400);return
                gravar_config(perfil=nome)
                content=json.dumps({'ok':True,'perfil':nome,'lista':perfis.listar()},ensure_ascii=False).encode()
                self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(content);return
            if self.path=='/api/atualizacao/instalar':
                ok,erro=atualizacao.instalar()
                content=json.dumps({'ok':ok,'erro':erro},ensure_ascii=False).encode()
                self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(content);return
            if self.path=='/api/marcacoes/backup':
                # Copia de seguranca antes de "Recomecar do zero".
                f=arquivo_marcacoes(perfis.atual());ok=True;nome=None
                if f.is_file():
                    destino=f.with_name(f.stem+'.backup-'+time.strftime('%Y%m%d-%H%M%S')+'.json')
                    try:destino.write_bytes(f.read_bytes());nome=destino.name
                    except OSError:ok=False
                content=json.dumps({'ok':ok,'arquivo':nome}).encode()
                self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(content);return
            if self.path=='/api/overlay/config':
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    d=json.loads(self.rfile.read(n)) if 0<n<=256 else {}
                    novo={}
                    if 'transparencia' in d:
                        t=int(d['transparencia'])
                        if not 0<=t<=80:raise ValueError
                        novo['overlay_transparencia']=t
                    if 'zoom' in d:
                        z=round(float(d['zoom']),3)
                        if not 0.05<=z<=0.6:raise ValueError
                        novo['overlay_zoom']=z
                    if 'coletados' in d:
                        if d['coletados'] not in ('verde','sumir'):raise ValueError
                        novo['overlay_coletados']=d['coletados']
                    if 'mover' in d:
                        if not isinstance(d['mover'],bool):raise ValueError
                        novo['overlay_mover']=d['mover']
                    if 'x' in d or 'y' in d:
                        x,y=int(d['x']),int(d['y'])
                        if not (-20000<=x<=20000 and -20000<=y<=20000):raise ValueError
                        novo['overlay_x'],novo['overlay_y']=x,y
                    if not novo:raise ValueError
                except (ValueError,TypeError,KeyError):self.send_error(400);return
                gravar_config(**novo)
                content=json.dumps({'ok':True,**novo}).encode()
                self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(content);return
            if self.path=='/api/overlay':
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    d=json.loads(self.rfile.read(n)) if 0<n<=256 else {}
                    ligar=bool(d.get('ligado'))
                except (ValueError,TypeError):self.send_error(400);return
                ok,erro=overlay.ligar() if ligar else (overlay.desligar(),None)
                content=json.dumps({'ok':ok,'ligado':overlay.ligado(),'erro':erro},ensure_ascii=False).encode()
                self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(content);return
            if self.path!='/api/marcacoes':self.send_error(404);return
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=4*1024*1024:raise ValueError
                v=json.loads(self.rfile.read(n))
                if not isinstance(v,dict) or not isinstance(v.get('manual'),dict) or not isinstance(v.get('links'),dict):raise ValueError
                f=arquivo_marcacoes(perfis.atual())
                try:old=json.loads(f.read_text(encoding='utf-8'))
                except (OSError,ValueError):old=None
                if isinstance(old,dict) and (old.get('saved') or 0)>(v.get('saved') or 0):raise PermissionError  # copia mais nova ja gravada
                f.parent.mkdir(parents=True,exist_ok=True);tmp=f.with_suffix('.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False),encoding='utf-8');tmp.replace(f)
                content=b'{"ok":true}'
            except PermissionError:content=b'{"ok":false,"stale":true}'
            except (ValueError,TypeError,OSError):self.send_error(400);return
            self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(content)
        def log_message(self,*a):pass
    try:server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError as e:
        if args.janela:aviso('O Leonida Tracker já está aberto (ou outro programa está usando a porta '+str(args.port)+').')
        else:print('Não foi possível abrir a porta do Tracker. Feche a versão anterior antes de iniciar. '+str(e),flush=True)
        hk.close();gps.close();raise SystemExit(1)
    url=f'http://127.0.0.1:{args.port}/?v={VERSION}';print('Leonida Tracker v'+VERSION+': '+url+' — mantenha esta janela aberta. Ctrl+C encerra.',flush=True)
    def encerrar():
        ENCERRANDO.set()
        try:
            import webview
            for janela in list(webview.windows):janela.destroy()
            if webview.windows:return
        except Exception:pass
        threading.Thread(target=server.shutdown,daemon=True).start()
    ENCERRAR[0]=encerrar
    if args.janela:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:abrir_janela(url)
        finally:
            print('[janela] fechada: encerrando o Tracker.',flush=True)
            server.shutdown();server.server_close()
            hk.close();gps.close();overlay.desligar()
        return
    if not args.no_browser:threading.Timer(.4,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.server_close()
        hk.close();gps.close();overlay.desligar()
if __name__=='__main__':
    if '--janela' in sys.argv:
        try:main()
        except SystemExit:raise
        except Exception:
            import traceback;traceback.print_exc()
            aviso('O Leonida Tracker encontrou um erro ao abrir.\n\nDetalhes em Dados\\tracker.log (mande esse arquivo para diagnóstico).',erro=True)
            raise SystemExit(1)
    else:main()
