from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

import numpy as np
from PIL import Image
from carplate.pretrained import Pipeline, postprocess


class PretrainedTests(unittest.TestCase):
    def test_letterbox_coordinates_and_nms(self):
        # Original [100,100,300,150], letterbox top padding 80.
        output = np.array([[[200, 201, 20], [205, 205, 90], [200, 200, 10], [50, 50, 10], [.9, .8, .1]]])
        boxes = postprocess(output, 1, (0, 80), (640, 480))
        self.assertEqual(len(boxes), 1)
        np.testing.assert_allclose(boxes[0][:4], [100, 100, 300, 150])

    def test_unexpected_model_output_rejected(self):
        with self.assertRaises(ValueError):
            postprocess(np.zeros((1, 6, 10)), 1, (0, 80), (640, 480))

    def test_success_requires_text_format_and_score(self):
        pipeline = Pipeline.__new__(Pipeline)
        pipeline.session = SimpleNamespace(run=lambda *args: [np.array([[[200], [205], [200], [50], [.9]]])])
        pipeline.input_name = 'images'
        pipeline.model_version = 'test-only'
        pipeline.detector_threshold, pipeline.ocr_threshold = .25, .3
        pipeline.reader = SimpleNamespace(recognize=lambda *a, **k: [(None, '123가 4567', .8)])
        result = pipeline.recognize(Image.new('RGB', (640, 480)))
        self.assertEqual(result.plate_text, '123가4567')
        self.assertEqual(result.status, 'success')
        pipeline.reader = SimpleNamespace(recognize=lambda *a, **k: [(None, '123가4567', .01)])
        self.assertEqual(pipeline.recognize(Image.new('RGB', (640, 480))).status, 'uncertain')
        pipeline.session = SimpleNamespace(run=lambda *args: [np.zeros((1, 5, 1))])
        self.assertEqual(pipeline.recognize(Image.new('RGB', (640, 480))).status, 'no_plate')


class ManifestTests(unittest.TestCase):
    def fixture(self, folder, windows=False):
        from hashlib import sha256
        import json
        (folder / 'easyocr').mkdir()
        (folder / 'plate.onnx').write_bytes(b'detector')
        (folder / 'easyocr/korean_g2.pth').write_bytes(b'ocr')
        expected = {'plate.onnx': sha256(b'detector').hexdigest(), 'easyocr/korean_g2.pth': sha256(b'ocr').hexdigest()}
        files = {key.replace('/', chr(92)) if windows else key: value for key, value in expected.items()}
        (folder / 'manifest.json').write_text(json.dumps({'files': files}))
        return expected

    def test_windows_legacy_manifest_loads(self):
        from unittest.mock import patch
        from carplate.pretrained import validate_manifest
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            expected = self.fixture(folder, windows=True)
            with patch('carplate.pretrained.EXPECTED_HASHES', expected):
                self.assertEqual(validate_manifest(folder)['files'], expected)

    def test_content_corruption_still_rejected(self):
        from unittest.mock import patch
        from carplate.pretrained import validate_manifest
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            expected = self.fixture(folder, windows=True)
            (folder / 'easyocr/korean_g2.pth').write_bytes(b'corrupted')
            with patch('carplate.pretrained.EXPECTED_HASHES', expected):
                with self.assertRaisesRegex(ValueError, '모델 파일 SHA256 불일치'):
                    validate_manifest(folder)


class OCRRetryTests(unittest.TestCase):
    def test_enhanced_retry_can_recover_without_rewriting_text(self):
        from carplate.pretrained import read_plate
        outputs = iter([[(None, '55?1601', .1)], [(None, '55구1601', .8)]])
        reader = SimpleNamespace(recognize=lambda *args, **kwargs: next(outputs))
        selected, attempts = read_plate(reader, Image.new('L', (120, 30)), .3)
        self.assertEqual(selected['text'], '55구1601')
        self.assertEqual(selected['variant'], 'contrast_rotate_0')
        self.assertEqual(len(attempts), 2)

    def test_retries_bounded_and_bad_text_not_fabricated(self):
        from carplate.pretrained import read_plate
        reader = SimpleNamespace(recognize=lambda *args, **kwargs: [(None, '?', .1)])
        selected, attempts = read_plate(reader, Image.new('L', (120, 30)), .3)
        self.assertEqual(len(attempts), 4)
        self.assertEqual(selected['text'], '')
        self.assertEqual(selected['raw_text'], '?')
        self.assertFalse(selected['format_valid'])

    def test_edge_brackets_removed_raw_preserved(self):
        from carplate.pretrained import read_plate
        reader = SimpleNamespace(recognize=lambda *args, **kwargs: [(None, '[01가3372]', .8)])
        selected, attempts = read_plate(reader, Image.new('L', (120, 30)), .3)
        self.assertEqual(selected['text'], '01가3372')
        self.assertEqual(selected['raw_text'], '[01가3372]')
        self.assertTrue(selected['format_valid'])
        self.assertEqual(len(attempts), 1)

    def test_internal_symbols_not_silently_repaired(self):
        from carplate.pretrained import read_plate
        reader = SimpleNamespace(recognize=lambda *args, **kwargs: [(None, '01가[3372', .8)])
        selected, _ = read_plate(reader, Image.new('L', (120, 30)), .3)
        self.assertEqual(selected['text'], '01가[3372')
        self.assertFalse(selected['format_valid'])
