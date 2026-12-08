"""Host-only transport fixture, NOT an ESP performance simulator."""
import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from time import perf_counter
import json

from .core import Result
from .device import MAX_JPEG, validate_jpeg


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def do_POST(self):
        if self.path != '/v1/jpeg':
            self.reply(404, {'error': 'unknown endpoint'})
            return
        try:
            if self.headers.get('Transfer-Encoding'):
                raise ValueError('chunked 입력 지원 안 함')
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= MAX_JPEG:
                raise ValueError('입력 크기 초과 또는 누락')
            if self.headers.get('Content-Type') != 'image/jpeg':
                raise ValueError('image/jpeg 필요')
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError('입력 잘림')
            digest = sha256(data).hexdigest()
            if digest != self.headers.get('X-Image-SHA256'):
                raise ValueError('SHA256 불일치')
            if self.headers.get('X-Request-ID') != digest:
                raise ValueError('request ID 불일치')
            start = perf_counter()
            validate_jpeg(data)
            result = Result(request_id=digest, source='http-jpeg', target='host_emulator')
            result.timings_ms['host_validate_decode'] = (perf_counter() - start) * 1000
            self.reply(200, {**result.to_dict(), 'input_sha256': digest, 'emulated': True})
        except (ValueError, OSError) as exc:
            self.reply(400, {'error': str(exc)})

    def reply(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description='호스트 JPEG 통신 시험기 — ESP 성능 측정 아님')
    parser.add_argument('--port', type=int, default=3001)
    args = parser.parse_args()
    with HTTPServer(('127.0.0.1', args.port), Handler) as server:
        print(f'호스트 시험기: http://127.0.0.1:{server.server_port} (OCR 미구현)', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
