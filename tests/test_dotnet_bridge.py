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
