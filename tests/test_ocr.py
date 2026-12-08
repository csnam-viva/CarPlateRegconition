import csv
import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image
from carplate.ocr_data import decode_ctc, load_manifest


def manifest(root, leak=False):
    rows = []
    for i, split in enumerate(['train', 'val']):
        path = root / f'{i}.jpg'
        Image.new('RGB', (160, 32), (i * 100, 30, 20)).save(path)
        rows.append([path.name, '11가', 'same' if leak else str(i), split])
    path = root / 'labels.csv'
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['image', 'plate_text', 'group', 'split'])
        writer.writerows(rows)
    return path


class OCRTests(unittest.TestCase):
    def test_ctc_repeated_digits_and_blank(self):
        ids = [1, 1, 0, 1, 2, 2, 0]
        scores = np.full((len(ids), 3), -10.0)
        scores[np.arange(len(ids)), ids] = 10
        self.assertEqual(decode_ctc(scores, ['1', '가']), '11가')

    def test_group_leak_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'split 누출'):
                load_manifest(manifest(Path(tmp), leak=True))

    @unittest.skipUnless(importlib.util.find_spec('torch'), 'torch optional dependency not installed')
    def test_cpu_train_save_load_predict(self):
        from carplate.ocr_train import train
        from carplate.ocr_predict import load_model, predict
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            history = train(manifest(root), root / 'model', epochs=1, batch_size=1, threads=1)
            self.assertTrue(np.isfinite(history[0]['train_loss']))
            model, chars = load_model(root / 'model' / 'best.pt')
            result = predict(model, chars, root / '1.jpg')
            self.assertEqual(result['scope'], 'plate_crop_only')
            self.assertIsInstance(result['plate_text'], str)
            self.assertTrue(set(result['plate_text']) <= set(chars))
