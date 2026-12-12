"""Tecla de coleta (padrao F3). So observa o teclado (GetAsyncKeyState); nao bloqueia a tecla no jogo.
Ao apertar: guarda a posicao do GPS naquele instante e emite um bipe. O mapa marca o
colecionavel aberto no mapa (ou o mais proximo). A tecla pode ser trocada em Dados/config.json: {"tecla": "F8"}."""
import json, threading, time, collections
from app_paths import USER_DATA

KEYS = {f'F{n}': 0x6F + n for n in range(1, 13)}


def key_name():
    try:
        k = json.loads((USER_DATA / 'config.json').read_text(encoding='utf-8')).get('tecla', 'F3')
    except (OSError, ValueError, AttributeError):
        k = 'F3'
    k = str(k).upper()
    return k if k in KEYS else 'F3'


class Hotkey:
    def __init__(self, gps):
        self.gps = gps; self.key = key_name(); self.events = collections.deque(maxlen=30)
        self.seq = int(time.time() * 1000); self.lock = threading.Lock(); self.stop = threading.Event()
        self.nova = threading.Condition(self.lock)  # acorda quem espera em esperar()
        self.error = None
        self.thread = threading.Thread(target=self.run, daemon=True); self.thread.start()

    def poll(self):
        with self.lock:
            return {'key': self.key, 'events': list(self.events), 'error': self.error}

    def esperar(self, depois, timeout=20):
        # Espera ate surgir um aperto com id maior que 'depois' (ou o tempo acabar) e devolve o mesmo que poll().
        # O mapa usa isto para receber o F3 na hora, em vez de perguntar de tempos em tempos.
        with self.nova:
            self.nova.wait_for(lambda: self.stop.is_set() or (self.events and self.events[-1]['id'] > depois), timeout)
            return {'key': self.key, 'events': list(self.events), 'error': self.error, 'seq': self.seq}

    def close(self):
        self.stop.set()
        with self.nova:
            self.nova.notify_all()
        self.thread.join(2)

    def run(self):
        try:
            import ctypes
            user32 = ctypes.WinDLL('user32')
            try:
                import winsound
            except ImportError:
                winsound = None
        except (OSError, AttributeError) as e:
            with self.lock:
                self.error = 'Tecla de coleta indisponível neste sistema.'
            return
        vk = KEYS[self.key]; down = False
        print(f'[tecla] Aperte {self.key} no jogo para marcar como concluído o colecionável aberto no mapa.', flush=True)
        while not self.stop.is_set():
            pressed = bool(user32.GetAsyncKeyState(vk) & 0x8000)
            if pressed and not down:
                g = self.gps.poll(); pos = g.get('position') if g.get('ok') else None
                with self.lock:
                    self.seq += 1
                    self.events.append({'id': self.seq, 'time': time.time(), 'pos': pos})
                    self.nova.notify_all()
                if winsound:
                    try:
                        winsound.Beep(1200 if pos else 400, 120)
                    except RuntimeError:
                        pass
                print(f'[tecla] {self.key}: ' + (f'posição X {pos["x"]:.0f} Y {pos["y"]:.0f}' if pos else 'GPS indisponível'), flush=True)
            down = pressed
            self.stop.wait(.03)
