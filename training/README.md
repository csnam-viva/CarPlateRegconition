# CNN+CTC OCR 학습 및 CPU 추론

> 선택적 보완 학습 도구입니다. 공개 학습 모델 우선 적용이 현재 개발 방향이며 이 문서의 데이터 준비·학습은 일반 사용자의 필수 설치·실행 절차가 아닙니다.

## 현재 범위

잘라낸 번호판 영역을 입력하는 학습·추론 모듈입니다. 640×480 전체 차량 사진에서 번호판을 찾는 검출기는 아직 없고, 앱 및 ESP에는 연결되지 않았습니다. 실제 데이터로 학습된 모델도 포함하지 않습니다.

모델은 Conv/ReLU/MaxPool 및 높이 평균과 1×1 분류층으로 구성됩니다. 출력은 [시간 40, 배치, 문자수+blank]입니다. INT8 변환, ONNX 내보내기, TFLM/ESP-DL 실행은 후속 검증 대상입니다.

## 1. 설치 및 업데이트

```powershell
git pull
.\.venv\Scripts\python.exe -m pip install -e ".[train]"
```

PyTorch 설치 용량은 플랫폼에 따라 큽니다. GPU 없이 CPU로 학습·추론합니다. 실행 모듈에서 인터넷 OCR을 호출하지 않습니다.

## 2. 데이터 준비

번호판 영역을 직접 잘라 이미지로 저장하고 UTF-8 CSV를 만듭니다.

```text
datasets/ocr/
  labels.csv
  crops/
    train01.jpg
    val01.jpg
```

labels.csv 예시(실제 파일과 정답으로 교체):

```csv
image,plate_text,group,split
crops/train01.jpg,123가4567,vehicle001,train
crops/val01.jpg,123가4567,vehicle002,val
```

- image는 CSV 파일 위치 기준 상대 경로 또는 절대 경로.
- group은 실제 차량 식별용 ID. 동일 차량의 연속 사진은 같은 group을 사용합니다.
- split은 train/val/test. 동일 group 및 동일 이미지 바이트를 서로 다른 split에 둘 수 없습니다.
- train과 val이 모두 필요하며, val/test의 문자는 train 문자 집합에 포함되어야 합니다.
- 위치 상자 없이 전체 차량 사진을 넣으면 OCR 학습용 입력 조건에 맞지 않습니다.
- 예시는 형식 안내이며 두 장으로 실제 인식 성능을 확보할 수 있다는 의미가 아닙니다.
- 검증 지표를 보고 모델을 선택하므로 최종 성능은 별도 test 데이터에서 평가해야 합니다.

## 3. 검증

```powershell
.\.venv\Scripts\python.exe -m carplate.ocr_data datasets/ocr/labels.csv
```

이미지 디코딩, 문자 집합, 정답 길이, 중복 경로, 차량 그룹·이미지 바이트의 split 누출을 확인합니다. 차량 group은 사용자가 정확히 지정해야 합니다.

## 4. 학습

```powershell
.\.venv\Scripts\python.exe -m carplate.ocr_train datasets/ocr/labels.csv --output outputs/ocr-model --epochs 20 --batch-size 8 --threads 2
```

- outputs/ocr-model/best.pt: 검증 전체 문자열 일치율이 가장 높은 체크포인트.
- outputs/ocr-model/history.json: epoch별 손실 및 검증 일치율.
- 입력: EXIF 적용 → 그레이스케일 → 최대 160×32에 종횡비 유지 축소 → 왼쪽 정렬 및 검정 패딩 → 0~1 정규화. 작은 이미지는 확대하지 않습니다.
- 같은 출력 폴더를 재사용하면 모델·이력이 덮어써집니다. 실험별 폴더를 권장합니다.
- 고정 seed는 동일 환경의 반복성을 돕지만 모든 플랫폼의 비트 단위 동일성을 보장하지 않습니다.

## 5. 번호판 영역 추론

```powershell
.\.venv\Scripts\python.exe -m carplate.ocr_predict outputs/ocr-model/best.pt datasets/ocr/crops/val01.jpg --output outputs/crop-result.json
```

plate_text에 모델이 예측한 문자열이 저장됩니다. status는 unverified_prediction입니다. 신뢰도 보정·형식 검사·전체 영상 검출을 아직 구현하지 않았으므로 성공 판정으로 사용하지 않습니다.

## 검증한 범위

Cloud Linux/Python 3.12/PyTorch 2.15.0+cpu에서 합성 색상 이미지로 1 epoch 학습, 체크포인트 저장·로드·추론 연결을 확인했습니다. 이는 번호판 인식 정확도 시험이 아닙니다. 해당 시험의 검증 일치율은 0이었습니다. 실제 번호판 데이터·Windows·MCU 성능은 미검증입니다.
