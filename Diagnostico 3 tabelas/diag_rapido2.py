"""Diagnostico rapido (1-2 min), SOMENTE LEITURA: por que cestas e contadores nao foram achados."""
import sys, json, struct, time, threading, collections, traceback
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'Interno' / 'Programa'))
from auto_gps import WindowsAPI
import live_basketball as B
import live_cards as LC
import live_counters as CT
from tag_search import hits_in_scope, SCOPES, RECOVERY_SCOPES
EXTRA = ((0x10000000, 0x100000000), (0x180000000, 0x200000000), (0x200000000, 0x280000000), (0x280000000, 0x800000000))
R = {}
def log(*a):
    print(*a, flush=True); R.setdefault('log', []).append(' '.join(str(x) for x in a))
def main():
    api = WindowsAPI(); pids = api.pids()
    if len(pids) != 1: raise SystemExit('Preciso de exatamente um larp.exe aberto.')
    mem = api.open(pids[0]); stop = threading.Event(); R['pid'] = mem.pid; t0 = time.monotonic()
    log(f'PID {mem.pid:X}')
    # regioes gravaveis por 256 MiB
    hist = collections.Counter()
    for base, size in mem.regions((0x10000000, 0x800000000)):
        hist[base >> 28] += size
    R['regions_256MiB'] = {hex(k << 28): v >> 20 for k, v in sorted(hist.items())}
    log('Memoria gravavel (MiB por faixa de 256 MiB):', R['regions_256MiB'])
    # cartas
    try:
        lay = LC.Layout(LC.discover(mem, stop, lambda m: None)); a = sorted(v[0] for v in lay.rows.values())
        R['cards'] = [hex(a[0]), hex(a[-1])]; log('Cartas em', R['cards'], f'({time.monotonic()-t0:.0f}s)')
    except Exception as e:
        log('Cartas: falhou', e)
    # basquete
    bounds = SCOPES + RECOVERY_SCOPES + EXTRA
    anchors = B.IDS[:3]
    hits = LC.scan(mem, [LC.q(k) for k in anchors], stop, bounds)
    metas = {}
    for i, k in enumerate(anchors):
        for h in hits[LC.q(k)]:
            m = mem.read(h - 8, 16)
            if m:
                mv, mid = struct.unpack('<2Q', m)
                metas[h - 8] = (i, hex(mv), mid == k)
    R['bask_metas'] = {hex(p): v for p, v in metas.items()}
    log('Basquete: metadados dos 3 primeiros IDs:', len(metas), f'({time.monotonic()-t0:.0f}s)')
    good = {p: v[0] for p, v in metas.items() if v[2] and int(v[1], 16) >= 0x700000000000}
    refs = LC.scan(mem, [LC.q(p) for p in good], stop, bounds) if good else {}
    rows = []
    for p, i in good.items():
        for h in refs.get(LC.q(p), ()):
            base = h - 8 - i * B.STRIDE
            try:
                B.HoopsLayout(mem, base); why = 'OK'
            except Exception as e:
                why = str(e)
            raw = mem.read(h - 8, 48)
            rows.append(dict(id_index=i, ref=hex(h), base=hex(base), result=why, raw=raw.hex() if raw else None))
    R['bask_refs'] = rows
    log('Basquete: referencias aos metadados:', len(rows))
    for r in rows[:20]:
        log('  ', r['id_index'], r['ref'], '->', r['result'])
    # vizinhanca da primeira referencia valida: ordem dos IDs
    if rows:
        h = int(rows[0]['ref'], 16) - 8
        seq = []
        for j in range(-4, 110):
            raw = mem.read(h + j * B.STRIDE, 16)
            if not raw: seq.append(None); continue
            v, p = struct.unpack('<2Q', raw); m = mem.read(p, 16) if LC.ptr(p) else None
            mid = struct.unpack('<2Q', m)[1] if m else None
            seq.append(B.IDS.index(mid) if mid in B.IDS else (None if mid is None else -1))
        R['bask_seq_from_first_ref'] = seq
        log('  ordem dos IDs a partir da 1a referencia (stride 48):', seq[:40], '...')
    # contadores
    recs = []; fams = collections.Counter(); tot = collections.defaultdict(list)
    for scope in SCOPES + RECOVERY_SCOPES + EXTRA:
        try: hs = hits_in_scope(mem, stop, scope)
        except ValueError as e: log('  escopo', hex(scope[0]), e); continue
        for h in hs:
            raw = mem.read(h - 24, 80)
            if not raw or len(raw) != 80: continue
            vt, val, one, vt2, tag, zero, p32, a, b = struct.unpack_from(CT.LAYOUT, raw)
            if a == b and 0 < a <= 5000:
                fams[(hex(vt), hex(vt2), one)] += 1
                if a in (125, 100, 108, 99, 34):
                    tot[a].append(dict(scope=hex(scope[0]), addr=hex(h - 24), vt=hex(vt), vt2=hex(vt2), one=one, value=val, parse=bool(CT.parse(raw))))
    R['counter_families'] = {str(k): v for k, v in fams.most_common(15)}
    R['counter_totals'] = tot
    log('Contadores: familias com total valido:', R['counter_families'])
    for a, l in tot.items():
        log('  total', a, ':', l[:4])
    log(f'Tempo total {time.monotonic()-t0:.0f}s')
try:
    main()
except SystemExit as e:
    print(e)
except Exception:
    R['error'] = traceback.format_exc(); traceback.print_exc()
out = HERE / f'Diag_rapido2_{time.strftime("%Y%m%d_%H%M%S")}.json'
out.write_text(json.dumps(R, indent=1, default=str), encoding='utf-8')
print('\nSalvei', out.name, '- pode fechar.')
input('Enter para fechar...')
