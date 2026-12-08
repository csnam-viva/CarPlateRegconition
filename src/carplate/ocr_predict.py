"""Plate crop only. Full-frame detection is not implemented."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import torch
from PIL import Image

from .ocr_data import WIDTH, HEIGHT, decode_ctc, prepare_crop
from .ocr_train import PlateCNN


def load_model(path):
    payload = torch.load(path, map_location='cpu', weights_only=True)
    if payload.get('format') != 'carplate-cnn-ctc-v1' or payload.get('width') != WIDTH or payload.get('height') != HEIGHT:
        raise ValueError('지원하지 않는 OCR 체크포인트')
    chars = payload['chars']
    if not chars or len(set(chars)) != len(chars) or any(not isinstance(c, str) or len(c) != 1 for c in chars):
        raise ValueError('문자 집합 오류')
    model = PlateCNN(len(chars) + 1)
    model.load_state_dict(payload['state_dict'])
    model.eval()
    return model, chars


def predict(model, chars, path):
    start = perf_counter()
    with Image.open(path) as image:
        tensor = torch.from_numpy(prepare_crop(image)).unsqueeze(0)
    preprocess = (perf_counter() - start) * 1000
    start = perf_counter()
    with torch.no_grad():
        scores = model(tensor)[:, 0].numpy()
    elapsed = (perf_counter() - start) * 1000
    text = decode_ctc(scores, chars)
    return {'source': str(path), 'scope': 'plate_crop_only', 'plate_text': text,
            'status': 'unverified_prediction', 'timings_ms': {'preprocess': preprocess, 'ocr': elapsed}}


def main():
    parser = argparse.ArgumentParser(description='번호판 영역 이미지 OCR — 전체 차량 영상 검출 아님')
    parser.add_argument('model', type=Path)
    parser.add_argument('image', type=Path)
    parser.add_argument('--output', type=Path, default=Path('outputs/ocr-prediction.json'))
    args = parser.parse_args()
    model, chars = load_model(args.model)
    result = predict(model, chars, args.image)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
