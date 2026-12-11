"""TileCache.get(): imagens do mapa servidas de Dados/tiles; o site so e consultado para o que falta.
O botao "Baixar mapa" foi removido na v0.6.35 (o mapa inteiro pode ser copiado do projeto de origem)."""
import sys, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Programa'))
import tracker as t



class TileCacheTests(unittest.TestCase):
    def test_404_e_lembrado_sem_pedir_de_novo_ao_site(self):
        cache = t.TileCache()
        import urllib.error, unittest.mock as mock
        cache.path = lambda *a: t.Path('/nao/existe/x.webp')
        with mock.patch('urllib.request.urlopen', side_effect=urllib.error.HTTPError('u', 404, 'nao', {}, None)) as m:
            self.assertEqual(cache.get('day', 1, 0, 0)[1], 'erro 404')
            self.assertEqual(cache.get('day', 1, 0, 0)[1], 'erro 404')
        self.assertEqual(m.call_count, 1)

    def test_limite_de_acesso_pausa_2min_nao_10(self):
        cache = t.TileCache()
        import urllib.error, unittest.mock as mock
        with mock.patch('urllib.request.urlopen', side_effect=urllib.error.HTTPError('u', 429, 'limite', {}, None)):
            data, how = cache.get('day', 0, 0, 0)
        self.assertEqual(how, 'limite')
        with cache.lock:
            restante = cache.cool - time.time()
        self.assertLess(restante, 130)  # 2 min (com folga), nao mais 10


if __name__ == '__main__':
    unittest.main()
