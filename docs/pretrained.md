# 공개 학습 모델 PC 실행

사용자가 학습·라벨링하지 않고 공개 가중치로 전체 640×480 사진의 번호판 검출과 한국어 OCR을 실행합니다. CPU 전용이며 모델 준비 후 추론은 로컬에서 수행합니다. 한국 번호판 정확도가 확보된 제품 단계는 아닙니다.

## 후보 검토와 선정

| 후보 | 조사 결과 | 이번 처리 |
|---|---|---|
| keremberke/yolov8n-license-plate-detection | 이번 조회에서 401 응답, 가중치 접근 확인 불가 | 제외 |
| morsetechlab/yolov11-license-plate-detection | 공개 nano ONNX와 AGPL-3.0 모델 카드 확인 | PC 검출 기준 모델로 연결 |
| EasyOCR 1.7.2 | 한국어 ko+영어 en, korean_g2 공개 가중치, CPU 실행 가능 | OCR 기준 모델로 연결 |
| PaddleOCR 한국어 모델 | 기존 후보이며 이번 차수에서는 설치·실행 비교하지 않음 | 후속 정확도 비교 후보 |
| 한국 전용 ALPR 프로젝트 | GitHub 예제는 확인, 가중치·라이선스·재현성 종합 검증 미완료 | 확정 채택 안 함 |

검출 출처: https://huggingface.co/morsetechlab/yolov11-license-plate-detection
고정 revision: 251a30d7daedca065f56e04b0af04052c907c68f
가중치: license-plate-finetune-v1n.onnx, 10,481,682바이트.
SHA256: 693133a1db97a3ba1e90068986f80afb72c3fcddb681e57181a89a9a3dc351d6

OCR 출처: https://github.com/JaidedAI/EasyOCR (Apache-2.0 저장소)
가중치: https://github.com/JaidedAI/EasyOCR/releases/download/v1.3/korean_g2.zip
korean_g2.pth SHA256: ecdead53c909748aad74bc2f2beeab3e3ad751134db6335e97ea19f879ca407e
학습 데이터·모델 이용 조건은 upstream 설명도 확인해야 합니다. 검출 모델의 AGPL 조건을 Apache 라이선스로 바꿔 해석하지 않습니다. 가중치는 Git에 포함하지 않습니다.

검출 모델 카드에는 원본 데이터의 학습/시험 중복, 공개 성능 과대평가 가능성, 비라틴 번호판 미보장이 명시돼 있습니다. 공개 수치를 한국 번호판 목표 정확도로 사용하지 않습니다.

## Windows 설치

프로젝트 폴더의 PowerShell:

```powershell
git pull
.\.venv\Scripts\python.exe -m pip install -e ".[app,pretrained]"
```

학습용 train extra는 필요하지 않습니다. OCR 추론 의존성으로 torch/torchvision이 설치됩니다. 실제 검증은 Cloud Linux에서 수행했으며 Windows는 별도 확인이 필요합니다.

## 최초 1회 모델 준비 (인터넷 필요)

```powershell
.\.venv\Scripts\python.exe -m carplate.pretrained prepare --models models/pretrained
```

약 10MB 검출 모델 및 한국어 OCR 가중치가 다운로드됩니다. 모델 폴더에 plate.onnx, easyocr/korean_g2.pth, manifest.json이 생성됩니다. 고정 SHA256과 런타임 로딩을 검사합니다. 원격 코드 실행이나 클라우드 OCR을 사용하지 않습니다.

## JPEG 폴더 인식 (로컬 모델)

```powershell
.\.venv\Scripts\python.exe -m carplate.pretrained run "D:\plate_images" --models models/pretrained --output outputs/pretrained
```

출력:

- outputs/pretrained/results.json: 이미지별 문자열·위치·상태·시간·모델 식별자.
- outputs/pretrained/원본파일명.preview.jpg: 검출 상자를 그린 640×480 이미지.
- 같은 출력 폴더를 재사용하면 결과를 덮어씁니다.

모델 로딩은 시작 시 1회이며 recognition_total에는 포함하지 않습니다. 첫 실행 워밍업을 포함한 단일 시간은 성능 보장값이 아닙니다. 메모리는 아직 측정하지 않습니다.

## 앱 실행

```powershell
.\.venv\Scripts\python.exe -m carplate.app
```

1. 로컬 모델 폴더 → 준비한 models/pretrained 폴더 선택.
2. JPEG 폴더 선택 또는 내장 카메라 시작.
3. 현재 영상 인식 클릭.
4. 추출 문자열·상태·검출 상자·시간 확인.

모델 로딩과 인식은 작업 스레드에서 실행합니다. 카메라 인식은 현재 프레임을 정지해 한 번 수행합니다. 연속 자동 추론·앱 내 결과 내보내기·번호판 확대 화면은 후속입니다. 결과 저장은 위 폴더 CLI를 사용합니다. 장시간 작업 중 창을 닫으면 종료를 보류합니다.

## 상태 해석

- no_plate: 검출 임계값 이상의 번호판 후보 없음.
- uncertain: 후보는 있지만 빈 OCR, 낮은 점수 또는 현행 국내 형식 검사 미통과.
- success: 현재 국내 일반 형식(숫자 2~3자리+한글 1자+숫자 4자리)과 점수 기준 통과. 실제 정답 확인을 의미하지 않음.
- error: 파일 처리·추론 오류.

영문 문자열은 출력할 수 있지만 국가별 검증 규칙이 없어 uncertain으로 유지합니다. 구형·두 줄 번호판은 아직 별도 처리하지 않습니다. 원근 보정은 아직 구현하지 않았습니다. 최고 검출 점수의 번호판 1개만 읽습니다.

## 실제 실행 확인 (2026-12-08)

Cloud Linux/Python 3.12, ONNX Runtime CPU 1.32.0, EasyOCR 1.7.2, PyTorch 2.15.0+cpu에서 실제 가중치 로딩 및 실행.

- fast-alpr 공개 assets/test_image.png: 번호판 후보 검출, 한국어 모델로 영문 오독, uncertain 반환. 첫 측정 약 246ms는 이 Cloud 실행 사례이며 일반 성능값이 아님.
- GilhanPark/Korean_license_plate_recognition의 images/3.jpg: 설명용 번호판 그림을 포함한 이미지, 후보 검출 후 `7123가4568]` 예측으로 형식 검사 실패·uncertain. 실제 차량 사진 정확도 검증이 아님.
- 해당 저장소 images/license_plate_3.jpg: 후보 검출 후 OCR 오독·uncertain.
- 자동 시험 11건: 좌표/NMS·형식/점수 처리·기존 입력/통신/학습 시험.
- GUI offscreen 시험: mock 결과·검출 상자 표시 및 실제 공개 모델의 작업 스레드 인식 결과 표시 확인. 실제 Windows 화면·카메라는 미검증.

시험 이미지는 로컬 outputs/public-samples에만 받았으며 저장소에 재배포하지 않습니다. 정량 정확도는 독립 실제 사진과 정답을 확보한 뒤 평가해야 합니다.

## 후속 작업

한국 번호판용 공개 가중치 및 PaddleOCR 기준 비교, 영문 국가 규칙, 원근 보정, 독립 평가, 앱 일괄/실시간 처리, MCU 변환·펌웨어. 현 PC 파이프라인을 ESP에서 실행할 수 있다고 간주하지 않습니다.

## Windows prepare의 SHA256 오류 수정

초기 버전은 manifest.json에 Windows 경로를 역슬래시로 기록하고 슬래시 경로로 조회해 정상 OCR 파일도 SHA256 불일치로 표시했습니다. 새 버전은 POSIX 경로로 기록하며 기존 Windows 목록도 호환합니다. 실제 파일 SHA256 검사는 유지합니다.

```powershell
git pull
.\.venv\Scripts\python.exe -m carplate.pretrained prepare
```

기존 정상 가중치는 재사용하므로 폴더를 삭제할 필요가 없습니다. 상단의 PyTorch 양자화 deprecated UserWarning은 이 오류의 원인이 아닙니다. 수정 후에도 '모델 파일 SHA256 불일치'와 expected/actual 값이 나오면 실제 파일 검사 실패이므로 해당 오류 전문을 확인해야 합니다.

## 카메라용 OCR 재시도 보완

원본 OCR이 형식/점수 기준을 통과하지 못하면 확대·대비 조정, ±12도 회전을 재시도합니다. 최대 4회이며 CPU 시간이 증가합니다. diagnostics에서 원문 후보와 선택 과정을 확인할 수 있습니다. 실제 카메라 정확도 향상은 사용자 원본 프레임으로 검증해야 합니다. 후보 변형 추가는 정답을 보장하지 않습니다.
