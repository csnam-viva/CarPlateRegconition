# JPEG 시험 통신 v1

장치 자체 처리용 HTTP 규격. 현재 PC 클라이언트와 호스트 시험기만 구현됐으며 ESP 수신 펌웨어는 미구현입니다.

## 요청

POST /v1/jpeg, Content-Type: image/jpeg, Content-Length 필수.
X-Image-SHA256 및 X-Request-ID는 전송 JPEG의 SHA256 소문자 16진수 문자열.
본문은 JPEG 원본 바이트. 최대 1MiB, 640×480 Baseline JPEG, EXIF 회전이 없거나 1이어야 합니다.
제한은 초기 프로토콜 값이며 실제 보드 메모리 수용을 보장하지 않습니다.

## 응답

UTF-8 JSON, 최대 64KiB. core.Result 필드 및 input_sha256 포함.
target은 esp32_cam / esp32_s3 / host_emulator. 모델 미준비는 model_not_ready, plate_text는 빈 문자열.
미측정 시간·메모리는 생략 또는 빈 객체. 타임아웃 기본 30초, 파일별 오류를 기록하고 다음 파일로 진행.
호스트 시험기는 emulated=true를 추가하고 ESP 성능 비교 자료로 사용하지 않습니다.

현재 구현은 일괄 전송 JSON 저장용이며 앱 통합·실제 MCU 처리·CSV 비교는 후속 단계입니다.
HTTP는 신뢰하는 로컬 시험망에서만 사용합니다. 시험기는 127.0.0.1에만 바인딩합니다.
리다이렉트는 거부합니다. 전송은 순차적이며 전체 왕복 시간과 수신측 처리 시간을 분리합니다.

## 보드 없이 실행

프로젝트 폴더에서 의존성 설치 후 두 PowerShell 창을 사용합니다.

창 1:

```powershell
.\.venv\Scripts\python.exe -m carplate.emulator --port 3001
```

창 2:

```powershell
.\.venv\Scripts\carplate.exe C:\plate_images --output outputs --prepare
.\.venv\Scripts\python.exe -m carplate.device http://127.0.0.1:3001 outputs/jpeg --output outputs/host-results.json
```

창 1에서 Ctrl+C로 종료합니다. 실제 보드가 이 규격을 구현한 뒤 주소를 장치 IP로 교체합니다.
결과의 roundtrip_ms는 호스트 검증·통신 포함 왕복 시간입니다. 네트워크 전송 시간만을 뜻하지 않습니다.
