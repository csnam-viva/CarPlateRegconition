"""Persistent JSON-lines bridge for the .NET desktop. All inference stays local."""
import base64
from contextlib import redirect_stdout
from io import BytesIO
import json
from pathlib import Path
import sys
import traceback
from time import perf_counter

from PIL import Image
from .core import load_jpeg, normalize


def encoded(image):
    stream = BytesIO()
    image.save(stream, 'JPEG', quality=95)
    return base64.b64encode(stream.getvalue()).decode('ascii')


class Backend:
    def __init__(self):
        self.pipeline = None
        self.image = None
        self.source = ''
        self.capture = None
        self.input_timings = {}

    def handle(self, request):
        command = request['command']
        if command == 'load_model':
            from .pretrained import Pipeline
            self.pipeline = Pipeline(Path(request['path']))
            return {'message': 'CPU 로컬 모델 준비 완료'}
        if command == 'image':
            # Clear old state even when the new file fails to decode.
            self.image = None
            self.input_timings = {}
            self.image, _, timings = load_jpeg(Path(request['path']))
            self.input_timings = {'input_' + name: value for name, value in timings.items()}
            self.input_timings['input_total'] = sum(timings.values())
            self.source = request['path']
            return {'image': encoded(self.image), 'input_timings_ms': self.input_timings, 'message': '사진 준비 완료'}
        if command == 'save_frame':
            if self.image is None:
                raise ValueError('저장할 입력 영상이 없습니다')
            path = Path(request['path'])
            self.image.save(path, 'JPEG', quality=98)
            return {'message': '640×480 입력 저장 완료', 'path': str(path)}
        if command == 'recognize':
            if self.pipeline is None or self.image is None:
                raise ValueError('모델과 입력 영상을 먼저 선택하세요')
            result = self.pipeline.recognize(self.image, self.source)
            result.timings_ms.update(self.input_timings)
            payload = {'result': result.to_dict(), 'image': encoded(self.image)}
            if result.plate_box:
                x, y, w, h = result.plate_box
                payload['crop'] = encoded(self.image.crop((x, y, x+w, y+h)))
            return payload
        if command == 'camera_open':
            import cv2
            self.close_camera()
            capture = cv2.VideoCapture(int(request.get('index', 0)))
            if not capture.isOpened():
                capture.release()
                raise ValueError('카메라를 열 수 없습니다. Windows 카메라 권한을 확인하세요')
            self.capture = capture
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            return {'message': '카메라 시작'}
        if command == 'camera_frame':
            import cv2
            if self.capture is None:
                raise ValueError('카메라 미시작')
            start = perf_counter()
            ok, frame = self.capture.read()
            if not ok:
                raise ValueError('카메라 프레임 읽기 실패')
            self.image = normalize(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
            self.source = 'camera'
            self.input_timings = {'input_total': (perf_counter() - start) * 1000}
            return {'image': encoded(self.image), 'input_timings_ms': self.input_timings}
        if command == 'camera_close':
            self.close_camera()
            return {'message': '카메라 중지'}
        raise ValueError(f'알 수 없는 명령: {command}')

    def close_camera(self):
        if self.capture is not None:
            self.capture.release()
            self.capture = None


def main():
    backend = Backend()
    # Keep stdout strictly JSON. Library progress and warnings go to stderr.
    try:
        for line in sys.stdin:
            try:
                with redirect_stdout(sys.stderr):
                    response = {'ok': True, **backend.handle(json.loads(line))}
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                response = {'ok': False, 'error': str(exc)}
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + '\n')
            sys.stdout.flush()
    finally:
        backend.close_camera()


if __name__ == '__main__':
    main()
