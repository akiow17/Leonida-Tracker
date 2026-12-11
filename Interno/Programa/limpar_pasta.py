"""Move para _para_apagar os arquivos que o Leonida Tracker não usa mais. Nada é apagado:
confira a pasta _para_apagar e apague você mesmo quando quiser (ou mova de volta o que precisar)."""
import json, shutil, sys, time
from pathlib import Path
from app_paths import INSTALL, WEB

DESTINO = INSTALL / '_para_apagar'

# Sobras da leitura de colecionáveis na memória (abandonada em 10/12/2026), do modo "saves" e de testes antigos.
FIXOS = [
    'Diagnostico 3 tabelas',            # diagnósticos da leitura de memória
    'Interno/Diagnosticos',             # idem
    'Interno/Overlay',                  # cópia antiga do "Ligar minimapa.bat" (o da raiz continua)
    'Interno/Programa/__pycache__',     # cache de módulos que já foram removidos
    'Interno/Programa/importar_dados.py',
    'Iniciar com saves.bat',            # modo saves, não usado mais
    'Dados/.importacao_v1', 'Dados/coletas_log.jsonl', 'Dados/aprendidos_links.json',
    'Interno/Testes/test_fast_start.py', 'Interno/Testes/test_hoop_learning.py',
    'Interno/Testes/test_mapping_audit.py', 'Interno/Testes/test_probe_collectibles.py',
    'Interno/Testes/test_reading_titles.py', 'Interno/Testes/test_recovery_ranges.py',
    'Interno/Testes/test_rxmen.py', 'Interno/Testes/test_style45.py', 'Interno/Testes/test_sync_independent.py',
]


def candidatos():
    itens = [INSTALL / r for r in FIXOS]
    itens += sorted((INSTALL / 'Dados').glob('*_links.json'))          # vínculos da leitura de memória
    itens += [f for f in (INSTALL / 'Interno' / 'Base').glob('*') if f.name != 'data.json']  # sementes da memória
    usados = {v['local'].rsplit('/', 1)[-1] for v in json.loads((WEB / 'icon_manifest.json').read_text(encoding='utf-8')).values()}
    itens += [f for f in sorted((WEB / 'icons').glob('*')) if f.is_file() and f.name not in usados and f.name != 'LICENSE']
    unicos = list(dict.fromkeys(p.resolve() for p in itens))  # sem repetir o mesmo arquivo
    return [p for p in unicos if p.exists()]


def tamanho(p):
    return p.stat().st_size if p.is_file() else sum(f.stat().st_size for f in p.rglob('*') if f.is_file())


def main():
    itens = candidatos()
    if not itens:
        print('Nada para limpar: a pasta já está só com o necessário.')
        return 0
    print('Estes itens não são usados pelo Leonida Tracker e vão para a pasta _para_apagar:\n')
    for p in itens:
        print(f'  {p.relative_to(INSTALL.resolve())}  ({tamanho(p) / 1024:.0f} KB)')
    print(f'\nTotal: {len(itens)} itens, {sum(tamanho(p) for p in itens) / 1048576:.1f} MB')
    if input('\nMover agora? (S/N) ').strip().lower() not in ('s', 'sim'):
        print('Nada foi movido.')
        return 0
    lista = []
    for p in itens:
        if not p.exists():
            continue
        rel = p.relative_to(INSTALL.resolve())
        alvo = DESTINO / rel
        if alvo.exists():
            alvo = alvo.with_name(alvo.name + '.' + time.strftime('%Y%m%d-%H%M%S'))
        alvo.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(alvo))
        lista.append(str(rel))
    with open(DESTINO / 'LISTA.txt', 'a', encoding='utf-8') as f:
        f.write(f'Movidos em {time.strftime("%d/%m/%Y %H:%M")}:\n' + ''.join(f'  {r}\n' for r in lista))
    print(f'\nPronto: {len(lista)} itens movidos para {DESTINO}. Confira e apague quando quiser.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
