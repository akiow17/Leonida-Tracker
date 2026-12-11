"""Audit candidate records from larp.exe. Read only; no saves or Tracker changes."""
import json,struct,threading,time,zipfile,sys,collections,traceback
from pathlib import Path
from auto_gps import WindowsAPI,CHUNK
ROOT=Path(__file__).resolve().parent
CFG=json.loads((ROOT/'alvos.json').read_text())
IDS={g:{int(k,16) for k in keys} for g,keys in CFG['ids'].items()}
GROUP={k:g for g,keys in IDS.items() for k in keys}
SCOPE=(0x100000000,0x180000000)
TAG=0x49121ec5

def q(v):return struct.pack('<Q',v)
def ptr(v):return 0x10000<=v<0x800000000000 and v%8==0

def scan(mem,patterns,stop,scope,label):
    hits={k:set() for k in patterns}; total=0;miss=0;last=time.monotonic();start=last
    for base,size in mem.regions(scope):
        end=base+size
        if scope:base=max(base,scope[0]);end=min(end,scope[1])
        tail=b''
        for a in range(base,end,CHUNK):
            if stop.is_set() or not mem.alive():raise RuntimeError('Jogo fechado ou pesquisa interrompida.')
            n=min(CHUNK,end-a);b=mem.read(a,n)
            if not b:miss+=n;tail=b'';continue
            total+=len(b);raw=tail+b;origin=a-len(tail)
            for name,p in patterns.items():
                i=raw.find(p)
                while i>=0:
                    h=origin+i
                    if h%8==0:hits[name].add(h)
                    if len(hits[name])>150000:raise ValueError('Excesso de candidatos: '+name)
                    i=raw.find(p,i+1)
            tail=raw[-7:]
            now=time.monotonic()
            if now-last>=4:
                print(f'[{label}] {total/1048576:.0f} MiB; {sum(map(len,hits.values()))} candidatos.',flush=True);last=now
            if stop.wait(.001):raise RuntimeError('Interrompido.')
    return hits,dict(bytes_read=total,bytes_unavailable=miss,seconds=round(time.monotonic()-start,2),counts={k:len(v) for k,v in hits.items()})

def inspect(mem,a,n):
    raw=mem.read(a,n)
    if raw is None or len(raw)!=n:return None,'registro ilegivel'
    v=struct.unpack_from('<Q',raw)[0];p=struct.unpack_from('<Q',raw,48 if n==80 else 8)[0]
    if not ptr(p):return None,'ponteiro invalido'
    meta=mem.read(p,16)
    if meta is None or len(meta)!=16:return None,'metadado ilegivel'
    mv,k=struct.unpack('<2Q',meta)
    if k not in GROUP:return None,'id fora das categorias'
    row=dict(group=GROUP[k],id=f'{k:08x}',address=a,metadata=p,vtable=v,metadata_vtable=mv,raw=raw.hex(),meta_raw=meta.hex(),stride=n)
    if n==80:
        row.update(vtable2=struct.unpack_from('<Q',raw,16)[0],tag=struct.unpack_from('<Q',raw,24)[0],aux=struct.unpack_from('<I',raw,8)[0],state=struct.unpack_from('<I',raw,36)[0])
    else:row.update(state=raw[32],timestamp=struct.unpack_from('<Q',raw,24)[0])
    return row,'id conhecido'

def summarize(rows):
    result={}
    for g in IDS:
        for n in (48,80):
            rr=[r for r in rows if r['group']==g and r['stride']==n];by=collections.Counter(r['id'] for r in rr)
            result[f'{g}/{n}']=dict(expected=len(IDS[g]),unique_ids=len(by),records=len(rr),missing=sorted(f'{k:08x}' for k in IDS[g] if f'{k:08x}' not in by),duplicates={k:v for k,v in by.items() if v>1},types=[dict(vtable=t[0],metadata_vtable=t[1],vtable2=t[2],count=c) for t,c in collections.Counter((r['vtable'],r['metadata_vtable'],r.get('vtable2')) for r in rr).items()])
    return result

def audit(mem,stop,report,scope):
    # Use a 32-bit tag to capture variants that the old exact QWORD test rejects.
    anchors={g:sorted(IDS[g])[:3] for g in ('basketball','reading')}
    pats={'tag80':struct.pack('<I',TAG)}
    pats.update({f'{g}:{k:08x}':q(k) for g,keys in anchors.items() for k in keys})
    print('Etapa 1/2: marcador de 80 bytes e metadados de referencia.',flush=True)
    h,stats=scan(mem,pats,stop,scope,'1/2');report['phase1']=stats
    records={};reasons=collections.Counter();tag_details=collections.Counter();meta_candidates=[]
    for a in sorted(h['tag80']):
        r,reason=inspect(mem,a-24,80);reasons[reason]+=1
        if r:records[(r['address'],80)]=r
        else:
            b=mem.read(a-24,80)
            if b and len(b)==80:tag_details[(hex(struct.unpack_from('<Q',b)[0]),hex(struct.unpack_from('<Q',b,24)[0]))]+=1
    report['tag_rejection_counts']=dict(reasons);report['tag_other_types']=[{'vtable':k[0],'tag':k[1],'count':v} for k,v in tag_details.most_common(50)]
    delta_votes=collections.defaultdict(set);meta_refs={}
    for g,keys in anchors.items():
        for k in keys:
            for a in sorted(h[f'{g}:{k:08x}']):
                raw=mem.read(a-8,16)
                if not raw or len(raw)!=16:continue
                mv,mid=struct.unpack('<2Q',raw)
                if mid!=k or not (0x700000000000<=mv<0x800000000000) or not ptr(mv):continue
                meta_candidates.append(dict(group=g,id=f'{k:08x}',address=a-8,vtable=mv))
                if g=='reading':delta_votes[mv-CFG['old_reading_meta']].add(k)
                if g=='basketball':meta_refs[a-8]=k
    report['metadata_candidates']=meta_candidates
    deltas=sorted(d for d,ks in delta_votes.items() if len(ks)>=2)
    report['relocation_hypotheses']=[dict(delta=d,reading_anchor_ids=[f'{k:08x}' for k in sorted(ks)]) for d,ks in delta_votes.items()]
    report['records']=list(records.values());report['summary']=summarize(report['records'])
    # One shared scan for type hypotheses and anchor metadata references.
    pats2={}
    for d in deltas[:4]:
        for field in ('old_80_type','old_basket_type','old_reading_type'):
            v=CFG[field]+d
            if 0x700000000000<=v<0x800000000000:pats2[f'type:{field}:{v:x}']=q(v)
    for a in sorted(meta_refs)[:32]:pats2[f'ref:{a:x}']=q(a)
    if not pats2:report['phase2']={'skipped':'nenhum metadado ou tipo candidato'};return
    print('Etapa 2/2: tipos realocados e referencias; sem exigir ordem ou tabela completa.',flush=True)
    h2,stats=scan(mem,pats2,stop,scope,'2/2');report['phase2']=stats
    for name,hits in h2.items():
        for a in sorted(hits):
            stride=80 if 'old_80_type' in name else 48
            addr=a-8 if name.startswith('ref:') else a
            r,reason=inspect(mem,addr,stride);reasons['etapa2: '+reason]+=1
            if r:records[(addr,stride)]=r
    # Re-read candidate identity/state to distinguish stable records from transient copies.
    for r in records.values():
        newer,reason=inspect(mem,r['address'],r['stride'])
        r['identity_stable']=bool(newer and all(newer[k]==r[k] for k in ('id','metadata','vtable','metadata_vtable')))
        if newer:r['second_state']=newer['state'];r['second_raw']=newer['raw']
    report['rejection_counts']=dict(reasons);report['records']=list(records.values());report['summary']=summarize(report['records'])

def main():
    print('LEONIDA - AUDITORIA DAS 3 TABELAS\nSomente leitura de larp.exe. Nao coleta, nao usa saves e nao altera o Tracker.')
    api=WindowsAPI();pids=api.pids()
    if len(pids)!=1:raise RuntimeError('Deixe exatamente um larp.exe aberto, com personagem carregado.')
    mode=input('Enter = faixas anteriores (recomendado); A = toda a memoria gravavel (mais lento): ').strip().upper()
    scope=None if mode=='A' else SCOPE
    mem=api.open(pids[0]);stop=threading.Event();report=dict(version='auditoria-3-tabelas-1',pid=mem.pid,scope=scope,complete=False)
    path=ROOT/('Diagnostico_3_tabelas_'+time.strftime('%Y%m%d_%H%M%S')+'.zip')
    try:
        audit(mem,stop,report,scope);report['complete']=True
    except (Exception,KeyboardInterrupt) as e:
        report['error']=repr(e);report['traceback']=traceback.format_exc();print('Interrompido:',e)
    finally:
        mem.close()
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('relatorio.json',json.dumps(report,indent=2,ensure_ascii=False))
        for k,s in report.get('summary',{}).items():
            if k.startswith('reading'):continue
            print(k,':',s['unique_ids'],'/',s['expected'],'IDs;',s['records'],'registros; duplicados:',len(s['duplicates']))
        print('ENVIE ESTE ZIP:',path,flush=True)
if __name__=='__main__':
    try:main()
    except Exception as e:print('Erro:',e);sys.exit(1)
