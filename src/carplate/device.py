"""HTTP JPEG benchmark transport. No remote OCR fallback."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from time import perf_counter
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit

from PIL import Image

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


MAX_JPEG = 1024 * 1024
MAX_RESPONSE = 64 * 1024


def validate_jpeg(data):
    if not data or len(data) > MAX_JPEG:
        raise ValueError('JPEG 크기는 1~1048576바이트여야 합니다')
    with Image.open(BytesIO(data)) as image:
        if image.format != 'JPEG' or image.size != (640, 480):
            raise ValueError('640×480 JPEG만 허용합니다. carplate --prepare를 사용하세요')
        if image.info.get('progressive') or image.info.get('progression'):
            raise ValueError('Progressive JPEG는 지원하지 않습니다')
        if image.getexif().get(274, 1) != 1:
            raise ValueError('EXIF 회전은 먼저 적용해야 합니다')
        image.load()


def send_jpeg(endpoint, path, timeout=30):
    url = urlsplit(endpoint)
    if url.scheme != 'http' or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError('장치 주소는 http://호스트:포트 형식이어야 합니다')
    data = path.read_bytes()
    validate_jpeg(data)
    digest = sha256(data).hexdigest()
    request_id = digest  # ASCII, deterministic ID shared across targets.
    request = Request(endpoint.rstrip('/') + '/v1/jpeg', data=data, method='POST', headers={
        'Content-Type': 'image/jpeg', 'X-Image-SHA256': digest, 'X-Request-ID': request_id})
    start = perf_counter()
    with build_opener(NoRedirect).open(request, timeout=timeout) as response:
        if response.geturl() != request.full_url:
            raise ValueError('장치 응답 리다이렉트는 허용하지 않습니다')
        raw = response.read(MAX_RESPONSE + 1)
    elapsed = (perf_counter() - start) * 1000
    if len(raw) > MAX_RESPONSE:
        raise ValueError('응답 크기 초과')
    result = json.loads(raw)
    if result.get('request_id') != request_id or result.get('input_sha256') != digest:
        raise ValueError('응답 이미지 식별자 또는 SHA256 불일치')
    if result.get('target') not in {'esp32_cam', 'esp32_s3', 'host_emulator'}:
        raise ValueError('응답 대상이 올바르지 않습니다')
    if result.get('status') not in {'success', 'no_plate', 'uncertain', 'error', 'model_not_ready'}:
        raise ValueError('응답 상태가 올바르지 않습니다')
    if not isinstance(result.get('plate_text'), str):
        raise ValueError('plate_text 누락 또는 형식 오류')
    return {'source': str(path), 'roundtrip_ms': elapsed, 'device': result}


def main():
    parser = argparse.ArgumentParser(description='동일 JPEG 장치 전송 (장치 자체 추론 전용)')
    parser.add_argument('endpoint', help='예: http://192.168.0.20:3001')
    parser.add_argument('folder', type=Path)
    parser.add_argument('--output', type=Path, default=Path('outputs/device-results.json'))
    parser.add_argument('--timeout', type=float, default=30)
    args = parser.parse_args()
    from .core import jpeg_files
    records = []
    for path in jpeg_files(args.folder):
        try:
            record = send_jpeg(args.endpoint, path, args.timeout)
        except Exception as exc:
            record = {'source': str(path), 'transport_status': 'error', 'error': str(exc)}
        records.append(record)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{len(records)}건 저장: {args.output}')


if __name__ == '__main__':
    main()
