"""Explicit, one-time read-only diagnostic for LarpCity story-mode collection records.
No save files, writes to game memory, debugging, or injection. Local report only.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent / 'Programa'))
import json,struct,time,zipfile,threading,sys
from pathlib import Path
from auto_gps import WindowsAPI,CHUNK,QUICK_RANGE,candidate
from app_paths import BASE, REPORTS
ROOT=BASE
REF=json.loads((ROOT/'memory_ids.json').read_text())
CARDS=json.loads((ROOT/'data.json').read_text(encoding='utf-8'))['cards']
STRIDES=(4,8,12,16,20,24,28,32,40,48,56,64,80,96,112,128)
MAX_HITS=128

def anchors(target=None):
    # First IDs from stable ordered tables; known previously collected cards and optional target.
    a={f'{k}_start':v[0] for k,v in REF.items()}
    a.update({'known_carl':0x08FB3D65,'known_asher':0xF50A7B2F})
    if target is not None:a['target']=target
    return a

def scan(mem, patterns, stop=None, progress=lambda n,t:None):
    stop=stop or threading.Event(); found={k:set() for k in patterns};counts={k:0 for k in patterns}
    enc={k:struct.pack('<I',v) for k,v in patterns.items()};read=0;last=0
    for base,size in mem.regions():
        tail=b''
        for off in range(0,size,CHUNK):
            if stop.is_set() or not mem.alive():raise RuntimeError('Jogo encerrado ou busca interrompida.')
            n=min(CHUNK,size-off); raw=mem.read(base+off,n)
            if raw is None:tail=b'';continue
            block=tail+raw;origin=base+off-len(tail)
            for k,p in enc.items():
                i=block.find(p)
                while i>=0:
                    a=origin+i
                    if a%4==0:
                        counts[k]+=1
                        if len(found[k])<MAX_HITS:found[k].add(a)
                    i=block.find(p,i+1)
            tail=block[-3:];read+=n
            now=time.monotonic()
            if now-last>=1:progress(read,counts.copy());last=now
            if stop.wait(.001):raise RuntimeError('Interrompido.')
    progress(read,counts.copy());return {k:sorted(v) for k,v in found.items()},counts,read

def locate_tables(mem,hits):
    tables=[]
    for k,ids in REF.items():
        for a in hits.get(k+'_start',[]):
            for stride in STRIDES:
                # Verify the first 8 IDs and several later IDs, avoiding false matches.
                first=mem.read(a,stride*7+4)
                if first is None or any(struct.unpack_from('<I',first,j*stride)[0]!=ids[j] for j in range(8)):continue
                checks=[len(ids)//4,len(ids)//2,3*len(ids)//4,len(ids)-1]
                if not all(mem.read(a+i*stride,4)==struct.pack('<I',ids[i]) for i in checks):continue
                tables.append({'table':k,'address':a,'stride':stride,'records':len(ids)})
    return tables

def windows(tables,hits):
    # Full matched table with nearby metadata; limited per-ID context as fallback.
    out=[]
    for t in tables[:16]:
        a=t['address'];end=a+t['stride']*(t['records']-1)+4
        lo=max(0,(a-16384)//4096*4096);hi=((end+32768+4095)//4096)*4096
        out.append({'kind':'table','label':t['table'],'base':lo,'size':hi-lo,'anchor':a,'stride':t['stride']})
    for label,addresses in hits.items():
        for a in addresses[:32]:
            if any(w['base']<=a<w['base']+w['size'] for w in out):continue
            out.append({'kind':'id','label':label,'base':max(0,a-128),'size':256,'anchor':a})
    return out

def capture(mem,areas):
    if not mem.alive():raise RuntimeError('O processo original foi encerrado. Recomece o teste.')
    result=[]
    for w in areas:
        # Read per page for the large matched tables. Record holes rather than treating zero as real data.
        pieces=[];holes=[];start=w['base'];size=w['size'];i=0
        while i<size:
            a=start+i;n=min(size-i,4096-a%4096);raw=mem.read(a,n)
            if raw is None:holes.append([i,n]);raw=b'\0'*n
            pieces.append(raw);i+=n
        result.append((b''.join(pieces),holes))
    if not mem.alive():raise RuntimeError('O processo original foi encerrado durante a captura.')
    return result

def summary(before,after):
    return [sum(a!=b for a,b in zip(x[0],y[0])) if not x[1] and not y[1] else None for x,y in zip(before,after)]

def choose_target():
    q=input('Nome ou ID hexadecimal da carta que vai coletar (Enter se nao souber): ').strip().lower()
    if not q:return None,None
    rows={r['save_id']:r for r in CARDS if q in r['name'].lower() or q.removeprefix('0x')==r['save_id']}
    if not rows:print('Carta nao encontrada. Continuando com os IDs conhecidos.');return None,None
    options=list(rows.values())
    if len(options)>1:
        for i,r in enumerate(options[:50],1):print(f'{i}: {r["name"]} ({r["save_id"]})')
        try:i=int(input('Escolha o numero (0 para pular): '));r=options[i-1] if 1<=i<=min(50,len(options)) else None
        except ValueError:r=None
    else:r=options[0]
    if r:print('Alvo:',r['name'],r['save_id']);return int(r['save_id'],16),r['name']
    return None,None

def main():
    print('LEONIDA - DIAGNOSTICO DE COLECIONAVEIS (somente leitura)')
    print('Modo historia. Carregue o personagem e fique perto de UMA carta ainda nao coletada.')
    print('Uma unica busca inicial de memoria pode afetar o FPS; depois so le os locais candidatos.')
    print('Nao precisa salvar, nem abrir Cheat Engine. Nao reinicie o jogo durante o teste.')
    target,name=choose_target();api=WindowsAPI();pids=api.pids()
    if len(pids)!=1:raise RuntimeError('Preciso de exatamente um larp.exe aberto. Encontrados: '+str(pids))
    mem=api.open(pids[0]);REPORTS.mkdir(parents=True,exist_ok=True);path=REPORTS/('Diagnostico_colecionaveis_'+time.strftime('%Y%m%d_%H%M%S')+'.zip')
    try:
        input('Pressione Enter quando estiver parado perto da carta, SEM pegar ainda...')
        def progress(n,counts):print(f'\rLidos {n//1048576} MiB | ocorrencias {sum(counts.values())}   ',end='',flush=True)
        started=time.monotonic(); hits,counts,n=scan(mem,anchors(target),progress=progress);print()
        tables=locate_tables(mem,hits);areas=windows(tables,hits)
        meta={'pid':pids[0],'target':name,'target_id':f'{target:08x}' if target is not None else None,'hits':hits,'counts':counts,'scanned_bytes':n,'scan_seconds':round(time.monotonic()-started,2),'tables':tables,'areas':areas,'phases':{},'note':'Read-only memory observations; no save reads. Holes are invalid, not actual zeros.'}
        print('Tabelas ordenadas candidatas:',len(tables),'| Regioes pequenas para comparar:',len(areas))
        if not areas:
            with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('relatorio.json',json.dumps(meta,indent=2))
            print('Nenhum candidato. Envie o relatorio:',path.name);return
        def savephase(z,label):
            cap=capture(mem,areas);meta['phases'][label]=[{'holes':holes} for _,holes in cap]
            for i,(raw,_) in enumerate(cap):z.writestr(f'{label}/{i:03d}.bin',raw)
            return cap
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
            before=savephase(z,'antes');time.sleep(1);idle=savephase(z,'antes_idle')
            print('ANTES registrado. Volte ao jogo, pegue APENAS uma carta e NAO salve manualmente.')
            input('Volte aqui imediatamente depois de coletar e pressione Enter...')
            after=savephase(z,'depois');time.sleep(1);later=savephase(z,'depois_idle')
            meta['changed_idle_before']=summary(before,idle);meta['changed_collection']=summary(idle,after);meta['changed_idle_after']=summary(after,later)
            z.writestr('relatorio.json',json.dumps(meta,indent=2))
        print('Diagnostico concluido:',path.name)
        print('Envie esse ZIP para analise. Nenhuma coleta foi marcada automaticamente ainda.')
    finally:mem.close()

if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,ValueError,KeyboardInterrupt) as e:print('\nDiagnostico interrompido:',e);sys.exit(1)
