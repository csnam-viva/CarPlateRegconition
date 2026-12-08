import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from carplate.core import inspect, load_jpeg


class InputTests(unittest.TestCase):
    def test_folder_export_preserves_failures_and_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output = root / 'source', root / 'out'
            source.mkdir()
            Image.new('RGB', (800, 400), 'red').save(source / '차량.JPG')
            (source / 'bad.jpeg').write_bytes(b'broken')
            subprocess.run([sys.executable, '-m', 'carplate.cli', str(source), '--output', str(output), '--prepare'], check=True, capture_output=True)
            rows = json.loads((output / 'results.json').read_text(encoding='utf-8'))
            self.assertEqual(len(rows), 2)
            self.assertEqual({r['status'] for r in rows}, {'error', 'model_not_ready'})
            row = next(r for r in rows if r['status'] == 'model_not_ready')
            image, metadata, _ = load_jpeg(Path(row['prepared']['path']))
            self.assertEqual(image.size, (640, 480))
            self.assertFalse(metadata['progressive'])
            self.assertEqual(metadata['sha256'], row['prepared']['sha256'])
            self.assertEqual(row['plate_text'], '')
            self.assertNotIn('inference', row['timings_ms'])
            self.assertEqual(image.getpixel((0, 0)), (0, 0, 0))

    def test_exif_orientation_before_padding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'rotate.jpg'
            exif = Image.Exif()
            exif[274] = 6
            Image.new('RGB', (480, 640), 'white').save(path, exif=exif)
            image, _, result = inspect(path)
            self.assertEqual(result.status, 'model_not_ready')
            self.assertEqual(image.size, (640, 480))
            self.assertEqual(image.getpixel((0, 0)), (255, 255, 255))


if __name__ == '__main__':
    unittest.main()
