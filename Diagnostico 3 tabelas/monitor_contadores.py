"""Monitor ao vivo dos 85 contadores de progresso + posicao GPS. SOMENTE LEITURA.
Cada vez que um contador muda, anota: hora, contador (total), valor antigo -> novo e sua posicao.
Deixe aberto enquanto joga. Ctrl+C ou feche a janela para parar (o log ja fica salvo)."""
import sys, json, struct, time, glob, threading
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'Interno' / 'Programa'))
from auto_gps import WindowsAPI, locate, candidate
def main():
    api = WindowsAPI(); pids = api.pids()
    if len(pids) != 1: raise SystemExit('Preciso de exatamente um larp.exe aberto.')
    mem = api.open(pids[0])
    d = json.load(open(sorted(glob.glob(str(HERE / 'Contadores_*.json')))[-1]))
    if d['pid'] != mem.pid: raise SystemExit(f'Contadores sao do PID {d["pid"]:X}; jogo atual {mem.pid:X}. Rode Procurar contadores.bat antes.')
    cnt = {}
    for r in d['records']:
        raw = bytes.fromhex(r['raw']); cnt[r['address']] = dict(total=struct.unpack_from('<H', raw, 40)[0], vt=raw[:8], tag=raw[24:28])
    print('Localizando GPS...', flush=True)
    hits, _, _ = locate(mem, threading.Event(), lambda *a: None)
    gps = hits[0] if hits and len(hits) == 1 else None
    print('GPS ok.' if gps else 'GPS nao localizado: vou anotar sem posicao.', flush=True)
    def val(a):
        r = mem.read(a, 28)
        if r is None or r[:8] != cnt[a]['vt'] or r[24:28] != cnt[a]['tag']: return None
        return struct.unpack_from('<I', r, 8)[0]
    last = {a: val(a) for a in cnt}
    print(f'Monitorando {sum(v is not None for v in last.values())} contadores. Pode jogar.\n', flush=True)
    logp = HERE / f'Coletas_{time.strftime("%Y%m%d_%H%M%S")}.jsonl'
    with open(logp, 'a', encoding='utf-8') as log:
        while mem.alive():
            for a in cnt:
                v = val(a)
                if v is None or last[a] is None or v == last[a]:
                    if v is not None: last[a] = v
                    continue
                pos = candidate(mem, gps) if gps else None
                e = dict(time=time.strftime('%H:%M:%S'), address=a, total=cnt[a]['total'], old=last[a], new=v, pos=pos)
                print(f'{e["time"]}  contador total {e["total"]}: {last[a]} -> {v}   posicao {pos}', flush=True)
                log.write(json.dumps(e) + '\n'); log.flush(); last[a] = v
            time.sleep(.5)
try: main()
except KeyboardInterrupt: pass
except SystemExit as e: print(e)
except Exception:
    import traceback; traceback.print_exc()
input('\nEnter para fechar...')
