# 구현 현황 및 공통 명세 v0.1

## 상태

| 단계 | 상태 | 근거 또는 남은 작업 |
|---|---|---|
| 1 명세 | 기본 명세 구현, 하드웨어·지원 형식 확정 필요 | 본 문서 및 core.Result |
| 2 PC 입력 | JPEG 입력·저장 CLI 구현, GUI 및 카메라 코드 구현 | 실제 PC 카메라 시험 필요 |
| 2 MCU 환경 | 미착수 | 보드·ESP-IDF 확보 필요 |
| 3 공통 JPEG | 파일 생성·SHA256·결과 저장 구현 | 장치 수신·통신·디코딩 미구현 |
| 4 학습·변환 | 미착수 | 정답 데이터 및 학습 환경 필요 |
| 5~9 | 미착수 | 모델·실제 보드 검증 후 진행 |

## 데이터와 결과

- 입력: JPEG 폴더 비재귀 탐색, 확장자 대소문자 무시. EXIF 회전 후 RGB, 종횡비 유지 640×480, 검정 여백.
- 공통 시험: CLI --prepare로 한 번 생성한 Baseline JPEG의 같은 바이트를 모든 대상에 제공. 원본과 시험 파일 해시를 구분.
- 결과: core.Result 참조. status는 success/no_plate/uncertain/error/model_not_ready. 모델 없는 현재 상태를 no_plate나 success로 기록하지 않음.
- plate_box: [x, y, width, height], 정규화된 640×480 좌표. 현재 모델 미연결로 null.
- plate_text: UTF-8 문자열. 모델 미준비 시 빈 값.
- timings_ms: 현재 read/decode/normalize/input_total만 측정. 추론 시간을 0으로 꾸미지 않음.
- memory: 미측정은 빈 객체, 0 사용량으로 표시하지 않음.
- 정답 CSV 예정: image_id,plate_text. 위치 정답은 별도 데이터 명세 추가 예정.
- 카메라·영문 국가·보드·PSRAM 용량은 아직 확인되지 않았으므로 지원 보장하지 않음.

## 다음 구현 순서

1. 실제 PC에서 GUI·카메라 검증, 장치 사양 및 데이터 확보.
2. JPEG 전송 프로토콜과 ESP-IDF 입력 시험 펌웨어 구현.
3. 정답 데이터 검증·학습·변환, PC 실제 추론 연결.
4. MCU 모델 배포 및 실제 측정.

## 이번 실행의 검증 결과

- Cloud Linux, Python 3.12 가상환경에서 패키지 설치 성공.
- JPEG 일괄 처리·손상 파일·정규화·해시 검증 및 EXIF 회전 시험 2건 통과.
- Qt offscreen 모드에서 JPEG 표시, 모델 미준비 표시, 창 종료 확인.
- 실제 화면 및 Windows, 내장 카메라, ESP 보드에서의 동작은 미검증.
- 모델·딥러닝 학습·추론 정확도는 아직 검증하지 않음.

## 2차 구현

- JPEG HTTP 전송·SHA256 검증·응답 ID/대상/상태 검사·JSON 저장 추가.
- 로컬 호스트 수신 시험기 추가. ESP 실행·성능 에뮬레이터가 아니며 결과는 host_emulator로 표시.
- 통신 규격: jpeg-protocol.md. 640×480 Baseline JPEG, 1MiB 한도.
- 단위·로컬 HTTP 통합 시험 총 5건 통과.
- 실제 ESP 전송·디코딩, 보드별 펌웨어, OCR 모델·학습은 여전히 미구현.

## 3차 구현: OCR 학습 기반

- CSV 정답 검증, 차량 group/이미지 해시 기반 split 누출 검사, CTC 디코더 구현.
- PyTorch 소형 CNN+CTC CPU 학습, best.pt/history.json 저장, 번호판 영역 추론 구현.
- 자세한 실행 방법: ../training/README.md.
- 자동 시험 8건 통과. 합성 이미지 1 epoch 학습·저장·재로딩·추론 확인. 실제 정확도를 입증하지 않음.
- 후속: 실제 데이터 확보, 전체 영상 검출기, 독립 test 평가, ONNX/INT8·MCU 변환, 앱 통합.
- 이전 절의 '학습 미구현'은 당시 상태이며 현재 학습 코드는 구현됨. 학습된 실사용 모델·변환 도구·ESP 펌웨어는 아직 없음.

## 계획 개정: 공개 학습 모델 우선

- 개정 전 코드 보관: archive/custom-training-2026-12-08, 기준 015c97c.
- 다음 구현 우선순위는 공개 가중치 조사·선정 → PC 전체 영상 검출/OCR → 앱 연결 → 기준 평가 → MCU 타당성이다.
- 기존 사용자 데이터 기반 신규 학습은 필수가 아니며 학습 도구는 선택적 보완용으로 유지한다.
- 공개 모델 통합·실제 전체 영상 인식·MCU 펌웨어는 여전히 미구현이다.

## 4차 구현: 공개 모델 PC 기준 파이프라인

- 공개 nano YOLO11 번호판 ONNX + EasyOCR ko/en 실제 가중치 로드·CPU 실행.
- 명시적 온라인 prepare와 로컬 전용 run 분리, 모델 SHA256 고정.
- 전체 640×480 입력 검출·OCR, 형식·점수 검사, JSON/검출 상자 이미지 저장.
- 앱 로컬 모델 로딩·현재 프레임 인식 연결, 작업 스레드 사용.
- 실제 예제에서 오독 발생, uncertain 반환. 정확도 확보 완료 아님.
- 자동 시험 11건 및 Qt offscreen mock/실제 모델 작업 스레드 표시 검증. 실제 Windows·카메라·MCU는 미검증.
- 상세 후보·라이선스·실행·실패 사례: pretrained.md.

## Windows 모델 목록 경로 수정

manifest 키를 as_posix로 저장하고 기존 역슬래시 키도 정규화해 조회하도록 수정. 파일 무결성 검사는 유지. Windows 형태 목록 호환 및 실제 파일 손상 거부 회귀 시험 추가.

## C# .NET 별도 브랜치

feature/csharp-dotnet에서 Windows Forms .NET 10 앱 추가. 기존 Python 공개 모델을 상주 로컬 JSON Lines 브리지로 연결. 사진·카메라·모델 선택, 인식, 검출 상자·번호판 확대, 결과 JSON 저장 구현. 순수 .NET 추론은 아님.
.NET Windows 대상 Release 빌드 경고/오류 0. Python 시험 14건 및 실제 모델 브리지 응답 확인. Windows UI·카메라 실기 검증은 남아 있음. 사용법: ../dotnet/README.md.

## 카메라 동작 점검·보완 (feature/csharp-dotnet)

프리뷰 갱신 중 버튼 비활성화·사용자 작업 폐기를 수정. 모델 상태·자동 카메라 인식·입력 JPEG 저장 추가. OCR 최대 4회 확대/대비/회전 재시도와 diagnostics 기록. 시험 17건 및 .NET Windows 빌드 통과. 사용자 첨부 화면 원본에 대한 추론 재현은 미실시.

## C# 순차 실행·결과 이력 UI

입력 JPEG 폴더/카메라 선택과 시작·정지 구현. JPEG 정렬 순차 실행, 오류 행 보존, 카메라 반복, 실행 중 정지 요청은 현재 항목 뒤 적용. 원본/검출 영상 분할, 목록 선택 재표시, 실행별 디스크 스냅샷·JSON 저장과 CSV/선택 JSON 내보내기 추가. 선택 정답 CSV 기반 일치율, 원시 점수·단계별/전체/왕복 시간·P95와 처리량 표시. 정답 없으면 정확도 미계산. 상세 동작 및 제한은 dotnet/README.md 참조.

## 사용자 폴더 설정 유지

프로젝트·로컬 모델·사진 폴더를 LocalAppData/CarPlateRecognition/folders.json에 즉시 저장하고 Shown에서 복원. 로컬 프로젝트/모델 자동 준비, 카메라·인식은 시작 버튼 대기. 누락 경로·손상 설정 안내 및 재선택 지원. 정지 상태 프로젝트 변경 시 백엔드 재시작. .NET 빌드 및 설정/이력 13항목 검증 통과.
