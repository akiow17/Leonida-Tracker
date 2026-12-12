"""Minimapa flutuante (overlay): uma janela quadrada, sempre por cima, que mostra sua posição e os
colecionáveis próximos enquanto você joga em modo janela sem borda. Não lê nem escreve nada no jogo:
só consulta o Tracker (que já precisa estar aberto) pela rede local, do mesmo jeito que o mapa no
navegador. Por padrão a janela deixa os cliques do mouse passarem direto para o jogo (clique-através),
então ela nunca atrapalha a mira nem os cliques — só aparece.

Posição, tamanho e o resto são ajustáveis em Dados/config.json:
  {"overlay_x": 1500, "overlay_y": 400, "overlay_tam": 300, "overlay_zoom": 0.16,
   "overlay_clique_atravessa": true, "overlay_porta": 8765,
   "overlay_mapa": "night", "overlay_transparencia": 30}
"overlay_mapa" escolhe o fundo: "night" (noturno, padrão), "day" (diurno) ou "nenhum" (só os pontos).
O fundo vem das imagens em Dados/tiles (as mesmas do mapa no navegador).
"overlay_transparencia" (0 a 80, em %) deixa a janela inteira mais transparente; dá para mudar com
o controle "Transp." ao lado do botão do minimapa no mapa do navegador, sem reabrir o minimapa.
O zoom ("overlay_zoom", 0.05 a 0.6) também muda na hora pelo controle "Zoom" do mapa no navegador.
Os colecionáveis aparecem com os mesmos ícones do mapa (Mapa/icones_minimapa.png).
"overlay_coletados": "verde" (coletados apagados com selo verde, padrão) ou "sumir" (escondidos).
"overlay_so_no_jogo": true (padrão) só mostra o minimapa com o jogo ("processo") na frente; alt+tab esconde.
"overlay_esconder_cenas": true (padrão) esconde o minimapa nas cenas de cinema (faixas pretas em cima e embaixo).
"overlay_seguir_hud": true (padrão) também esconde quando o radar do jogo some da tela (cenas sem faixas, menus);
só passa a valer depois de ver o radar do jogo uma vez, então quem joga sem o radar não é afetado.
Todas as chaves são opcionais. Sem "overlay_x"/"overlay_y" a janela nasce à direita da tela principal, um pouco
abaixo do meio. Para mudar o lugar, use o botão "Mover minimapa" no mapa: a janela passa a aceitar o mouse,
você arrasta, e a posição é salva em "overlay_x"/"overlay_y". Com "overlay_clique_atravessa": false a janela
aceita o mouse sempre e pode ser arrastada a qualquer momento.

Feche esta janela de console (ou Ctrl+C) para encerrar o minimapa."""
import ctypes, json, math, threading, time, urllib.request, urllib.error
from pathlib import Path
from app_paths import BASE, USER_DATA, WEB

PANEL = '#151c29'
LINE = '#38465c'
OK = '#40d6a2'
PENDENTE = '#9faec2'
PLAYER = '#2563eb'
MUTED = '#9fb0c6'
GRUPOS_MOSTRADOS = {'Collectibles', 'Collectible cards'}
TILES = USER_DATA / 'tiles'
ATLAS = WEB / 'icones_minimapa.png'
ATLAS_INDICE = WEB / 'icones_minimapa.json'
ICONE = 18  # tamanho dos icones no minimapa, em pixels
TAM_PADRAO = 300  # lado do minimapa, em pixels (overlay_tam muda)
RAIO = 16  # cantos arredondados da janela, em pixels
MUNDO = 16384  # o mapa vai de -16384 a 16384 nos dois eixos (igual ao mapa no navegador)


def config():
    try:
        return json.loads((USER_DATA / 'config.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def carregar_pontos():
    try:
        dados = json.loads((BASE / 'data.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    pontos = [p for p in dados.get('points', []) if p.get('mapGroup') in GRUPOS_MOSTRADOS or p.get('group') == 'basketball']
    return pontos


def pedir_json(url, timeout=2.5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read())
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


class Fonte:
    """Consulta o Tracker local em segundo plano; a janela só lê o resultado mais recente."""

    def __init__(self, porta):
        self.base = f'http://127.0.0.1:{porta}'
        self.lock = threading.Lock()
        self.gps = None
        self.manual = {}
        self.alvo = None  # item que o F3 marcaria agora (o mapa informa): {'key','nome','categoria'}
        self.conectado = False
        self.parar = threading.Event()
        threading.Thread(target=self._gps_loop, daemon=True).start()
        threading.Thread(target=self._marcacoes_loop, daemon=True).start()

    def _gps_loop(self):
        while not self.parar.is_set():
            g = pedir_json(self.base + '/api/gps')
            with self.lock:
                self.conectado = g is not None
                self.gps = g
            self.parar.wait(1 / 30)  # posição e direção da câmera ~30x por segundo

    def _marcacoes_loop(self):
        while not self.parar.is_set():
            v = pedir_json(self.base + '/api/marcacoes')
            if isinstance(v, dict) and isinstance(v.get('manual'), dict):
                with self.lock:
                    self.manual = v['manual']
            a = pedir_json(self.base + '/api/alvo')
            if isinstance(a, dict):
                with self.lock:
                    self.alvo = a.get('alvo') if isinstance(a.get('alvo'), dict) else None
            self.parar.wait(.3)  # rapido: o F3 deve sumir com o item do minimapa quase na hora

    def estado(self):
        with self.lock:
            return self.conectado, self.gps, dict(self.manual)

    def alvo_f3(self):
        with self.lock:
            return dict(self.alvo) if self.alvo else None

    def close(self):
        self.parar.set()


class FundoMapa:
    """Monta a imagem de fundo do minimapa com as imagens do mapa em Dados/tiles (formato
    tiles/<estilo>/<z>/<z>,<y>,<x>.webp, o mesmo do mapa no navegador). Precisa do Pillow."""

    def __init__(self, tam, zoom, estilo, pasta=None):
        self.tam, self.zoom, self.estilo = tam, zoom, estilo
        self.pasta = pasta or TILES
        self.ok = False
        self.foto = None
        self.chave = None
        if estilo not in ('night', 'day'):
            return
        try:
            from PIL import Image
        except ImportError:
            print('[minimapa] Pillow não instalado: o minimapa fica sem o mapa de fundo. Rode o Iniciar.bat de novo para instalar.', flush=True)
            return
        self.Image = Image
        # Mesmo nível de zoom que o mapa do navegador usaria nessa escala.
        self.z = max(0, min(5, math.ceil(math.log2(max(zoom * 32, 1e-9)))))
        self.size = 8192 / 2 ** self.z
        self.n = 4 * 2 ** self.z
        self.px = math.ceil(self.size * zoom) + 1
        self.cache = {}
        self.ok = (self.pasta / estilo / str(self.z)).is_dir()
        if not self.ok:
            print(f'[minimapa] Sem imagens do mapa em {self.pasta / estilo / str(self.z)}: o minimapa fica só com os pontos.', flush=True)

    def _tile(self, y, x):
        k = (y, x)
        if k not in self.cache:
            f = self.pasta / self.estilo / str(self.z) / f'{self.z},{y},{x}.webp'
            try:
                with self.Image.open(f) as im:
                    self.cache[k] = im.convert('RGB').resize((self.px, self.px), self.Image.LANCZOS)
            except (OSError, ValueError):
                self.cache[k] = None
            if len(self.cache) > 300:
                self.cache = {k: self.cache[k]}
        return self.cache[k]

    def compor(self, cx, cy):
        """Imagem tam x tam centrada na posição de mundo (cx, cy)."""
        tam, zoom, size = self.tam, self.zoom, self.size
        esquerda = cx - tam / 2 / zoom
        topo = cy + tam / 2 / zoom
        img = self.Image.new('RGB', (tam, tam), PANEL)
        x0 = math.floor((esquerda + MUNDO) / size)
        x1 = math.floor((esquerda + tam / zoom + MUNDO) / size)
        y0 = math.floor((MUNDO - topo) / size)
        y1 = math.floor((MUNDO - topo + tam / zoom) / size)
        for y in range(max(0, y0), min(self.n - 1, y1) + 1):
            for x in range(max(0, x0), min(self.n - 1, x1) + 1):
                t = self._tile(y, x)
                if t is None:
                    continue
                sx = math.floor((x * size - MUNDO - esquerda) * zoom)
                sy = math.floor((topo - (MUNDO - y * size)) * zoom)
                img.paste(t, (sx, sy))
        return img

    def foto_com_icones(self, cx, cy, visiveis, icones):
        """Fundo + icones numa imagem so (pendentes por cima dos ja coletados)."""
        from PIL import ImageTk, ImageDraw
        chave = (round(cx * self.zoom), round(cy * self.zoom))
        if chave != self.chave or getattr(self, 'base', None) is None:
            self.base = self.compor(cx, cy).convert('RGBA')
            self.chave = chave
        img = self.base.copy()
        d = ImageDraw.Draw(img)
        meio = icones.tamanho // 2
        for x, y, p, achado in sorted(visiveis, key=lambda v: not v[3]):
            ic = icones.get(p.get('category'), achado)
            xi, yi = round(x), round(y)
            if ic is None:
                d.ellipse((xi - 4, yi - 4, xi + 4, yi + 4), fill=OK if achado else PENDENTE, outline='#132030')
                continue
            img.alpha_composite(ic, (xi - meio, yi - meio)) if 0 <= xi - meio and 0 <= yi - meio and xi + meio <= img.width and yi + meio <= img.height else img.paste(ic, (xi - meio, yi - meio), ic)
            if achado:
                d.ellipse((xi + meio - 6, yi + meio - 6, xi + meio, yi + meio), fill=OK, outline='#132030')
        self.foto = ImageTk.PhotoImage(img)
        return self.foto

    def foto_tk(self, cx, cy):
        if not self.ok:
            return None
        chave = (round(cx * self.zoom), round(cy * self.zoom))
        if chave != self.chave:
            from PIL import ImageTk
            self.foto = ImageTk.PhotoImage(self.compor(cx, cy))
            self.chave = chave
        return self.foto


class Icones:
    """Ícones das categorias, recortados de Mapa/icones_minimapa.png (gerado a partir dos SVGs do mapa)."""

    def __init__(self, tamanho=ICONE):
        self.ok = False
        self.cache = {}
        try:
            from PIL import Image
            indice = json.loads(ATLAS_INDICE.read_text(encoding='utf-8'))
            self.atlas = Image.open(ATLAS).convert('RGBA')
        except (ImportError, OSError, ValueError):
            return
        self.Image = Image
        self.lado = int(indice.get('tamanho', 40))
        self.pos = indice.get('icones', {})
        self.tamanho = tamanho
        self.ok = True

    def get(self, categoria, achado):
        k = (categoria, achado)
        if k not in self.cache:
            xy = self.pos.get(categoria)
            if xy is None:
                self.cache[k] = None
            else:
                x, y = xy
                im = self.atlas.crop((x, y, x + self.lado, y + self.lado)).resize((self.tamanho, self.tamanho), self.Image.LANCZOS)
                if achado:
                    # Ja coletado: mais apagado, para os pendentes chamarem mais atencao.
                    a = im.getchannel('A').point(lambda v: v * 45 // 100)
                    im.putalpha(a)
                self.cache[k] = im
        return self.cache[k]


ZOOM_MIN, ZOOM_MAX = 0.05, 0.6


def ler_zoom(cfg):
    try:
        z = float(cfg.get('overlay_zoom', 0.16))
    except (TypeError, ValueError):
        z = 0.16
    return max(ZOOM_MIN, min(ZOOM_MAX, z))


def opacidade(cfg):
    try:
        t = float(cfg.get('overlay_transparencia', 0))
    except (TypeError, ValueError):
        t = 0
    return 1 - max(0, min(80, t)) / 100


def tem_faixas_de_cena(img, ja_em_cena=False):
    """Cenas de cinema do jogo têm faixas de preto puro em cima e embaixo (cerca de 5% da altura cada).
    Recebe a faixa do meio da tela (longe de contadores de FPS nos cantos) e olha duas linhas dentro de cada faixa.
    Para entrar em cena exige também imagem visível no meio, para uma tela toda escura não esconder
    o minimapa; para sair basta as faixas sumirem."""
    w, h = img.size
    px = img.load()
    xs = range(0, w, max(1, w // 160))
    def preta(y):
        escuros = sum(1 for x in xs if max(px[x, y]) <= 6)
        return escuros >= len(xs) * 0.97
    faixas = all(preta(int(h * f)) for f in (0.012, 0.03, 0.97, 0.988))
    if not faixas or ja_em_cena:
        return faixas
    return any(max(px[x, int(h * f)]) > 24 for f in (0.3, 0.5, 0.7) for x in xs)


# Marcador do jogador no radar do jogo (canto inferior esquerdo): um anel branco no centro do radar.
# Posição e raio em fração da tela (medidos em 2560x1440); o HUD do jogo escala com a altura.
RADAR_X, RADAR_Y, RADAR_R = 243.6 / 2560, 1353.0 / 1440, 9.0 / 1440


def tem_radar(img, W, H):
    """img: recorte da tela centrado onde fica o marcador do jogador no radar do jogo (pixels reais).
    O marcador é um disco liso (branco a pé, cinza-escuro em veículo) com contorno escuro em volta;
    procura esse padrão numa folga de alguns pixels em volta do centro."""
    import math, statistics
    cinza = img.convert('L'); px = cinza.load(); w, h = cinza.size
    k = H / 1440
    raios = (8.75 * k, 10.75 * k, 14.5 * k)  # disco, contorno, mapa em volta
    angulos = [(math.cos(a / 24 * 2 * math.pi), math.sin(a / 24 * 2 * math.pi)) for a in range(24)]
    folga = max(2, round(4 * k))
    def anel(cx, cy, r):
        v = []
        for c, s in angulos:
            x, y = round(cx + r * c), round(cy + r * s)
            if not (0 <= x < w and 0 <= y < h):
                return None
            v.append(px[x, y])
        return v
    for dy in range(-folga, folga + 1):
        for dx in range(-folga, folga + 1):
            cx, cy = w // 2 + dx, h // 2 + dy
            disco, fora = anel(cx, cy, raios[0]), anel(cx, cy, raios[2])
            # contorno: o anel mais escuro entre 10 e 12 px (a pé a sombra fica um pouco mais longe)
            aneis = [anel(cx, cy, r * k) for r in (10.25, 10.5, 10.75, 11.0, 11.25, 11.5, 11.75)]
            if disco is None or fora is None or None in aneis:
                continue
            contorno = min(aneis, key=statistics.mean)
            md, mc, mf = statistics.mean(disco), statistics.mean(contorno), statistics.mean(fora)
            if statistics.pstdev(disco) > 12 or mc > 60:
                continue
            # o contorno é bem mais escuro que o disco e que o mapa em volta (à noite disco e mapa ficam parecidos)
            if md - mc > 120 or (md - mc > 20 and mf - mc > 20):
                return True
    return False

class DetectorCena:
    # Olha a tela principal 2,5 vezes por segundo, numa linha própria; só lê a imagem, não guarda nada.
    def __init__(self, usar_hud=True):
        self.em_cena = False
        self.usar_hud = usar_hud
        self._parar = threading.Event()
        threading.Thread(target=self._rodar, daemon=True).start()

    @staticmethod
    def recorte_da_tela(x0, y0, larg, alt, w, h):
        # Copia um retângulo da tela (reduzindo para w x h) direto pelo Windows.
        from PIL import Image
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        tela = u.GetDC(0)
        dc = g.CreateCompatibleDC(tela)
        bmp = g.CreateCompatibleBitmap(tela, w, h)
        velho = g.SelectObject(dc, bmp)
        try:
            g.SetStretchBltMode(dc, 3)
            g.StretchBlt(dc, 0, 0, w, h, tela, x0, y0, larg, alt, 0x00CC0020)
            class BMI(ctypes.Structure):
                _fields_ = [('biSize', ctypes.c_uint32), ('biWidth', ctypes.c_int32), ('biHeight', ctypes.c_int32),
                            ('biPlanes', ctypes.c_uint16), ('biBitCount', ctypes.c_uint16), ('biCompression', ctypes.c_uint32),
                            ('biSizeImage', ctypes.c_uint32), ('a', ctypes.c_int32), ('b', ctypes.c_int32),
                            ('c', ctypes.c_uint32), ('d', ctypes.c_uint32)]
            bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
            buf = ctypes.create_string_buffer(w * h * 4)
            g.SelectObject(dc, velho)
            g.GetDIBits(dc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
        finally:
            g.DeleteObject(bmp); g.DeleteDC(dc); u.ReleaseDC(0, tela)
        return Image.frombuffer('RGB', (w, h), buf.raw, 'raw', 'BGRX', 0, 1)

    @classmethod
    def radar_visivel(cls):
        W, H = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
        lado = max(24, round(RADAR_R * H * 5))
        x0, y0 = round(RADAR_X * W) - lado // 2, round(RADAR_Y * H) - lado // 2
        return tem_radar(cls.recorte_da_tela(x0, y0, lado, lado, lado, lado), W, H)

    @staticmethod
    def faixa_da_tela():
        # Copia só uma faixa vertical do meio da tela principal (metade da largura, reduzida 4x), direto
        # pelo Windows: bem mais barato que capturar a tela toda.
        u = ctypes.windll.user32
        W, H = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        x0, larg = W // 4, W // 2
        return DetectorCena.recorte_da_tela(x0, 0, larg, H, larg // 4, H // 4)

    def _rodar(self):
        try:
            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # pixels reais da tela
        except Exception:
            pass
        seguidas = 0
        radar_ja_visto = False  # só confia no radar depois de vê-lo uma vez (outra resolução/HUD não esconde à toa)
        while not self._parar.wait(0.4):
            try:
                achou = tem_faixas_de_cena(self.faixa_da_tela(), self.em_cena)
                if self.usar_hud:
                    radar = self.radar_visivel()
                    radar_ja_visto = radar_ja_visto or radar
                    achou = achou or (radar_ja_visto and not radar)
            except Exception:
                achou = False
            # Muda só depois de leituras seguidas iguais, para não piscar: 3 para esconder (~1,2 s), 2 para voltar.
            seguidas = seguidas + 1 if achou != self.em_cena else 0
            if seguidas >= (3 if achou else 2):
                self.em_cena, seguidas = achou, 0

    def close(self):
        self._parar.set()


_nomes_por_pid = {}


def programa_em_foco():
    # Nome do executável (ex.: vodka.exe) da janela que está na frente, ou None se não der para saber.
    try:
        from ctypes import wintypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        nome = _nomes_por_pid.get(pid.value)
        if nome is None:
            h = k.OpenProcess(0x1000, False, pid.value)  # só consultar o nome
            if not h:
                return None
            try:
                buf = ctypes.create_unicode_buffer(32768); n = wintypes.DWORD(len(buf))
                if not k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                    return None
                nome = buf.value.replace('/', '\\').rsplit('\\', 1)[-1].lower()
            finally:
                k.CloseHandle(h)
            if len(_nomes_por_pid) > 200:
                _nomes_por_pid.clear()
            _nomes_por_pid[pid.value] = nome
        return nome
    except Exception:
        return None


def aplicar_clique_atraves(hwnd, user32, alfa=1.0):
    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x00080000
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_TOOLWINDOW = 0x00000080
    LWA_ALPHA = 0x2
    estilo = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, estilo | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW)
    user32.SetLayeredWindowAttributes(hwnd, 0, int(255 * alfa), LWA_ALPHA)


def aplicar_sempre_no_topo_sem_barra(hwnd, user32):
    # So esconde da barra de tarefas/Alt+Tab; nao mexe em clique.
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080
    estilo = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, estilo | WS_EX_TOOLWINDOW)


def main():
    import sys
    if sys.stdout is None:  # aberto sem console (pythonw): avisos vao para Dados/minimapa.log
        try:
            sys.stdout = sys.stderr = open(USER_DATA / 'minimapa.log', 'w', encoding='utf-8', buffering=1)
        except OSError:
            pass
    import tkinter as tk

    cfg = config()
    tam = int(cfg.get('overlay_tam', TAM_PADRAO))
    estado = {'zoom': ler_zoom(cfg), 'esconder': cfg.get('overlay_coletados') == 'sumir', 'mover': False}
    porta = int(cfg.get('overlay_porta', 8765))
    clique_atravessa = bool(cfg.get('overlay_clique_atravessa', True))
    estilo_mapa = str(cfg.get('overlay_mapa', 'night'))
    pontos = carregar_pontos()
    fonte = Fonte(porta)

    root = tk.Tk()
    root.title('Leonida Tracker · minimapa')
    root.overrideredirect(True)
    root.attributes('-topmost', True)

    user32 = None
    try:
        user32 = ctypes.windll.user32
    except (AttributeError, OSError):
        print('[minimapa] Este overlay só funciona no Windows.', flush=True)

    sx = int(cfg['overlay_x']) if 'overlay_x' in cfg else None
    sy = int(cfg['overlay_y']) if 'overlay_y' in cfg else None
    if sx is None or sy is None:
        try:
            tela_w = user32.GetSystemMetrics(0) if user32 else root.winfo_screenwidth()
            tela_h = user32.GetSystemMetrics(1) if user32 else root.winfo_screenheight()
        except Exception:
            tela_w, tela_h = root.winfo_screenwidth(), root.winfo_screenheight()
        sx = sx if sx is not None else tela_w - tam - 24
        # À direita, terminando a 70% da altura: acima das opções de interação do jogo (Dançar, falar...),
        # que sobem do rodapé quando há várias, e abaixo do que aparece no alto da tela.
        sy = sy if sy is not None else round(tela_h * 0.70) - tam
    root.geometry(f'{tam}x{tam}+{sx}+{sy}')

    canvas = tk.Canvas(root, width=tam, height=tam, bg=PANEL, highlightthickness=0)
    canvas.pack()
    estado['fundo'] = FundoMapa(tam, estado['zoom'], estilo_mapa)
    icones = Icones()

    janela = {'hwnd': None, 'alfa': opacidade(cfg)}

    detector = DetectorCena(bool(cfg.get('overlay_seguir_hud', True))) if cfg.get('overlay_esconder_cenas', True) else None

    def aplicar_alfa(alfa):
        janela['alfa'] = alfa
        if (estado.get('cena') or estado.get('fora_do_jogo')) and not estado['mover']:
            alfa = 0  # escondido: cena de cinema ou o jogo não está na frente
        if clique_atravessa and user32 and janela['hwnd']:
            try:
                user32.SetLayeredWindowAttributes(janela['hwnd'], 0, int(255 * alfa), 0x2)
            except Exception:
                pass
        else:
            try:
                root.attributes('-alpha', alfa)
            except Exception:
                pass

    def arredondar(hwnd):
        # Recorta a janela com cantos arredondados (o Windows passa a desenhar só dentro dessa forma).
        try:
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, tam + 1, tam + 1, RAIO * 2, RAIO * 2)
            user32.SetWindowRgn(hwnd, rgn, True)
        except Exception as e:
            print('[minimapa] Sem cantos arredondados: ' + str(e), flush=True)

    def borda():
        # Contorno que acompanha os cantos arredondados.
        r, a, b = RAIO, 0.5, tam - 1.5
        pts = [a + r, a, b - r, a, b, a, b, a + r, b, b - r, b, b, b - r, b, a + r, b, a, b, a, b - r, a, a + r, a, a]
        canvas.create_polygon(pts, smooth=True, fill='', outline=LINE, width=2)

    def aplicar_estilo_janela():
        if not user32:
            aplicar_alfa(janela['alfa'])
            return
        try:
            root.update_idletasks()
            hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
            janela['hwnd'] = hwnd
            arredondar(hwnd)
            if clique_atravessa:
                aplicar_clique_atraves(hwnd, user32, janela['alfa'])
                print('[minimapa] Clique-através ligado: a janela não responde ao mouse.', flush=True)
            else:
                aplicar_sempre_no_topo_sem_barra(hwnd, user32)
                aplicar_alfa(janela['alfa'])
        except Exception as e:
            print('[minimapa] Não foi possível aplicar o estilo de janela: ' + str(e), flush=True)

    def vigiar_config():
        # O controle "Transp." do mapa no navegador grava em Dados/config.json; aplica sem reabrir.
        cfg_atual = config()
        alfa = opacidade(cfg_atual)
        if abs(alfa - janela['alfa']) > 0.005:
            aplicar_alfa(alfa)
        estado['esconder'] = cfg_atual.get('overlay_coletados') == 'sumir'
        z = ler_zoom(cfg_atual)
        if abs(z - estado['zoom']) > 1e-4:
            estado['zoom'] = z
            estado['fundo'] = FundoMapa(tam, z, estilo_mapa)
        # Só aparece com o jogo na frente (alt+tab esconde). Sem jogo configurado, fica sempre visível.
        jogo = str(cfg_atual.get('processo') or '').strip().lower()
        if jogo and cfg_atual.get('overlay_so_no_jogo', True):
            foco = programa_em_foco()
            fora = foco is not None and foco != jogo
        else:
            fora = False
        if fora != bool(estado.get('fora_do_jogo')):
            estado['fora_do_jogo'] = fora
            aplicar_alfa(janela['alfa'])
        cena = bool(detector and detector.em_cena)
        if cena != bool(estado.get('cena')):
            estado['cena'] = cena
            print('[minimapa] ' + ('Cena de cinema: minimapa escondido.' if cena else 'Fim da cena: minimapa de volta.'), flush=True)
            aplicar_alfa(janela['alfa'])
        mover = bool(cfg_atual.get('overlay_mover'))
        if mover != estado['mover']:
            modo_mover(mover)
        root.after(250, vigiar_config)

    root.after(1000, vigiar_config)

    root.after(150, aplicar_estilo_janela)

    def salvar_posicao():
        # Guarda o lugar escolhido em Dados/config.json, pelo Tracker (o mesmo que grava o resto das opções).
        x, y = root.winfo_x(), root.winfo_y()
        print(f'[minimapa] Posição salva: "overlay_x": {x}, "overlay_y": {y}', flush=True)
        def enviar():
            try:
                pedido = urllib.request.Request(f'http://127.0.0.1:{porta}/api/overlay/config', method='POST',
                                                data=json.dumps({'x': x, 'y': y}).encode(),
                                                headers={'Content-Type': 'application/json'})
                urllib.request.urlopen(pedido, timeout=3).read()
            except (OSError, ValueError) as e:
                print('[minimapa] Não foi possível salvar a posição: ' + str(e), flush=True)
        threading.Thread(target=enviar, daemon=True).start()

    def modo_mover(ligar):
        # "Mover minimapa" no mapa: a janela passa a aceitar o mouse para ser arrastada; ao terminar, volta a
        # deixar os cliques passarem para o jogo.
        estado['mover'] = ligar
        hwnd = janela['hwnd']
        if clique_atravessa and user32 and hwnd:
            try:
                GWL_EXSTYLE, WS_EX_TRANSPARENT = -20, 0x00000020
                s = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                user32.SetWindowLongW(hwnd, GWL_EXSTYLE, (s & ~WS_EX_TRANSPARENT) if ligar else (s | WS_EX_TRANSPARENT))
            except Exception as e:
                print('[minimapa] Não foi possível trocar o modo de clique: ' + str(e), flush=True)
        root.configure(cursor='fleur' if ligar else '')
        aplicar_alfa(janela['alfa'])  # no modo mover ele aparece mesmo fora do jogo ou em cena
        estado['ultimo_quadro'] = None  # redesenha para mostrar/tirar o aviso

    arraste = {}

    def iniciar(e):
        if estado['mover'] or not clique_atravessa:
            arraste['x'] = e.x_root - root.winfo_x(); arraste['y'] = e.y_root - root.winfo_y()

    def mover(e):
        if 'x' in arraste:
            root.geometry(f'+{e.x_root - arraste["x"]}+{e.y_root - arraste["y"]}')

    def soltar(e):
        if arraste.pop('x', None) is not None:
            arraste.pop('y', None)
            salvar_posicao()

    canvas.bind('<Button-1>', iniciar)
    canvas.bind('<B1-Motion>', mover)
    canvas.bind('<ButtonRelease-1>', soltar)

    cones = {}

    fontes = {}

    def escrever_alvo(alvo):
        # Nome e categoria do item que o F3 vai marcar, no topo do minimapa (texto com sombra, sem caixa).
        if not alvo:
            return
        import tkinter.font as tkfont
        linhas = [(str(alvo.get('nome', '')), ('Segoe UI', 10, 'bold'), '#ffffff', 16),
                  (str(alvo.get('categoria', '')), ('Segoe UI', 8), '#c7d3e3', 33)]
        for texto, fonte_txt, cor, y in linhas:
            if not texto:
                continue
            medida = fontes.get(fonte_txt)
            if medida is None:  # uma por estilo, criada uma vez só
                medida = fontes[fonte_txt] = tkfont.Font(root=root, family=fonte_txt[0], size=fonte_txt[1], weight=fonte_txt[2] if len(fonte_txt) > 2 else 'normal')
            if medida.measure(texto) > tam - 20:  # não cabe: corta com reticências
                while texto and medida.measure(texto + '…') > tam - 20:
                    texto = texto[:-1]
                texto = texto.rstrip() + '…'
            for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1), (0, 2)):
                canvas.create_text(tam / 2 + dx, y + dy, text=texto, fill='#05080d', font=fonte_txt)
            canvas.create_text(tam / 2, y, text=texto, fill=cor, font=fonte_txt)

    def suavizar_pos(x, y):
        # Mesmo princípio da seta: o mapa desliza até a posição lida. Teleporte (mais de 150 m) pula direto.
        v = estado.get('pos_visto')
        if v is None or math.hypot(x - v[0], y - v[1]) > 150:
            v = (x, y)
        else:
            v = (v[0] + (x - v[0]) * 0.4, v[1] + (y - v[1]) * 0.4)
            if math.hypot(x - v[0], y - v[1]) < 0.05:
                v = (x, y)
        estado['pos_visto'] = v
        return v

    def suavizar_rumo(alvo):
        # Anda uma parte do caminho até a direção lida a cada quadro (pelo lado mais curto): giro contínuo, sem pulos.
        if alvo is None:
            estado['rumo_visto'] = None
            return None
        v = estado.get('rumo_visto')
        if v is None:
            v = alvo
        else:
            d = (alvo - v + 540) % 360 - 180
            v = alvo if abs(d) < 0.5 else (v + d * 0.45) % 360
        estado['rumo_visto'] = v
        return v

    def imagem_cone(graus, andando):
        # Cone semitransparente (o Tk não tem transparência em formas; uma imagem com alfa tem). Guardado por ângulo.
        chave = (int(round(graus / 2)) * 2 % 360, andando)
        if chave in cones:
            return cones[chave]
        try:
            from PIL import Image, ImageDraw, ImageTk
        except ImportError:
            return None
        R, lado = 54, 54 * 2 + 2
        img = Image.new('RGBA', (lado, lado), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        forte = 200 if andando else 110
        ini, fim = -90 + chave[0] - 28, -90 + chave[0] + 28  # PIL: 0° = leste, sentido horário
        for i in range(R, 6, -2):  # degradê: mais forte perto do ponto
            a = int(forte * (0.3 + 0.7 * (1 - i / R)))
            d.pieslice((lado / 2 - i, lado / 2 - i, lado / 2 + i, lado / 2 + i), ini, fim, fill=(96, 165, 250, a))
        cones[chave] = ImageTk.PhotoImage(img)
        return cones[chave]

    def found(p):
        return bool(fonte.estado()[2].get(p.get('key')))

    def desenhar():
        inicio = time.perf_counter()
        if (estado.get('cena') or estado.get('fora_do_jogo')) and not estado['mover']:
            root.after(100, desenhar)  # escondido: não gasta desenhando
            estado['ultimo_quadro'] = None
            return
        # Nada mudou desde o último quadro (e nada está animando)? Não redesenha: parado, o custo fica perto de zero.
        assinatura = (fonte.estado(), fonte.alvo_f3(), estado['esconder'], estado['zoom'], id(estado['fundo']))
        if not estado.get('animando') and assinatura == estado.get('ultimo_quadro'):
            root.after(50, desenhar)
            return
        estado['ultimo_quadro'] = assinatura
        mexendo = False
        canvas.delete('all')
        conectado, gps, _ = fonte.estado()
        if not conectado:
            canvas.create_text(tam / 2, tam / 2, text='Tracker não iniciado', fill=MUTED, font=('Segoe UI', 9))
        elif not gps or not gps.get('ok'):
            canvas.create_text(tam / 2, tam / 2, text='Sem posição de GPS', fill=MUTED, font=('Segoe UI', 9))
        else:
            alvo_x, alvo_y = gps['position']['x'], gps['position']['y']
            px0, py0 = suavizar_pos(alvo_x, alvo_y)
            mexendo = (px0, py0) != (alvo_x, alvo_y)
            zoom, fundo = estado['zoom'], estado['fundo']
            manual = fonte.estado()[2]
            visiveis = []
            for p in pontos:
                x = tam / 2 + (p['x'] - px0) * zoom
                y = tam / 2 - (p['y'] - py0) * zoom
                if -ICONE <= x <= tam + ICONE and -ICONE <= y <= tam + ICONE:
                    achado = bool(manual.get(p.get('key')))
                    if achado and estado['esconder']:
                        continue
                    visiveis.append((x, y, p, achado))
            if fundo.ok and icones.ok:
                foto = fundo.foto_com_icones(px0, py0, visiveis, icones)
                canvas.create_image(0, 0, anchor='nw', image=foto)
            else:
                foto = fundo.foto_tk(px0, py0)
                if foto is not None:
                    canvas.create_image(0, 0, anchor='nw', image=foto)
                for x, y, p, achado in visiveis:
                    r = 4
                    canvas.create_oval(x - r, y - r, x + r, y + r, fill=OK if achado else PENDENTE, outline='#132030', width=1)
            alvo = fonte.alvo_f3()
            if alvo:
                # Anel em volta do item que o F3 vai marcar.
                for x, y, p, achado in visiveis:
                    if p.get('key') == alvo.get('key'):
                        canvas.create_oval(x - 14, y - 14, x + 14, y + 14, outline='#ffffff', width=2)
                        break
            rumo = suavizar_rumo(gps.get('heading'))
            mexendo = mexendo or (rumo is not None and rumo != gps.get('heading'))
            if rumo is not None:
                # Direção pelo movimento (0° = norte, horário): cone de visão + ponta de seta fora do ponto.
                c = tam / 2
                cone = imagem_cone(rumo, bool(gps.get('moving')) or gps.get('heading_source') == 'camera')
                if cone is not None:
                    canvas.create_image(c, c, image=cone)
                r = math.radians(rumo); cs, sn = math.cos(r), math.sin(r)
                pts = []
                for x, y in ((0, -19), (-7, -9), (7, -9)):
                    pts += [c + x * cs - y * sn, c + x * sn + y * cs]
                canvas.create_polygon(pts, fill='#ffffff', outline=PLAYER, width=2, joinstyle='round')
            canvas.create_oval(tam / 2 - 6, tam / 2 - 6, tam / 2 + 6, tam / 2 + 6, fill=PLAYER, outline='#ffffff', width=2)
        if conectado and gps and gps.get('ok'):
            escrever_alvo(fonte.alvo_f3())
        if estado['mover']:
            # Faixa de aviso enquanto o minimapa pode ser arrastado.
            canvas.create_rectangle(0, tam - 52, tam, tam, fill='#0b1018', outline='', stipple='')
            canvas.create_text(tam / 2, tam - 34, text='Arraste para mover', fill='#ffffff', font=('Segoe UI', 10, 'bold'))
            canvas.create_text(tam / 2, tam - 16, text='Clique em "Pronto" no mapa para fixar', fill='#c7d3e3', font=('Segoe UI', 8))
            canvas.create_rectangle(3, 3, tam - 3, tam - 3, outline='#40d6a2', width=2, dash=(6, 4))
        borda()
        # 60 quadros por segundo só enquanto a seta gira ou o mapa desliza; parado, 20 por segundo (sem remontar o mapa, quase sem custo).
        # Uma leitura nova do jogo muda o alvo, e o próximo quadro já volta para 60.
        estado['animando'] = mexendo
        gasto = (time.perf_counter() - inicio) * 1000
        root.after(max(1, int((16 if mexendo else 50) - gasto)), desenhar)

    desenhar()
    try:
        root.mainloop()
    finally:
        fonte.close()
        if detector:
            detector.close()


if __name__ == '__main__':
    main()
