"""Snapshot rapido (segundos) dos estados lidos da memoria de larp.exe. Somente leitura.

1) Cartas: usa o proprio leitor do Tracker, mas guarda os campos brutos de cada carta
   (tempo, flag, contador) para ver como uma carta recem-coletada aparece.
2) Registros de flamingos, dobroes e basquete-80 validos no processo atual (enderecos do
   ultimo Diagnostico_3_tabelas_*.zip): compara estado agora x baseline.
Cada execucao salva Snapshot_estados_*.json e compara com o snapshot anterior.
"""
import sys, json, struct, time, threading, zipfile, collections, glob, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROG = HERE.parent / 'Interno' / 'Programa'
sys.path.insert(0, str(PROG))
GROUPS = ('cocaine-flamingos', 'doubloons', 'basketball')


def load_baseline(pid):
    paths = sorted(glob.glob(str(HERE / 'baseline_pid*.json')))
    if paths:
        r = json.load(open(paths[-1], encoding='utf-8'))
        if r.get('pid') != pid:
            return None, f'baseline e do PID {r.get("pid")}, o jogo atual e {pid}: sem enderecos validos'
        return dict(rows={x['address']: x for x in r['rows']}, source=r.get('source', Path(paths[-1]).name)), None
    zips = sorted(glob.glob(str(HERE / 'Diagnostico_3_tabelas_*.zip')))
    if not zips:
        return None, 'nem baseline_pid*.json nem Diagnostico_3_tabelas_*.zip na pasta'
    z = zipfile.ZipFile(zips[-1])
    r = json.loads(z.read('relatorio.json'))
    if r.get('pid') != pid:
        return None, f'o relatorio e do PID {r.get("pid")}, o jogo atual e {pid}: sem baseline de enderecos'
    rows = {}
    for x in r['records']:
        if x['stride'] == 80 and x['group'] in GROUPS:
            raw = bytes.fromhex(x['raw'])
            rows[x['address']] = dict(group=x['group'], id=x['id'], metadata=x['metadata'],
                                      aux=struct.unpack_from('<I', raw, 8)[0], state=struct.unpack_from('<I', raw, 36)[0])
    return dict(rows=rows, source=Path(zips[-1]).name), None


def cached_layout(mem, LC):
    path = HERE / f'cache_cartas_pid{mem.pid}.json'
    try:
        d = json.load(open(path, encoding='utf-8'))
        rows = {int(k, 16): tuple(v) for k, v in d['rows'].items()}
        layout = LC.Layout(rows)
        layout.read(mem)  # revalida ID de metadados e estrutura
        return layout, 'cache'
    except Exception:
        return None, None


def save_layout(mem, layout):
    path = HERE / f'cache_cartas_pid{mem.pid}.json'
    path.write_text(json.dumps(dict(rows={f'{k:08x}': list(v) for k, v in layout.rows.items()})), encoding='utf-8')


def read_cards(mem, LC):
    t0 = time.monotonic()
    layout, how = cached_layout(mem, LC)
    if layout is None:
        layout = LC.seed(mem)
        how = 'semente'
        if layout is None:
            print('  procurando a tabela de cartas (so na primeira vez neste jogo)...', flush=True)
            layout = LC.Layout(LC.discover(mem, threading.Event(), lambda m: print('   ', m, f'({time.monotonic()-t0:.0f}s)', flush=True)))
            how = 'busca'
        save_layout(mem, layout)
    print(f'  cartas localizadas por {how} em {time.monotonic()-t0:.1f}s', flush=True)
    out = {}
    for k, (a, p, v, mv) in layout.rows.items():
        raw = mem.read(a, 48)
        if raw is None:
            continue
        u, t, f, c = struct.unpack_from('<4Q', raw, 16)
        out[f'{k:08x}'] = dict(address=a, unknown=u, t=t, f=f, c=c, cls=LC.classify(t, f, c))
    return out


def read_r80(mem, base):
    out = {}
    for a, b in base['rows'].items():
        raw = mem.read(a, 80)
        meta = mem.read(b['metadata'], 16)
        if raw is None or meta is None:
            out[f'{a:x}'] = dict(group=b['group'], id=b['id'], valid=False)
            continue
        mv, k = struct.unpack('<2Q', meta)
        p = struct.unpack_from('<Q', raw, 48)[0]
        ok = f'{k:08x}' == b['id'] and p == b['metadata']
        out[f'{a:x}'] = dict(group=b['group'], id=b['id'], valid=ok, aux=struct.unpack_from('<I', raw, 8)[0],
                             state=struct.unpack_from('<I', raw, 36)[0], raw=raw.hex())
    return out


def position(mem):
    try:
        from auto_gps import locate, candidate
        hits, count, scope = locate(mem, threading.Event(), lambda *a: None)
        if hits and len(hits) == 1:
            return candidate(mem, hits[0])
    except Exception as e:
        return dict(error=repr(e))
    return None


def describe(c):
    return f"tempo={'sim' if c['t'] else 'nao'} flag={c['f'] & 255} contador={c['c']} -> {c['cls']}"


def main(api=None):
    from auto_gps import WindowsAPI
    import live_cards as LC
    api = api or WindowsAPI()
    pids = api.pids()
    if len(pids) != 1:
        raise RuntimeError('Deixe exatamente um larp.exe aberto.')
    mem = api.open(pids[0])
    snap = dict(time=time.strftime('%Y-%m-%d %H:%M:%S'), pid=mem.pid)
    T = time.monotonic()
    try:
        print('1/3 posicao (GPS)...', flush=True)
        snap['position'] = position(mem)
        print(f'  posicao: {snap["position"]} ({time.monotonic()-T:.1f}s)', flush=True)
        print('2/3 cartas...', flush=True)
        snap['cards'] = read_cards(mem, LC)
        print('3/3 flamingos, dobroes e basquete-80...', flush=True)
        base, why = load_baseline(mem.pid)
        snap['baseline'] = None if base is None else base['source']
        if base is None:
            print('Sem baseline de flamingos/dobroes/basquete:', why)
            snap['r80'] = {}
        else:
            snap['r80'] = read_r80(mem, base)
    finally:
        mem.close()
    cards = snap['cards']
    print(f'\nTempo total da leitura: {time.monotonic()-T:.1f}s')
    print('\n== CARTAS ==', len(cards), 'registros')
    pat = collections.Counter((c['t'] > 0, c['f'] & 255, c['c'], c['cls']) for c in cards.values())
    for (t, f, cnt, cls), n in pat.most_common():
        print(f'  {n:4d} cartas | tempo={"sim" if t else "nao"} flag={f} contador={cnt} -> classificada como {cls}')
    odd = [(k, c) for k, c in cards.items() if c['cls'] is None]
    print('  cartas em estado desconhecido (nao escondidas):', len(odd))
    for k, c in odd[:12]:
        print('   ', k, describe(c), 'bruto desconhecido=', hex(c['unknown']))
    prev = sorted(glob.glob(str(HERE / 'Snapshot_estados_*.json')))
    if prev:
        old = json.load(open(prev[-1], encoding='utf-8'))
        print('\n== MUDANCAS desde', Path(prev[-1]).name, '==')
        n = 0
        for k, c in cards.items():
            o = old.get('cards', {}).get(k)
            if o and (o['t'], o['f'], o['c']) != (c['t'], c['f'], c['c']):
                n += 1
                print('  carta', k, '| antes:', describe(o), '| agora:', describe(c))
        for a, r in snap['r80'].items():
            o = old.get('r80', {}).get(a)
            if o and r.get('valid') and o.get('valid') and (o['aux'], o['state']) != (r['aux'], r['state']):
                n += 1
                print('  ', r['group'], r['id'], f"{o['aux']}/{o['state']} -> {r['aux']}/{r['state']}")
        print('  total:', n)
    if base is not None:
        print('\n== FLAMINGOS / DOBROES / BASQUETE-80 x baseline do diagnostico ==')
        n = 0
        for a, r in snap['r80'].items():
            b = base['rows'][int(a, 16)]
            if not r.get('valid'):
                print('  registro nao valido mais:', r['group'], r['id'])
            elif (b['aux'], b['state']) != (r['aux'], r['state']):
                n += 1
                print('  MUDOU:', r['group'], r['id'], f"{b['aux']}/{b['state']} -> {r['aux']}/{r['state']}")
        print('  total que mudou:', n)
    path = HERE / ('Snapshot_estados_' + time.strftime('%Y%m%d_%H%M%S') + '.json')
    path.write_text(json.dumps(snap, indent=1), encoding='utf-8')
    print('\nSalvo:', path.name, '- envie este arquivo se eu pedir.')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('Erro:', e)
        traceback.print_exc()
