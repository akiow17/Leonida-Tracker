"""Monitor ao vivo de enderecos candidatos. SOMENTE LEITURA, atualiza a cada 0,4 s.
Mostra na hora qual valor muda quando voce coleta algo. Enter/Ctrl+C para sair."""
import sys, json, struct, time, glob
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'Interno' / 'Programa'))
from auto_gps import WindowsAPI
NAMES = {}
def main():
    api = WindowsAPI(); pids = api.pids()
    if len(pids) != 1: raise SystemExit('Preciso de exatamente um larp.exe aberto.')
    mem = api.open(pids[0])
    fs = sorted(glob.glob(str(HERE / 'monitor_alvos_pid*.json')))
    d = json.load(open(fs[-1]))
    if d['pid'] != mem.pid:
        raise SystemExit(f'Estes enderecos sao do PID {d["pid"]:X}; o jogo atual e {mem.pid:X}. Rode o Comparar antes e depois de novo.')
    last = {}
    def rd(a):
        r = mem.read(a, 8)
        return struct.unpack('<Q', r)[0] if r else None
    for a in d['addrs']: last[a] = rd(a)
    print(f'Monitorando {len(last)} enderecos no PID {mem.pid:X}. Coleta algo no jogo e olhe aqui.')
    print('Valores que sobem sozinhos de 131 em 131 sao relogios; ignore.\n', flush=True)
    log = open(HERE / f'Monitor_{time.strftime("%Y%m%d_%H%M%S")}.txt', 'w', encoding='utf-8')
    t0 = time.time()
    try:
        while mem.alive():
            for a in list(last):
                v = rd(a)
                if v is not None and v != last[a]:
                    line = f'{time.strftime("%H:%M:%S")}  {a:#x}  {last[a]:#x} -> {v:#x}  (low32 {last[a]&0xffffffff} -> {v&0xffffffff})'
                    print(line, flush=True); log.write(line + '\n'); log.flush(); last[a] = v
            time.sleep(.4)
    except KeyboardInterrupt:
        pass
try: main()
except SystemExit: raise
except Exception:
    import traceback; traceback.print_exc()
input('\nEnter para fechar...')
