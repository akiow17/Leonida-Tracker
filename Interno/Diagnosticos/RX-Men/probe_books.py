"""Read-only story mode diagnostic. No save access, no writes to game."""
import json,struct,time,zipfile,threading,math
from pathlib import Path
from memory_read import WindowsAPI,scan,QUICK_RANGE,candidate
ROOT=Path(__file__).resolve().parent
REPORTS=ROOT.parents[2]/'Dados'/'Diagnosticos'
S=json.loads((ROOT/'seed.json').read_text(encoding='utf8'))
IDS=[int(k,16) for k in S['sequence']]
BOUNDS=[(0x130000000,0x132000000),(0x114000000,0x119000000),(0x119000000,0x11b000000),(0x12c000000,0x130000000),(0x105000000,0x106000000)]
def q(x):return struct.pack('<Q',x)
def readrow(mem,a):
 r=mem.read(a,48)
 if not r or len(r)!=48:return None
 v,p=struct.unpack_from('<QQ',r)
 if not (0x700000000000<=v<0x800000000000 and 0x10000<=p<0x800000000000 and p%8==0):return None
 m=mem.read(p,16)
 if not m or len(m)!=16:return None
 mv,k=struct.unpack('<QQ',m)
 if not(0x700000000000<=mv<0x800000000000 and 0<k<=0xffffffff):return None
 return dict(address=a,id=f'{k:08x}',vtable=v,meta=p,meta_vtable=mv,index=struct.unpack_from('<I',r,16)[0],state=r[32],aux=struct.unpack_from('<Q',r,24)[0],raw=r.hex())
def validate(mem,a):
 rows=[readrow(mem,a+i*48) for i in range(len(IDS))]
 if any(r is None for r in rows):return None
 if [int(r['id'],16) for r in rows]!=IDS or any(r['index']!=0 for r in rows):return None
 if len({(r['vtable'],r['meta_vtable']) for r in rows})!=1:return None
 return rows
def find(mem,patterns):
 hits={p:set() for p in patterns};total=0
 for lo,hi in BOUNDS:
  for base,n in mem.regions((lo,hi)):
   end=min(base+n,hi);base=max(base,lo);tail=b''
   for a in range(base,end,4*1024*1024):
    if not mem.alive():raise RuntimeError('Jogo encerrado.')
    raw=mem.read(a,min(end-a,4*1024*1024))
    if not raw:tail=b'';continue
    b=tail+raw;origin=a-len(tail);total+=len(raw)
    for p in patterns:
     i=b.find(p)
     while i>=0:
      h=origin+i
      if h%8==0:hits[p].add(h)
      if len(hits[p])>4096:raise RuntimeError('Padrao ambiguo.')
      i=b.find(p,i+1)
    tail=b[-7:]
 print(f'Leitura limitada: {total/1048576:.1f} MiB',flush=True)
 return hits
def locate(mem):
 if mem.pid==S['pid'] and validate(mem,S['base']):return S['base'],'endereco anterior validado'
 print('Localizando metadados de dois livros...',flush=True)
 anchors=[(0,IDS[0]),(9,IDS[9])];hits=find(mem,[q(k) for _,k in anchors]);meta={}
 for off,k in anchors:
  for h in hits[q(k)]:
   m=mem.read(h-8,16)
   if m and len(m)==16:
    v,x=struct.unpack('<QQ',m)
    if 0x700000000000<=v<0x800000000000 and x==k:meta[h-8]=off
 if not meta or len(meta)>32:raise RuntimeError('Metadados ausentes ou ambiguos. Nao leia novos livros.')
 print('Localizando referencias...',flush=True)
 hits=find(mem,[q(p) for p in meta]);bases=set()
 for p,i in meta.items():
  for h in hits[q(p)]:
   a=h-8-i*48
   if validate(mem,a):bases.add(a)
 if len(bases)!=1:raise RuntimeError(f'Tabela nao localizada de forma unica ({len(bases)}).')
 return bases.pop(),'pesquisa por IDs'
def capture(mem,a,extended=False):
 if not mem.alive() or not validate(mem,a):raise RuntimeError('Tabela mudou ou jogo fechado. Nao continue.')
 out={}
 for i in range(-43,24):
  r=readrow(mem,a+i*48)
  if r:
   r['relative_index']=i
   if extended:
    m=mem.read(r['meta'],96);r['metadata_raw']=m.hex() if m else None
   out[str(i)]=r
 return out
def diff(b0,b1,a0,a1):
 out=[]
 for i in set(b0)&set(b1)&set(a0)&set(a1):
  r=[s[i] for s in (b0,b1,a0,a1)]
  if len({(x['id'],x['index'],x['meta'],x['vtable']) for x in r})!=1:continue
  v=[(x['state'],x['aux']) for x in r]
  if v[0]==v[1] and v[2]==v[3] and v[1]!=v[2]:out.append(dict(id=r[0]['id'],index=r[0]['index'],relative_index=int(i),before=v[1],after=v[2]))
 return sorted(out,key=lambda r:r['relative_index'])
def main():
 report={'source':'save diff and previous memory report','tests':[]}; mem=None
 REPORTS.mkdir(parents=True,exist_ok=True)
 path=REPORTS/('Diagnostico_livros_'+time.strftime('%Y%m%d_%H%M%S')+'.zip')
 try:
  print('LEONIDA - LIVROS, REVISTAS E QUADRINHOS | SOMENTE LEITURA\nCarregue o personagem no modo historia. Nao leia um titulo novo antes do aviso.')
  api=WindowsAPI();pids=api.pids()
  if len(pids)!=1:raise RuntimeError('Abra exatamente um larp.exe.')
  mem=api.open(pids[0]);report['pid']=mem.pid
  a,mode=locate(mem);report.update(base=a,mode=mode,baseline=capture(mem,a,True))
  print('15/15 registros da sequencia validados.')
  rows=validate(mem,a);print('Estados 5:',sum(r['state']==5 for r in rows))
  print('Passion B.C. (ID confirmado no save):',next(r['state'] for r in rows if r['id']=='f117fc1a'))
  print('Enter para gerar somente o relatorio atual; ou T para testar novos titulos.')
  if input('Opcao: ').strip().lower()!='t':return
  h,_=scan(mem,threading.Event(),bounds=QUICK_RANGE);gps=h[0] if h and len(h)==1 else None
  while True:
   pos=candidate(mem,gps) if gps else None
   if pos:
    near=sorted(S['points'],key=lambda p:math.hypot(p['x']-pos['x'],p['y']-pos['y']))[:3]
    for p in near:print(p['name'],round(math.hypot(p['x']-pos['x'],p['y']-pos['y']),1),'unidades')
   name=input('Nome do titulo ainda NAO lido (F = finalizar): ').strip()
   if name.lower()=='f':break
   if not name:continue
   b0=capture(mem,a);time.sleep(2);b1=capture(mem,a)
   print('ANTES registrado. Leia o titulo inteiro e feche a leitura, sem salvar.')
   ok=input('Enter depois de ler, N se nao conseguiu: ').strip().lower()!='n'
   time.sleep(2);a0=capture(mem,a);time.sleep(5);a1=capture(mem,a)
   changes=diff(b0,b1,a0,a1);report['tests'].append(dict(title=name,success_reported=ok,position=pos,changes=changes,snapshots=[b0,b1,a0,a1]))
   for r in changes:print(r)
   print(len(changes),'alteracoes persistentes; teste registrado.')
 except (OSError,RuntimeError,ValueError,KeyboardInterrupt,EOFError,struct.error) as e:report['error']=str(e);print('Interrompido:',e)
 finally:
  if mem:mem.close()
  with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('relatorio.json',json.dumps(report,ensure_ascii=False))
  print('Envie:',path.name)
if __name__=='__main__':main()
