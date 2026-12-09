import base64
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from PIL import Image


class BridgeTests(unittest.TestCase):
    def test_json_lines_unicode_image_and_recoverable_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '번호판.jpg'
            Image.new('RGB', (800, 400), 'blue').save(path)
            commands = [
                {'command': 'image', 'path': str(path)},
                {'command': 'recognize'},
                {'command': 'unknown'},
                {'command': 'image', 'path': str(path)},
            ]
            run = subprocess.run([sys.executable, '-m', 'carplate.dotnet_bridge'],
                                 input=''.join(json.dumps(c) + '\n' for c in commands),
                                 encoding='utf-8', capture_output=True, timeout=20)
            self.assertEqual(run.returncode, 0, run.stderr)
            replies = [json.loads(line) for line in run.stdout.splitlines()]
            self.assertEqual([r['ok'] for r in replies], [True, False, False, True])
            with Image.open(BytesIO(base64.b64decode(replies[0]['image']))) as image:
                self.assertEqual(image.size, (640, 480))
            self.assertIn('먼저', replies[1]['error'])

    def test_save_frame_matches_processed_input(self):
        from carplate.dotnet_bridge import Backend
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, dest = root / 'source.jpg', root / 'saved.jpg'
            Image.new('RGB', (800, 600), 'red').save(source)
            backend = Backend()
            backend.handle({'command': 'image', 'path': str(source)})
            backend.handle({'command': 'save_frame', 'path': str(dest)})
            with Image.open(dest) as image:
                self.assertEqual(image.size, (640, 480))
            backend.close_camera()

    def test_input_time_recorded_and_failed_load_clears_previous_frame(self):
        from types import SimpleNamespace
        from carplate.core import Result
        from carplate.dotnet_bridge import Backend
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'frame.jpg'
            Image.new('RGB', (640, 480), 'white').save(path)
            backend = Backend()
            backend.pipeline = SimpleNamespace(recognize=lambda *args: Result(request_id='test', source='test', timings_ms={'recognition_total': 10.0}))
            backend.handle({'command': 'image', 'path': str(path)})
            result = backend.handle({'command': 'recognize'})['result']
            self.assertGreaterEqual(result['timings_ms']['input_total'], 0)
            self.assertEqual(result['timings_ms']['recognition_total'], 10.0)
            with self.assertRaises(OSError):
                backend.handle({'command': 'image', 'path': str(Path(tmp) / 'missing.jpg')})
            with self.assertRaises(ValueError):
                backend.handle({'command': 'recognize'})
