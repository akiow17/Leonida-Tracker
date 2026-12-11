"""Comparacao antes/depois da memoria de larp.exe. SOMENTE LEITURA.
1) Enter -> guarda uma copia compactada (em RAM) das paginas gravaveis da faixa.
2) Voce coleta UM item e volta aqui, Enter -> le de novo e lista o que mudou.
Salva Diff_<ts>.json e Diff_<ts>.txt. Argumentos opcionais: inicio fim (hex, GiB*2^30), ex: 0x100000000 0x180000000
"""
import sys, json, struct, time, zlib, threading
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'Interno' / 'Programa'))
sys.path.insert(0, str(HERE))
from auto_gps import WindowsAPI
CH = 1 << 20
LO, HI = 0x100000000, 0x180000000
if len(sys.argv) >= 3: LO, HI = int(sys.argv[1], 0), int(sys.argv[2], 0)
TAG = 0x49121ec5

def find_pid(api):
    pids = api.pids()
    if len(pids) != 1:
        raise SystemExit('Preciso de exatamente um larp.exe aberto (achei %d).' % len(pids))
    return pids[0]

def capture(mem, keep=None):
    out = {}; n = 0; t = time.monotonic()
    for base, size in mem.regions((LO, HI)):
        end = min(base + size, HI); a = max(base, LO)
        while a < end:
            ln = min(CH, end - a)
            raw = mem.read(a, ln)
            if raw is not None:
                out[a] = zlib.compress(raw, 1) if keep is None else raw
                n += ln
            a += ln
        if time.monotonic() - t > 1:
            print(f'   {n/2**20:.0f} MiB lidos...', end='\r', flush=True); t = time.monotonic()
    print(f'   {n/2**20:.0f} MiB lidos.        ')
    return out

def main():
    api = WindowsAPI(); pid = find_pid(api); mem = api.open(pid)
    print(f'Jogo PID {pid:X}. Faixa {LO:#x}-{HI:#x}. Somente leitura.')
    print('ANTES: nao colete nada agora. Lendo...')
    t0 = time.monotonic(); before = capture(mem)
    print(f'   pronto em {time.monotonic()-t0:.0f}s.')
    input('\n>> Agora colete UM item no jogo (sem andar muito) e volte aqui. Quando coletar, aperte Enter... ')
    print('DEPOIS: lendo...')
    t0 = time.monotonic(); after = capture(mem, keep=True)
    print(f'   pronto em {time.monotonic()-t0:.0f}s')
    rows = []; pages = 0
    for a, raw in after.items():
        b0 = before.get(a)
        if b0 is None: continue
        old = zlib.decompress(b0)
        if old == raw[:len(old)] and len(old) == len(raw): continue
        n = min(len(old), len(raw))
        for p in range(0, n, 4096):
            o = old[p:p + 4096]; w = raw[p:p + 4096]
            if o == w: continue
            ch = [i for i in range(0, len(w) - 7, 8) if o[i:i + 8] != w[i:i + 8]]
            if not ch: continue
            pages += 1
            if len(ch) > 6: continue  # pagina "barulhenta": muita coisa mudou
            for i in ch:
                ad = a + p + i
                ov = struct.unpack_from('<Q', o, i)[0]; nv = struct.unpack_from('<Q', w, i)[0]
                lo = max(0, i - 48); hi = min(len(w), i + 80)
                win = w[lo:hi]
                rows.append(dict(address=ad, old=ov, new=nv, old32=ov & 0xffffffff, new32=nv & 0xffffffff,
                                 tag_near=struct.pack('<I', TAG) in w[max(0, i - 128):i + 128],
                                 win_off=ad - (a + p + lo), window=win.hex(), changed_in_page=len(ch)))
    rows.sort(key=lambda r: (not r['tag_near'], r['changed_in_page'], r['address']))
    ts = time.strftime('%Y%m%d_%H%M%S')
    (HERE / f'Diff_{ts}.json').write_text(json.dumps(dict(pid=pid, lo=LO, hi=HI, pages_changed=pages, rows=rows)), encoding='utf-8')
    L = [f'PID {pid:X} faixa {LO:#x}-{HI:#x}: {pages} paginas mudaram, {len(rows)} palavras em paginas quietas (<=6 mudancas).',
         f'Com a marca de flamingo/dobrao (0x49121ec5) por perto: {sum(r["tag_near"] for r in rows)}', '']
    for r in rows[:60]:
        L.append(f'{r["address"]:#x}  {r["old"]:#x} -> {r["new"]:#x}  tag={r["tag_near"]}  pag={r["changed_in_page"]}')
    (HERE / f'Diff_{ts}.txt').write_text('\n'.join(L), encoding='utf-8')
    print('\n'.join(L[:25]))
    print(f'\nSalvei Diff_{ts}.json e .txt na pasta. Pode fechar esta janela.')
    mem.close()

try:
    main()
except SystemExit:
    raise
except Exception:
    import traceback; traceback.print_exc()
input('\nEnter para fechar...')
