"""Procura registros de CONTADOR (mesmo tipo do contador de flamingos). SOMENTE LEITURA, rapido.
Ponto de partida: o contador de flamingos em 0x1160557f8 (valor = flamingos mortos)."""
import sys, json, struct, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'Interno' / 'Programa'))
from auto_gps import WindowsAPI
SEED = 0x1160557f8 - 8
TAG = struct.pack('<I', 0x49121ec5)
LO, HI = 0x100000000, 0x180000000
if len(sys.argv) >= 3: LO, HI = int(sys.argv[1], 0), int(sys.argv[2], 0)
def isptr(x): return 0x10000 <= x < 0x800000000000 and x % 8 == 0
def deref(mem, p):
    r = mem.read(p, 32)
    return r.hex() if r else None
def main():
    api = WindowsAPI(); pids = api.pids()
    if len(pids) != 1: raise SystemExit('Preciso de exatamente um larp.exe aberto.')
    mem = api.open(pids[0])
    raw = mem.read(SEED, 80)
    if raw is None: raise SystemExit('Nao consegui ler o registro de flamingos.')
    vt0, aux0, vt2, tag, _ = struct.unpack_from('<QQQQQ', raw, 0)[0], struct.unpack_from('<I', raw, 8)[0], struct.unpack_from('<Q', raw, 16)[0], struct.unpack_from('<I', raw, 24)[0], 0
    print(f'Registro semente: vtable={vt0:#x} aux(contador)={aux0} vtable2={vt2:#x} tag={tag:#x}')
    if tag != 0x49121ec5 or aux0 > 100000: raise SystemExit('Esse nao e mais o registro certo (jogo reiniciado?). Rode o Comparar antes e depois.')
    print('Bytes do registro:'); print(' ', raw.hex())
    for off in (32, 48, 64):
        p = struct.unpack_from('<Q', raw, off)[0]
        if isptr(p): print(f'  ponteiro em +{off}: {p:#x} -> {deref(mem, p)}')
    print('\nProcurando registros do mesmo tipo...', flush=True)
    recs = {}; t = time.monotonic(); n = 0
    for base, size in mem.regions((LO, HI)):
        end = min(base + size, HI); a = max(base, LO)
        while a < end:
            ln = min(1 << 20, end - a); blk = mem.read(a, ln); a0 = a; a += ln
            if blk is None: continue
            n += ln; i = blk.find(TAG)
            while i >= 0:
                rb = a0 + i - 24
                if i >= 24 and (a0 + i) % 4 == 0 and struct.unpack_from('<Q', blk, i - 24)[0] == vt0 and struct.unpack_from('<Q', blk, i - 8)[0] == vt2 and i - 24 + 80 <= len(blk):
                    r = blk[i - 24:i + 56]; recs[rb] = r
                i = blk.find(TAG, i + 1)
        if time.monotonic() - t > 1: print(f'  {n/2**20:.0f} MiB...', end='\r', flush=True); t = time.monotonic()
    print(f'\n{len(recs)} registros do mesmo tipo.')
    out = []
    for a, r in sorted(recs.items()):
        aux = struct.unpack_from('<I', r, 8)[0]; st = struct.unpack_from('<I', r, 36)[0]
        p32 = struct.unpack_from('<Q', r, 32)[0]; p48 = struct.unpack_from('<Q', r, 48)[0]
        d32 = deref(mem, p32) if isptr(p32) else None; d48 = deref(mem, p48) if isptr(p48) else None
        out.append(dict(address=a, aux=aux, state=st, raw=r.hex(), p32=p32, d32=d32, p48=p48, d48=d48))
    ts = time.strftime('%Y%m%d_%H%M%S')
    (HERE / f'Contadores_{ts}.json').write_text(json.dumps(dict(pid=mem.pid, seed=SEED, records=out)), encoding='utf-8')
    for o in out[:40]: print(f'{o["address"]:#x} aux={o["aux"]} estado={o["state"]} d32={o["d32"]}')
    print(f'\nSalvei Contadores_{ts}.json na pasta.')
try: main()
except SystemExit as e: print(e)
except Exception:
    import traceback; traceback.print_exc()
input('\nEnter para fechar...')
