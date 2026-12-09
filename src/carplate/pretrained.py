"""Local CPU plate detector + Korean/English OCR; downloads are explicit."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import re
from time import perf_counter
from urllib.request import urlopen

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from .core import Result, inspect, jpeg_files

REPO = 'morsetechlab/yolov11-license-plate-detection'
REVISION = '251a30d7daedca065f56e04b0af04052c907c68f'
EXPECTED_HASHES = {
    'plate.onnx': '693133a1db97a3ba1e90068986f80afb72c3fcddb681e57181a89a9a3dc351d6',
    'easyocr/korean_g2.pth': 'ecdead53c909748aad74bc2f2beeab3e3ad751134db6335e97ea19f879ca407e',
}
URL = f'https://huggingface.co/{REPO}/resolve/{REVISION}/license-plate-finetune-v1n.onnx'


def file_hash(path):
    digest = sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()



def validate_manifest(folder):
    """Accept legacy Windows separators, without relaxing content verification."""
    folder = Path(folder)
    path = folder / 'manifest.json'
    if not path.exists():
        raise ValueError('모델 미준비: python -m carplate.pretrained prepare 실행 필요')
    manifest = json.loads(path.read_text(encoding='utf-8'))
    normalized = {}
    for name, digest in manifest.get('files', {}).items():
        key = name.replace(chr(92), '/')
        if key in normalized and normalized[key] != digest:
            raise ValueError(f'모델 목록의 중복 경로 해시 충돌: {key}')
        normalized[key] = digest
    for name, expected in EXPECTED_HASHES.items():
        if normalized.get(name) != expected:
            raise ValueError(f'모델 목록의 SHA256 누락/불일치: {name}. prepare를 다시 실행하세요')
        try:
            actual = file_hash(folder / name)
        except FileNotFoundError as exc:
            raise ValueError(f'모델 파일 없음: {name}. prepare를 다시 실행하세요') from exc
        if actual != expected:
            raise ValueError(f'모델 파일 SHA256 불일치: {name} (expected={expected}, actual={actual})')
    manifest['files'] = normalized
    return manifest


def prepare_models(folder):
    """Explicit online preparation. Never called during recognition."""
    import easyocr
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    detector = folder / 'plate.onnx'
    if not detector.exists():
        temporary = folder / 'plate.onnx.part'
        try:
            with urlopen(URL, timeout=60) as source, temporary.open('wb') as target:
                for chunk in iter(lambda: source.read(1024 * 1024), b''):
                    target.write(chunk)
            temporary.replace(detector)
        finally:
            temporary.unlink(missing_ok=True)
    easyocr.Reader(['ko', 'en'], gpu=False, detector=False, model_storage_directory=str(folder / 'easyocr'), user_network_directory=str(folder / 'user_network'),
                   download_enabled=True, verbose=False)
    files = [detector, folder / 'easyocr' / 'korean_g2.pth']
    for name, expected in EXPECTED_HASHES.items():
        if file_hash(folder / name) != expected:
            raise ValueError(f'공개 모델 고정 SHA256 불일치: {name}')
    manifest = {'schema': 1, 'detector_source': URL, 'detector_license': 'AGPL-3.0',
                'ocr_source': 'https://github.com/JaidedAI/EasyOCR', 'ocr_version': version('easyocr'),
                'ocr_license': 'Apache-2.0 (repository; see upstream model provenance)',
                'files': {p.relative_to(folder).as_posix(): file_hash(p) for p in files}}
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    # Validate model/session and local-only OCR load before reporting ready.
    return Pipeline(folder)


def postprocess(output, scale, offset, size, threshold=0.25, iou_threshold=0.45):
    """Decode one-class Ultralytics raw [1,5,N] xywh+score output."""
    output = np.asarray(output)
    if output.ndim != 3 or output.shape[0] != 1 or output.shape[1] != 5:
        raise ValueError(f'지원하지 않는 검출 출력: {output.shape}, [1,5,N] 필요')
    rows = output[0].T
    rows = rows[np.isfinite(rows).all(axis=1) & (rows[:, 4] >= threshold)]
    boxes = []
    for x, y, w, h, score in rows:
        x1 = max(0, min(size[0], (float(x) - float(w) / 2 - offset[0]) / scale))
        y1 = max(0, min(size[1], (float(y) - float(h) / 2 - offset[1]) / scale))
        x2 = max(0, min(size[0], (float(x) + float(w) / 2 - offset[0]) / scale))
        y2 = max(0, min(size[1], (float(y) + float(h) / 2 - offset[1]) / scale))
        if x2 > x1 and y2 > y1:
            boxes.append([x1, y1, x2, y2, float(score)])
    boxes.sort(key=lambda b: b[4], reverse=True)
    kept = []
    for box in boxes:
        suppressed = False
        for old in kept:
            intersection = max(0, min(box[2], old[2]) - max(box[0], old[0])) * max(0, min(box[3], old[3]) - max(box[1], old[1]))
            area = (box[2]-box[0])*(box[3]-box[1]) + (old[2]-old[0])*(old[3]-old[1]) - intersection
            if intersection / max(area, 1e-9) > iou_threshold:
                suppressed = True
                break
        if not suppressed:
            kept.append(box)
    return kept


def read_plate(reader, crop, threshold):
    """Bounded retries; no digit substitutions or forced plate completion."""
    attempts = []

    def attempt(image, variant):
        readings = reader.recognize(np.asarray(image), detail=1, paragraph=False, decoder='greedy', workers=0)
        raw_text = ''.join(item[1] for item in readings)
        compact = re.sub(r'\s+', '', raw_text)
        # Strip only leading/trailing non-plate symbols, never repair internal characters.
        text = re.sub(r'^[^0-9A-Za-z가-힣]+|[^0-9A-Za-z가-힣]+$', '', compact)
        score = min((float(item[2]) for item in readings), default=0.0)
        valid = re.fullmatch(r'[0-9]{2,3}[가-힣][0-9]{4}', text) is not None
        record = {'variant': variant, 'raw_text': raw_text, 'text': text, 'score': score, 'format_valid': valid}
        attempts.append(record)
        return record

    gray = crop.convert('L')
    first = attempt(gray, 'original')
    if first['format_valid'] and first['score'] >= threshold:
        return first, attempts
    scale = min(4.0, 96 / max(gray.height, 1))
    enhanced = ImageOps.autocontrast(gray.resize((max(1, int(gray.width * scale)), max(1, int(gray.height * scale))), Image.Resampling.LANCZOS))
    # Opposite signs cover tilted phone displays. Keep all original crop content.
    for angle in (0, -12, 12):
        variant = enhanced if angle == 0 else enhanced.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
        candidate = attempt(variant, f'contrast_rotate_{angle}')
        if candidate['format_valid'] and candidate['score'] >= threshold:
            return candidate, attempts
    # Do not promote an extremely low-score shape match above credible raw text.
    return max(attempts, key=lambda a: (a['format_valid'] and a['score'] >= threshold, a['score'])), attempts


class Pipeline:
    def __init__(self, folder, detector_threshold=0.25, ocr_threshold=0.3):
        import easyocr
        import onnxruntime as ort
        folder = Path(folder)
        manifest = validate_manifest(folder)
        ort.disable_telemetry_events()
        import torch
        torch.set_num_threads(2)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(folder / 'plate.onnx'), sess_options=options, providers=['CPUExecutionProvider'])
        entry = self.session.get_inputs()[0]
        if len(entry.shape) != 4 or any(isinstance(actual, int) and actual != expected for actual, expected in zip(entry.shape, [1, 3, 640, 640])):
            raise ValueError(f'지원하지 않는 검출 입력: {entry.shape}')
        self.input_name = entry.name
        self.reader = easyocr.Reader(['ko', 'en'], gpu=False, detector=False,
                                     model_storage_directory=str(folder / 'easyocr'), user_network_directory=str(folder / 'user_network'), download_enabled=False, verbose=False)
        self.detector_threshold, self.ocr_threshold = detector_threshold, ocr_threshold
        self.model_version = manifest['files']['plate.onnx'][:12] + '/' + manifest['files']['easyocr/korean_g2.pth'][:12]

    def recognize(self, image, source='frame'):
        if image.size != (640, 480):
            raise ValueError('Pipeline 입력은 정규화된 640×480이어야 합니다')
        start = perf_counter()
        result = Result(request_id=str(source), source=str(source), status='no_plate')
        result.versions['model'] = self.model_version
        canvas = Image.new('RGB', (640, 640), (114, 114, 114))
        canvas.paste(image.convert('RGB'), (0, 80))
        tensor = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
        result.timings_ms['detector_preprocess'] = (perf_counter() - start) * 1000
        tick = perf_counter()
        raw = self.session.run(None, {self.input_name: tensor})[0]
        result.timings_ms['detector'] = (perf_counter() - tick) * 1000
        tick = perf_counter()
        boxes = postprocess(raw, 1, (0, 80), image.size, self.detector_threshold)
        result.timings_ms['detector_postprocess'] = (perf_counter() - tick) * 1000
        result.diagnostics['detected_candidates'] = len(boxes)
        if boxes:
            # Initial scope: highest-confidence major plate only.
            x1, y1, x2, y2, detection_score = boxes[0]
            x1, y1 = int(np.floor(x1)), int(np.floor(y1))
            x2, y2 = int(np.ceil(x2)), int(np.ceil(y2))
            result.plate_box = [x1, y1, x2-x1, y2-y1]
            tick = perf_counter()
            crop = image.crop((x1, y1, x2, y2))
            selected, attempts = read_plate(self.reader, crop, self.ocr_threshold)
            result.timings_ms['ocr'] = (perf_counter() - tick) * 1000
            result.plate_text, result.score = selected['text'], selected['score']
            result.diagnostics.update({'detector_score': detection_score, 'crop_size': list(crop.size),
                                       'ocr_attempts': attempts, 'selected_variant': selected['variant']})
            result.status = 'success' if selected['format_valid'] and selected['score'] >= self.ocr_threshold else 'uncertain'
        result.timings_ms['recognition_total'] = (perf_counter() - start) * 1000
        return result


def main():
    parser = argparse.ArgumentParser(description='공개 모델 CPU 전체 영상 번호판 인식 (학습 불필요)')
    sub = parser.add_subparsers(dest='command', required=True)
    prepare = sub.add_parser('prepare', help='최초 1회 온라인 모델 준비')
    prepare.add_argument('--models', type=Path, default=Path('models/pretrained'))
    run = sub.add_parser('run', help='로컬 모델만 사용하는 폴더 인식')
    run.add_argument('folder', type=Path)
    run.add_argument('--models', type=Path, default=Path('models/pretrained'))
    run.add_argument('--output', type=Path, default=Path('outputs/pretrained'))
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare_models(args.models)
        print(f'준비 완료: {args.models.resolve()}')
        return
    files = jpeg_files(args.folder)
    if args.output.resolve() == args.folder.resolve():
        parser.error('출력 폴더는 입력과 달라야 합니다')
    pipeline = Pipeline(args.models)
    args.output.mkdir(parents=True, exist_ok=True)
    records = []
    for path in files:
        image, metadata, result = inspect(path)
        if image is not None:
            try:
                inferred = pipeline.recognize(image, str(path))
                inferred.timings_ms.update(result.timings_ms)
                result = inferred
                preview = image.copy()
                if result.plate_box:
                    x, y, w, h = result.plate_box
                    ImageDraw.Draw(preview).rectangle((x, y, x+w, y+h), outline='red', width=3)
                preview.save(args.output / (path.name + '.preview.jpg'))
            except Exception as exc:
                result.status, result.error = 'error', str(exc)
        records.append({**result.to_dict(), 'input': metadata})
        print(path.name, result.status, result.plate_text, flush=True)
    (args.output / 'results.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
