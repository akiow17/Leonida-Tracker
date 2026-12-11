"""Test actual entry point from an unrelated working directory, without PYTHONPATH."""
import json, os, socket, subprocess, sys, tempfile, time, unittest, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ENTRY=ROOT/'Interno'/'Programa'/'tracker.py'

class PackageStart(unittest.TestCase):
    def test_modes(self):
        for mode in ('memory','save'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                with socket.socket() as s:
                    s.bind(('127.0.0.1',0));port=s.getsockname()[1]
                args=['--memoria'] if mode=='memory' else [tmp]
                proc=subprocess.Popen([sys.executable,'-E','-u',str(ENTRY),*args,'--no-browser','--port',str(port)],cwd=tmp,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                try:
                    url=f'http://127.0.0.1:{port}'
                    for _ in range(100):
                        if proc.poll() is not None:self.fail(proc.stdout.read().decode('utf8','replace'))
                        try:
                            with urllib.request.urlopen(url+'/',timeout=1) as r:html=r.read()
                            break
                        except OSError:time.sleep(.1)
                    else:self.fail('HTTP startup timeout')
                    self.assertIn(b'v0.6.34',html)
                    for path in ('/data.json','/icon_manifest.json','/api/gps','/api/state'):
                        with urllib.request.urlopen(url+path,timeout=5) as r:obj=json.load(r)
                        if path=='/data.json':self.assertEqual(len(obj['points']),10254)
                        if path=='/api/gps':self.assertTrue(obj['enabled'])
                        if path=='/api/state':self.assertIn('ok',obj);self.assertEqual(obj['version'],'0.6.36')
                    with urllib.request.urlopen(url+'/icons/cocaine-flamingos.svg',timeout=5) as r:self.assertIn(b'<svg',r.read())
                finally:
                    proc.terminate()
                    try:proc.communicate(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.communicate()
if __name__=='__main__':unittest.main()
