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
