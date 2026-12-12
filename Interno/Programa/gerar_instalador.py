"""Gera o ZIP do instalador do Leonida Tracker a partir desta pasta.

Inclui só o que o programa precisa para funcionar (lista abaixo) e as imagens do mapa de Dados/tiles.
Nunca inclui os seus dados pessoais (marcações, configurações, logs). O ZIP é criado ao lado desta pasta:
  Leonida Tracker <versão> - Instalador.zip
"""
import json, re, sys, time, zipfile
from pathlib import Path
from app_paths import INSTALL, INTERNAL, USER_DATA, WEB

PASTA_ZIP = 'Leonida Tracker - Instalador'
ARQUIVOS = [
    'Interno/Programa/app_paths.py', 'Interno/Programa/auto_gps.py', 'Interno/Programa/gps.py',
    'Interno/Programa/hotkey.py', 'Interno/Programa/overlay.py', 'Interno/Programa/tracker.py',
    'Interno/Programa/atualizador.py', 'Interno/Programa/identidade_windows.py', 'Interno/atualizacao.json',
    'Interno/Base/data.json', 'Interno/requirements.txt',
    'Interno/Mapa/index.html', 'Interno/Mapa/icon_manifest.json', 'Interno/Mapa/icones_minimapa.png',
    'Interno/Mapa/icones_minimapa.json', 'Interno/Mapa/leonida.ico', 'Interno/Mapa/icons/LICENSE',
    'Interno/Documentacao/ICONES-CREDITOS.txt',
    'Interno/Instalador/instalar.ps1', 'Interno/Instalador/desinstalar.ps1',
    'Ligar minimapa.bat', 'Dados/LEIA-ME.txt',
]
SEM_COMPRIMIR = {'.webp', '.png', '.ico', '.zip'}


def versao():
    m = re.search(r'^VERSION="([^"]+)"', (INTERNAL / 'Programa' / 'tracker.py').read_text(encoding='utf-8'), re.M)
    return m.group(1) if m else 'sem-versao'


def main():
    itens = []  # (arquivo no disco, caminho dentro do ZIP)
    faltando = []
    for rel in ARQUIVOS:
        f = INSTALL / rel
        (itens.append((f, f'{PASTA_ZIP}/app/{rel}')) if f.is_file() else faltando.append(rel))
    # Ícones das categorias: exatamente os que o mapa usa.
    manifesto = json.loads((WEB / 'icon_manifest.json').read_text(encoding='utf-8'))
    for v in manifesto.values():
        nome = v['local'].rsplit('/', 1)[-1]
        f = WEB / 'icons' / nome
        (itens.append((f, f'{PASTA_ZIP}/app/Interno/Mapa/icons/{nome}')) if f.is_file() else faltando.append('Interno/Mapa/icons/' + nome))
    # Imagens do mapa.
    tiles = sorted((USER_DATA / 'tiles').rglob('*.webp'))
    for f in tiles:
        itens.append((f, f'{PASTA_ZIP}/app/' + f.relative_to(INSTALL).as_posix()))
    # Arquivos da raiz do ZIP.
    inst = INTERNAL / 'Instalador'
    for nome, destino in (('Instalar Leonida Tracker.bat', 'Instalar Leonida Tracker.bat'),
                          ('LEIA-ME instalacao.txt', 'LEIA-ME.txt'),
                          ('README install.txt', 'README.txt'),
                          ('LEEME instalacion.txt', 'LEEME.txt'),
                          ('LEIA-ME usuario.txt', 'app/LEIA-ME.txt'),
                          ('README user.txt', 'app/README.txt'),
                          ('LEEME usuario.txt', 'app/LEEME.txt')):
        f = inst / nome
        (itens.append((f, f'{PASTA_ZIP}/{destino}')) if f.is_file() else faltando.append('Interno/Instalador/' + nome))

    if faltando:
        print('Faltam arquivos necessários; o instalador NÃO foi gerado:')
        for rel in sorted(set(faltando)):
            print('  - ' + rel)
        return 1
    try:
        repo = json.loads((INTERNAL / 'atualizacao.json').read_text(encoding='utf-8')).get('repositorio', '')
    except (OSError, ValueError):
        repo = ''
    if not repo:
        print('Aviso: Interno\\atualizacao.json está sem o repositório do GitHub; quem instalar não vai receber atualizações automáticas.')
    if not tiles:
        print('Aviso: nenhuma imagem do mapa em Dados\\tiles. O instalador vai sem o mapa offline.')

    saida = INSTALL.parent / f'Leonida Tracker {versao()} - Instalador.zip'
    tmp = saida.with_suffix('.tmp')
    inicio = time.time()
    total = 0
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for i, (f, arc) in enumerate(itens, 1):
            tipo = zipfile.ZIP_STORED if f.suffix.lower() in SEM_COMPRIMIR else zipfile.ZIP_DEFLATED
            z.write(f, arc, compress_type=tipo)
            total += f.stat().st_size
            if i % 500 == 0:
                print(f'  {i} de {len(itens)} arquivos...', flush=True)
    tmp.replace(saida)
    print(f'Pronto: {saida}')
    print(f'Para publicar: crie um Release com a tag v{versao()} no GitHub e anexe este ZIP (veja COMO PUBLICAR.txt).')
    print(f'{len(itens)} arquivos ({len(tiles)} imagens do mapa), {saida.stat().st_size / 1048576:.1f} MB, em {time.time() - inicio:.0f} s.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
