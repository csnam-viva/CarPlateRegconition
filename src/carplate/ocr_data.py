"""Plate-crop training manifest validation and shared OCR preprocessing."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import unicodedata

import numpy as np
from PIL import Image, ImageOps

WIDTH, HEIGHT, STEPS = 160, 32, 40


def prepare_crop(image):
    image = ImageOps.exif_transpose(image).convert('L')
    image.thumbnail((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    canvas = Image.new('L', (WIDTH, HEIGHT), 0)
    canvas.paste(image, (0, (HEIGHT - image.height) // 2))
    return np.asarray(canvas, dtype=np.float32)[None, :, :] / 255.0


def load_manifest(path):
    path = Path(path)
    rows, groups, hashes, paths = [], {}, {}, set()
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not {'image', 'plate_text', 'group', 'split'} <= set(reader.fieldnames or []):
            raise ValueError('CSV 필수 열: image,plate_text,group,split')
        for line, row in enumerate(reader, 2):
            text = unicodedata.normalize('NFC', row['plate_text'].strip())
            group, split = row['group'].strip(), row['split'].strip()
            if not text or any(c.isspace() or unicodedata.category(c).startswith('C') for c in text):
                raise ValueError(f'{line}행: 빈 정답·공백·제어문자는 허용하지 않습니다')
            required = len(text) + sum(a == b for a, b in zip(text, text[1:]))
            if required > STEPS:
                raise ValueError(f'{line}행: CTC 출력 길이 초과')
            if not group or split not in {'train', 'val', 'test'}:
                raise ValueError(f'{line}행: group 및 split(train/val/test) 확인')
            image = (path.parent / row['image']).resolve()
            if image in paths:
                raise ValueError(f'{line}행: 중복 이미지 경로')
            paths.add(image)
            digest = sha256(image.read_bytes()).hexdigest()
            if group in groups and groups[group] != split:
                raise ValueError(f'{line}행: 동일 차량 group의 split 누출')
            if digest in hashes and hashes[digest] != split:
                raise ValueError(f'{line}행: 동일 이미지의 split 누출')
            groups[group], hashes[digest] = split, split
            with Image.open(image) as sample:
                sample.load()
                if min(sample.size) < 2:
                    raise ValueError(f'{line}행: 이미지 크기 오류')
            rows.append({'image': str(image), 'plate_text': text, 'group': group, 'split': split})
    if not rows or not any(r['split'] == 'train' for r in rows) or not any(r['split'] == 'val' for r in rows):
        raise ValueError('train과 val 데이터가 각각 필요합니다')
    chars = sorted(set(''.join(r['plate_text'] for r in rows if r['split'] == 'train')))
    for row in rows:
        if set(row['plate_text']) - set(chars):
            raise ValueError('검증/시험 정답에 학습 문자 집합에 없는 문자가 있습니다')
    return rows, chars


def decode_ctc(logits, chars):
    values = np.asarray(logits)
    if values.ndim != 2 or values.shape[1] != len(chars) + 1 or not np.isfinite(values).all():
        raise ValueError('CTC 점수는 유한한 [시간, 문자수+blank] 배열이어야 합니다')
    previous, output = -1, []
    for index in values.argmax(axis=1):
        if index and index != previous:
            output.append(chars[index - 1])
        previous = index
    return ''.join(output)


def main():
    parser = argparse.ArgumentParser(description='번호판 영역 OCR 데이터 검증 (전체 차량 사진 아님)')
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    try:
        rows, chars = load_manifest(args.manifest)
    except (ValueError, OSError) as exc:
        parser.exit(2, f'데이터 오류: {exc}\n')
    print(json.dumps({'counts': {s: sum(r['split'] == s for r in rows) for s in ['train', 'val', 'test']}, 'characters': chars}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
