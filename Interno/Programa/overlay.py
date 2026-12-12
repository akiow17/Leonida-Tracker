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
Todas as chaves são opcionais. Sem "overlay_x"/"overlay_y" a janela nasce à direita da tela principal,
um pouco abaixo do topo. Com "overlay_clique_atravessa": false, em vez de clique-através, você pode
arrastar a janela com o botão esquerdo para escolher o lugar; o canto final aparece no console
para copiar em "overlay_x"/"overlay_y" depois.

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
            self.parar.wait(.3)

    def _marcacoes_loop(self):
        while not self.parar.is_set():
            v = pedir_json(self.base + '/api/marcacoes')
            if isinstance(v, dict) and isinstance(v.get('manual'), dict):
                with self.lock:
                    self.manual = v['manual']
            self.parar.wait(.3)  # rapido: o F3 deve sumir com o item do minimapa quase na hora

    def estado(self):
        with self.lock:
            return self.conectado, self.gps, dict(self.manual)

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
    estado = {'zoom': ler_zoom(cfg), 'esconder': cfg.get('overlay_coletados') == 'sumir'}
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
        # Um pouco abaixo do topo, para nao cobrir o indicador de procurado/estrelas do jogo.
        sy = sy if sy is not None else round(tela_h * 0.28)
    root.geometry(f'{tam}x{tam}+{sx}+{sy}')

    canvas = tk.Canvas(root, width=tam, height=tam, bg=PANEL, highlightthickness=0)
    canvas.pack()
    estado['fundo'] = FundoMapa(tam, estado['zoom'], estilo_mapa)
    icones = Icones()

    janela = {'hwnd': None, 'alfa': opacidade(cfg)}

    def aplicar_alfa(alfa):
        janela['alfa'] = alfa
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
        root.after(700, vigiar_config)

    root.after(1000, vigiar_config)

    root.after(150, aplicar_estilo_janela)

    if not clique_atravessa:
        arraste = {}

        def iniciar(e):
            arraste['x'] = e.x_root - root.winfo_x(); arraste['y'] = e.y_root - root.winfo_y()

        def mover(e):
            root.geometry(f'+{e.x_root - arraste["x"]}+{e.y_root - arraste["y"]}')

        def soltar(e):
            print(f'[minimapa] Posição atual: "overlay_x": {root.winfo_x()}, "overlay_y": {root.winfo_y()}', flush=True)

        canvas.bind('<Button-1>', iniciar)
        canvas.bind('<B1-Motion>', mover)
        canvas.bind('<ButtonRelease-1>', soltar)

    def found(p):
        return bool(fonte.estado()[2].get(p.get('key')))

    def desenhar():
        canvas.delete('all')
        conectado, gps, _ = fonte.estado()
        if not conectado:
            canvas.create_text(tam / 2, tam / 2, text='Tracker não iniciado', fill=MUTED, font=('Segoe UI', 9))
        elif not gps or not gps.get('ok'):
            canvas.create_text(tam / 2, tam / 2, text='Sem posição de GPS', fill=MUTED, font=('Segoe UI', 9))
        else:
            px0, py0 = gps['position']['x'], gps['position']['y']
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
            canvas.create_oval(tam / 2 - 6, tam / 2 - 6, tam / 2 + 6, tam / 2 + 6, fill=PLAYER, outline='#ffffff', width=2)
        borda()
        root.after(300, desenhar)

    desenhar()
    try:
        root.mainloop()
    finally:
        fonte.close()


if __name__ == '__main__':
    main()
