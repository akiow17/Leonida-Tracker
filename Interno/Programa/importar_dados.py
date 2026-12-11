"""Importação de vínculos pessoais; nunca altera a origem nem sobrescreve destino."""
from pathlib import Path
from shutil import copyfileobj
from app_paths import INSTALL, USER_DATA


def import_links(source, target):
    source, target = Path(source), Path(target)
    if not source.is_dir():
        raise ValueError('Pasta anterior nao encontrada.')
    target.mkdir(parents=True, exist_ok=True)
    candidates = {}
    # A instalação antiga era plana; a nova guarda vínculos em Dados.
    for folder in (source / 'Dados', source):
        if folder.is_dir():
            for p in sorted(folder.glob('*_links.json')):
                if p.is_file():
                    candidates.setdefault(p.name, p)
    copied, skipped = [], []
    for name, p in candidates.items():
        out = target / name
        try:
            with out.open('xb') as f:
                try:
                    with p.open('rb') as src:
                        copyfileobj(src, f)
                except BaseException:
                    f.close()
                    out.unlink(missing_ok=True)
                    raise
        except FileExistsError:
            skipped.append(name)
        else:
            copied.append(name)
    return copied, skipped


def main():
    USER_DATA.mkdir(parents=True, exist_ok=True)
    marker = USER_DATA / '.importacao_v1'
    # Always recover legacy links if extracted over an old version, even after first run.
    if any(INSTALL.glob('*_links.json')):
        copied, skipped = import_links(INSTALL, USER_DATA)
        if copied:
            print('Vinculos importados da pasta antiga:', ', '.join(copied))
        if skipped:
            print('Arquivos existentes preservados:', ', '.join(skipped))
        marker.touch(exist_ok=True)
    if marker.exists():
        return
    if any(USER_DATA.glob('*_links.json')):
        marker.touch(exist_ok=True)
        return
    print('\nPrimeira abertura da versao organizada.')
    print('Se voce ja usava o Leonida, cole o caminho da pasta anterior para importar os vinculos.')
    print('Se nao quiser importar agora, pressione Enter. Nenhum arquivo antigo sera apagado.')
    while True:
        try:
            raw = input('Pasta anterior (Enter para pular): ').strip().strip('"')
        except EOFError:
            raw = ''
        if not raw:
            break
        source = Path(raw).expanduser()
        try:
            copied, skipped = import_links(source, USER_DATA)
        except (ValueError, OSError) as exc:
            print('Nao foi possivel importar:', exc)
            continue
        if not copied and not skipped:
            print('Nenhum arquivo *_links.json encontrado nessa pasta. Tente outra ou pressione Enter.')
            continue
        print('Importados:', ', '.join(copied) or 'nenhum novo')
        if skipped:
            print('Arquivos existentes preservados:', ', '.join(skipped))
        break
    marker.touch(exist_ok=True)


if __name__ == '__main__':
    main()
