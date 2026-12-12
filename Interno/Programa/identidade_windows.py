"""Faz o Windows tratar o Tracker como "Leonida Tracker", e não como Python, na barra de tarefas.

O atalho abre o pythonw.exe; sem isto, a janela aberta ganha o ícone do Python e fica separada do
ícone fixado. Aqui: (1) o processo recebe uma identidade própria (AppUserModelID), (2) a janela do
mapa recebe o ícone do Leonida e (3) os atalhos recebem a mesma identidade, para o Windows juntar a
janela aberta com o atalho fixado.

Uso pela linha de comando (o instalador chama assim): python identidade_windows.py atalho1.lnk [atalho2.lnk ...]
"""
import ctypes, os, sys, threading, time
from ctypes import wintypes as w

APP_ID = 'LeonidaTracker.Mapa'


def definir_processo():
    """Precisa rodar antes de abrir qualquer janela."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        return True
    except (AttributeError, OSError):
        return False


# ------------------------------------------------------------------ ícone da janela
def _janelas_do_processo(titulo):
    u = ctypes.windll.user32
    meu = os.getpid(); achadas = []
    PROC = ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)

    def cb(h, _):
        pid = w.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == meu and u.IsWindowVisible(h):
            n = ctypes.create_unicode_buffer(256); u.GetWindowTextW(h, n, 256)
            if n.value.startswith(titulo):  # a página pode acrescentar a versão ao título
                achadas.append(h)
        return True
    u.EnumWindows(PROC(cb), 0)
    return achadas


def aplicar_icone(titulo, ico, espera=20):
    """Em segundo plano: assim que a janela com esse título aparecer, troca o ícone dela."""
    def tarefa():
        u = ctypes.windll.user32
        u.LoadImageW.restype = w.HANDLE
        u.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        LR_LOADFROMFILE, IMAGE_ICON, WM_SETICON = 0x10, 1, 0x80
        grande = u.LoadImageW(None, str(ico), IMAGE_ICON, 256, 256, LR_LOADFROMFILE)
        pequeno = u.LoadImageW(None, str(ico), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
        if not grande and not pequeno:
            print('[janela] não foi possível carregar o ícone: ' + str(ico), flush=True)
            return
        fim = time.time() + espera
        while time.time() < fim:
            hs = _janelas_do_processo(titulo)
            if hs:
                for h in hs:
                    u.SendMessageW(h, WM_SETICON, 1, grande or pequeno)   # ícone grande (barra de tarefas, Alt+Tab)
                    u.SendMessageW(h, WM_SETICON, 0, pequeno or grande)   # ícone pequeno (título)
                return
            time.sleep(0.2)
    try:
        threading.Thread(target=tarefa, daemon=True).start()
    except Exception as e:
        print('[janela] ícone: ' + repr(e), flush=True)


# ------------------------------------------------------------------ identidade nos atalhos (.lnk)
class _GUID(ctypes.Structure):
    _fields_ = [('a', ctypes.c_uint32), ('b', ctypes.c_uint16), ('c', ctypes.c_uint16), ('d', ctypes.c_ubyte * 8)]

    @classmethod
    def de(cls, texto):
        import uuid
        b = uuid.UUID(texto).bytes_le
        g = cls(); ctypes.memmove(ctypes.byref(g), b, 16); return g


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [('fmtid', _GUID), ('pid', ctypes.c_uint32)]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [('vt', ctypes.c_ushort), ('r1', ctypes.c_ushort), ('r2', ctypes.c_ushort), ('r3', ctypes.c_ushort),
                ('ptr', ctypes.c_void_p), ('extra', ctypes.c_void_p)]


_IID_IPropertyStore = '886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99'
_PKEY_AppUserModel_ID = ('9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3', 5)
_VT_LPWSTR = 31


def _metodo(obj, indice, *tipos):
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *tipos)(vtbl[indice])


def identidade_atalho(lnk):
    """Grava APP_ID no atalho, se ainda não tiver. Devolve True se o atalho ficou com a identidade."""
    if not os.path.isfile(lnk):
        return False
    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx(None, 2)  # aceita já inicializado
    loja = ctypes.c_void_p()
    iid = _GUID.de(_IID_IPropertyStore)
    try:
        ctypes.windll.shell32.SHGetPropertyStoreFromParsingName(str(lnk), None, 2, ctypes.byref(iid), ctypes.byref(loja))  # 2 = leitura e escrita
    except OSError:
        return False
    if not loja.value:
        return False
    chave = _PROPERTYKEY(_GUID.de(_PKEY_AppUserModel_ID[0]), _PKEY_AppUserModel_ID[1])
    try:
        atual = _PROPVARIANT()
        _metodo(loja, 5, ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT))(loja, ctypes.byref(chave), ctypes.byref(atual))
        if atual.vt == _VT_LPWSTR and ctypes.wstring_at(atual.ptr) == APP_ID:
            ole32.PropVariantClear(ctypes.byref(atual))
            return True
        ole32.PropVariantClear(ctypes.byref(atual))
        texto = ctypes.create_unicode_buffer(APP_ID)
        novo = _PROPVARIANT(vt=_VT_LPWSTR, ptr=ctypes.cast(texto, ctypes.c_void_p))
        _metodo(loja, 6, ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT))(loja, ctypes.byref(chave), ctypes.byref(novo))
        _metodo(loja, 7)(loja)  # Commit
        return True
    except OSError as e:
        print('[atalho] não foi possível gravar a identidade em ' + str(lnk) + ': ' + str(e), flush=True)
        return False
    finally:
        vtbl = ctypes.cast(loja, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])(loja)  # Release


def atalhos_padrao(pasta_instalacao):
    """Atalhos que o instalador e o Iniciar.bat criam."""
    from pathlib import Path
    nome = 'Leonida Tracker.lnk'
    lista = [Path(pasta_instalacao) / nome]
    appdata = Path(os.environ.get('APPDATA', ''))
    for pasta in (Path(os.environ.get('USERPROFILE', '')) / 'Desktop',
                  appdata / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs',
                  # cópia que o Windows guarda quando o atalho é fixado na barra de tarefas
                  appdata / 'Microsoft' / 'Internet Explorer' / 'Quick Launch' / 'User Pinned' / 'TaskBar'):
        lista.append(pasta / nome)
    return [p for p in lista if p.is_file()]


def ajustar_atalhos_em_segundo_plano(pasta_instalacao):
    """Para quem atualizou de uma versão antiga: os atalhos que já existem ganham a identidade."""
    def tarefa():
        for a in atalhos_padrao(pasta_instalacao):
            identidade_atalho(str(a))
    threading.Thread(target=tarefa, daemon=True).start()


if __name__ == '__main__':
    ok = all(identidade_atalho(a) for a in sys.argv[1:])
    print('Identidade do Leonida Tracker gravada nos atalhos.' if ok else 'Algum atalho ficou sem a identidade do Leonida Tracker.')
    sys.exit(0 if ok else 1)
