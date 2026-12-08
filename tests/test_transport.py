from hashlib import sha256
from http.server import HTTPServer
from io import BytesIO
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image
from carplate.device import send_jpeg, validate_jpeg
from carplate.emulator import Handler


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def test_identical_bytes_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '차량.jpg'
            Image.new('RGB', (640, 480), 'blue').save(path)
            result = send_jpeg(self.url, path)
            self.assertEqual(result['device']['input_sha256'], sha256(path.read_bytes()).hexdigest())
            self.assertEqual(result['device']['status'], 'model_not_ready')
            self.assertEqual(result['device']['target'], 'host_emulator')
            self.assertTrue(result['device']['emulated'])
            self.assertEqual(result['device']['plate_text'], '')

    def test_server_rejects_hash_corruption(self):
        req = Request(self.url + '/v1/jpeg', data=b'bad', headers={'Content-Type': 'image/jpeg', 'X-Image-SHA256': 'wrong'}, method='POST')
        with self.assertRaises(HTTPError) as caught:
            urlopen(req, timeout=2)
        self.assertEqual(caught.exception.code, 400)
        caught.exception.close()

    def test_nonstandard_inputs_rejected(self):
        for size, progressive in [((320, 240), False), ((640, 480), True)]:
            buf = BytesIO()
            Image.new('RGB', size).save(buf, 'JPEG', progressive=progressive)
            with self.assertRaises(ValueError):
                validate_jpeg(buf.getvalue())
