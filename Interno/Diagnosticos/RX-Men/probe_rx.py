import json,time,zipfile
from pathlib import Path
from probe_books import locate,capture,WindowsAPI,readrow
ROOT=Path(__file__).resolve().parent
REPORTS=ROOT.parents[2]/'Dados'/'Diagnosticos'
REPORTS.mkdir(parents=True,exist_ok=True)
p=REPORTS/('Diagnostico_RXMen_'+time.strftime('%Y%m%d_%H%M%S')+'.zip');out={};mem=None
try:
    api=WindowsAPI();pids=api.pids()
    if len(pids)!=1:raise RuntimeError('Abra exatamente um larp.exe com personagem carregado.')
    mem=api.open(pids[0]);base,mode=locate(mem);out.update(pid=mem.pid,base=base,mode=mode)
    first=capture(mem,base,True);time.sleep(1);second=capture(mem,base,True)
    before=json.loads((ROOT/'baseline.json').read_text());changes=[]
    for k,r in second.items():
        b=before.get(k);f=first.get(k)
        if b and f and b['id']==r['id']==f['id'] and b['index']==r['index']==f['index'] and f['state']==r['state'] and b['state']!=r['state']:
            changes.append(dict(id=r['id'],index=r['index'],relative_index=k,before=b['state'],after=r['state'],raw=r['raw']))
    extended={}
    for i in range(-100,101):
        r=readrow(mem,base+i*48)
        if r:extended[str(i)]=r
    out.update(first=first,second=second,changes=changes,extended=extended)
    print('Mudancas desde o ultimo relatorio:',changes)
except Exception as e:out['error']=str(e);print(e)
finally:
    if mem:mem.close()
    with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('relatorio.json',json.dumps(out,indent=2))
    print('Envie',p.name)
