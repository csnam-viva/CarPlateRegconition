# CarPlate Recognition

640×480 컬러 이미지 기반 PC CPU / ESP32-CAM / ESP32-S3 독립 인식 프로젝트.

현재 **입력 검증 단계**입니다. JPEG 폴더 처리와 공통 시험 파일 생성, PC 영상 표시 앱을 구현했습니다. 앱의 번호판 검출·OCR 연결 및 MCU 펌웨어는 미구현입니다. 별도 번호판 영역 OCR 학습·추론 CLI는 구현됐으며 아래 3차 구현 안내를 참고하세요.

Windows 단계별 안내: [다운로드 및 실행](WINDOWS_RUN.md).

## 설치 (Python 3.11 이상)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[app]"
```

Linux에서는 `python3 -m venv .venv`, `.venv/bin/python -m pip install -e '.[app]'`을 사용합니다. CLI만 필요하면 `-e .`로 설치합니다.

## 실행

```text
carplate C:\plate_images --output outputs --prepare
carplate-app
```

- CLI: JPEG 오류 검사, 640×480 Baseline JPEG 생성, SHA256 및 JSON/CSV 저장.
- 앱: JPEG 폴더·이전·다음, 내장 카메라(인덱스 0) 표시. 모델 미준비 상태 명시.
- 원본은 덮어쓰지 않습니다. 출력 폴더는 입력과 다른 폴더를 사용하세요.
- 공통 시험에는 outputs/jpeg에 생성된 파일을 세 대상 모두에 사용해야 합니다.
- 앱은 대상 PC의 카메라를 사용합니다. Cloud에서 실행하면 Cloud에 연결된 장치만 접근할 수 있습니다.

## 검증

```text
python -m unittest discover -s tests -v
```

[구현 현황·공통 명세](docs/implementation.md), [승인용 계획서](번호판인식_개발계획서_승인용.md)를 참고하세요.

## 2차 구현: 동일 JPEG 통신 시험

[통신 규격 및 실행 방법](docs/jpeg-protocol.md).
PC 전송기와 로컬 수신 시험기를 구현했습니다. 실제 ESP 수신 펌웨어나 OCR 구현은 포함하지 않습니다.

## 3차 구현: 번호판 영역 OCR 학습 (선택적 보완 학습용)

[학습 데이터 준비·학습·CPU 추론 안내](training/README.md).
CNN+CTC 학습 코드는 추가됐으나, 실제 학습 모델과 전체 차량 영상용 검출기는 아직 없습니다.
이전의 '학습 미구현' 설명은 초기 구현 상태를 뜻합니다. 현재 앱은 모델 미연결 상태를 유지합니다.

## 개발 방향 개정 (2026-12-08)

공개 학습 모델을 먼저 PC에 적용하고, 평가 후 MCU 경량화를 진행합니다. 사용자 대량 라벨링·신규 학습은 착수 조건이 아닙니다. 기존 학습 도구는 필요한 경우의 보완용입니다.
현재 공개 모델 통합은 아직 미구현이며 기존 앱의 모델 미연결 상태는 동일합니다.

- [개정 계획서](번호판인식_개발계획서.md)
- 개정 전 소스 보관: `archive/custom-training-2026-12-08` (`015c97c`)
