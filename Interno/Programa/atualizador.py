"""Aplica uma atualização do Leonida Tracker baixada do GitHub (chamado pelo próprio Tracker).

Roda como processo separado, a partir de uma cópia na pasta temporária, porque precisa substituir os
arquivos do programa enquanto ele está fechado:
  1. espera o Tracker fechar;
  2. copia os arquivos novos do ZIP (pasta app/) por cima da instalação — nunca mexe nas marcações,
     configurações e logs em Dados; imagens do mapa só são copiadas se faltarem;
  3. se os componentes do Python mudaram, instala o que falta;
  4. abre o Tracker de novo.
Tudo fica registrado em Dados/atualizacao.log.
"""
import argparse, ctypes, os, subprocess, sys, time, zipfile
from pathlib import Path

PREFIXO_APP = '/app/'
SEM_JANELA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def log(destino, msg):
    try:
        with open(Path(destino) / 'Dados' / 'atualizacao.log', 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + msg + '\n')
    except OSError:
        pass


def aviso(msg, erro=False):
    if os.name == 'nt':
        try:
            ctypes.windll.user32.MessageBoxW(0, msg, 'Leonida Tracker', 0x10 if erro else 0x40)
        except Exception:
            pass


def esperar_processo(pid, segundos=40):
    if not pid:
        return
    if os.name == 'nt':
        SYNCHRONIZE = 0x00100000
        h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
        if h:
            ctypes.windll.kernel32.WaitForSingleObject(h, int(segundos * 1000))
            ctypes.windll.kernel32.CloseHandle(h)
        time.sleep(.8)  # deixa o Windows soltar os arquivos
    else:
        fim = time.time() + segundos
        while time.time() < fim:
            try:
                os.kill(int(pid), 0)
            except OSError:
                return
            time.sleep(.3)


def aplicar(zip_path, destino):
    destino = Path(destino)
    copiados = 0
    req_antes = (destino / 'Interno' / 'requirements.txt').read_bytes() if (destino / 'Interno' / 'requirements.txt').is_file() else b''
    with zipfile.ZipFile(zip_path) as z:
        nomes = [n for n in z.namelist() if PREFIXO_APP in n and not n.endswith('/')]
        if not any(n.endswith('/app/Interno/Programa/tracker.py') for n in nomes):
            raise ValueError('o pacote baixado não é uma versão do Leonida Tracker')
        for n in nomes:
            rel = n.split(PREFIXO_APP, 1)[1]
            partes = Path(rel).parts
            if '..' in partes or Path(rel).is_absolute():
                continue
            alvo = destino / rel
            if partes[0] == 'Dados':
                # Dados é do usuário: só entram imagens do mapa que ainda não existem.
                if len(partes) < 2 or partes[1] != 'tiles' or alvo.exists():
                    continue
            alvo.parent.mkdir(parents=True, exist_ok=True)
            tmp = alvo.with_name(alvo.name + '.novo')
            with z.open(n) as src, open(tmp, 'wb') as out:
                while True:
                    bloco = src.read(1 << 20)
                    if not bloco:
                        break
                    out.write(bloco)
            for tentativa in range(10):
                try:
                    os.replace(tmp, alvo)
                    break
                except PermissionError:
                    time.sleep(.5)
            else:
                raise PermissionError(f'não foi possível substituir {rel} (arquivo em uso)')
            copiados += 1
    req_depois = (destino / 'Interno' / 'requirements.txt').read_bytes() if (destino / 'Interno' / 'requirements.txt').is_file() else b''
    return copiados, req_antes != req_depois


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip', required=True)
    ap.add_argument('--destino', required=True)
    ap.add_argument('--pid', type=int, default=0)
    ap.add_argument('--versao', default='')
    a = ap.parse_args()
    destino = Path(a.destino)
    venv = destino / 'Interno' / '.venv' / 'Scripts'
    python = venv / ('python.exe' if os.name == 'nt' else 'python')
    pythonw = venv / 'pythonw.exe' if (venv / 'pythonw.exe').is_file() else python
    log(destino, f'Iniciando atualização para {a.versao or "nova versão"}.')
    esperar_processo(a.pid)
    ok = True
    try:
        copiados, req_mudou = aplicar(a.zip, destino)
        log(destino, f'{copiados} arquivos atualizados.')
        if req_mudou and python.is_file():
            log(destino, 'Componentes do Python mudaram: instalando...')
            r = subprocess.run([str(python), '-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r',
                                str(destino / 'Interno' / 'requirements.txt')], capture_output=True, text=True, creationflags=SEM_JANELA)
            log(destino, 'pip: ' + ('ok' if r.returncode == 0 else 'falhou: ' + (r.stderr or '')[-1500:]))
    except Exception as e:
        ok = False
        log(destino, 'ERRO: ' + repr(e))
        aviso('Não foi possível concluir a atualização do Leonida Tracker.\n\n' + str(e) +
              '\n\nO Tracker vai abrir na versão anterior. Detalhes em Dados\\atualizacao.log.', erro=True)
    finally:
        try:
            os.remove(a.zip)
        except OSError:
            pass
    subprocess.Popen([str(pythonw), str(destino / 'Interno' / 'Programa' / 'tracker.py'), '--memoria', '--janela'],
                     cwd=str(destino), creationflags=SEM_JANELA)
    log(destino, 'Tracker reaberto.' if ok else 'Tracker reaberto (sem atualizar).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
