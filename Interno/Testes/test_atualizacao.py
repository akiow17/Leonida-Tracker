"""Atualizacao pelo GitHub: comparacao de versoes, leitura do release e aplicacao do pacote sem tocar em Dados."""
import io, json, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Programa'))
import tracker as t
import atualizador as a

P = 'Leonida Tracker - Instalador/app/'


def pacote(arquivos):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for nome, dado in arquivos.items():
            z.writestr(P + nome, dado)
    return buf.getvalue()


class Resposta(io.BytesIO):
    headers = {}
    def __enter__(self): return self
    def __exit__(self, *a): return False


class AtualizacaoTests(unittest.TestCase):
    def test_comparacao_de_versoes(self):
        self.assertGreater(t.versao_tupla('v0.6.10'), t.versao_tupla('0.6.9'))
        self.assertGreater(t.versao_tupla('0.7.0'), t.versao_tupla('0.6.36'))
        self.assertEqual(t.versao_tupla('v0.6.36'), t.versao_tupla('0.6.36'))

    def _verificar(self, release):
        at = t.Atualizacao(); at.repo = 'fulano/leonida-tracker'
        with mock.patch('urllib.request.urlopen', return_value=Resposta(json.dumps(release).encode())):
            at._verificar()
        return at.status()

    def test_release_mais_novo_com_zip_fica_disponivel(self):
        st = self._verificar({'tag_name': 'v99.0.0', 'body': 'novidades', 'assets': [
            {'name': 'Leonida Tracker 99.0.0 - Instalador.zip', 'browser_download_url': 'https://github.com/x/y/releases/download/v99/a.zip', 'size': 10}]})
        self.assertEqual(st['estado'], 'disponivel'); self.assertEqual(st['nova'], '99.0.0')

    def test_mesma_versao_fica_atualizado(self):
        st = self._verificar({'tag_name': 'v' + t.VERSION, 'assets': [{'name': 'a.zip', 'browser_download_url': 'https://github.com/a.zip'}]})
        self.assertEqual(st['estado'], 'atualizado')

    def test_sem_repositorio(self):
        at = t.Atualizacao(); at.repo = ''
        at._verificar(); self.assertEqual(at.status()['estado'], 'sem_repositorio')

    def test_download_so_do_github(self):
        at = t.Atualizacao(); at.info.update(estado='disponivel', url='https://exemplo.com/a.zip', nova='9')
        ok, erro = at.instalar(); self.assertFalse(ok)

    def test_aplicar_preserva_dados_do_usuario(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / 'Dados' / 'tiles' / 'night' / '0').mkdir(parents=True)
            (d / 'Dados' / 'marcacoes_manuais.json').write_text('MEU')
            (d / 'Dados' / 'tiles' / 'night' / '0' / '0,0,0.webp').write_text('VELHO')
            (d / 'Interno' / 'Programa').mkdir(parents=True)
            (d / 'Interno' / 'Programa' / 'tracker.py').write_text('antigo')
            (d / 'Interno' / 'requirements.txt').write_text('a')
            z = d / 'p.zip'
            z.write_bytes(pacote({'Interno/Programa/tracker.py': 'novo', 'Interno/requirements.txt': 'a\nb',
                                  'Dados/marcacoes_manuais.json': 'SOBRESCREVER?', 'Dados/LEIA-ME.txt': 'x',
                                  'Dados/tiles/night/0/0,0,0.webp': 'NOVO', 'Dados/tiles/night/0/0,0,1.webp': 'FALTAVA',
                                  '../fora.txt': 'perigo'}))
            copiados, req = a.aplicar(z, d)
            self.assertEqual((d / 'Interno/Programa/tracker.py').read_text(), 'novo')
            self.assertEqual((d / 'Dados/marcacoes_manuais.json').read_text(), 'MEU')
            self.assertEqual((d / 'Dados/tiles/night/0/0,0,0.webp').read_text(), 'VELHO')
            self.assertEqual((d / 'Dados/tiles/night/0/0,0,1.webp').read_text(), 'FALTAVA')
            self.assertFalse((d.parent / 'fora.txt').exists())
            self.assertTrue(req)

    def test_aplicar_recusa_pacote_estranho(self):
        with tempfile.TemporaryDirectory() as d:
            z = Path(d) / 'p.zip'; z.write_bytes(pacote({'qualquer.txt': 'x'}))
            with self.assertRaises(ValueError):
                a.aplicar(z, d)


if __name__ == '__main__':
    unittest.main()
