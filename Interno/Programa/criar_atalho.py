"""Cria o atalho "Leonida Tracker" na pasta do Tracker (e na Área de Trabalho, se existir).
O atalho abre o mapa numa janela própria usando pythonw.exe, então nenhuma tela preta aparece."""
import os, subprocess, sys
from pathlib import Path
from app_paths import INSTALL, INTERNAL

def ps(t):
    return "'" + str(t).replace("'", "''") + "'"

def criar(destino):
    pyw = INTERNAL / '.venv' / 'Scripts' / 'pythonw.exe'
    tracker = INTERNAL / 'Programa' / 'tracker.py'
    icone = INTERNAL / 'Mapa' / 'leonida.ico'
    comando = ('$s=(New-Object -ComObject WScript.Shell).CreateShortcut(' + ps(destino) + ');'
               '$s.TargetPath=' + ps(pyw) + ';'
               '$s.Arguments=' + ps(f'"{tracker}" --memoria --janela') + ';'
               '$s.WorkingDirectory=' + ps(INSTALL) + ';'
               '$s.IconLocation=' + ps(f'{icone},0') + ';'
               '$s.Description=' + ps('Leonida Tracker - mapa de colecionáveis') + ';'
               '$s.Save()')
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', comando],
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or '').strip()

def main():
    if os.name != 'nt':
        return 0
    alvos = [INSTALL / 'Leonida Tracker.lnk']
    desktop = Path(os.environ.get('USERPROFILE', '')) / 'Desktop'
    if '--area-de-trabalho' in sys.argv and desktop.is_dir():
        alvos.append(desktop / 'Leonida Tracker.lnk')
    for a in alvos:
        ok, erro = criar(a)
        if ok:
            try:  # mesma identidade da janela: o Windows junta a janela aberta com este atalho
                import identidade_windows
                identidade_windows.identidade_atalho(str(a))
            except Exception as e:
                print('Atalho sem identidade do Leonida Tracker: ' + repr(e))
        print(('Atalho criado: ' if ok else 'Não foi possível criar o atalho ') + str(a) + ('' if ok else ': ' + erro))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
