# C# .NET Windows 번호판 인식 앱

작업 브랜치: `feature/csharp-dotnet`. main의 Python 앱은 유지됩니다.

## 구현 형태

- UI: C# / .NET 10 / Windows Forms.
- 추론: 기존 ONNX 번호판 검출 + EasyOCR ko/en, 로컬 Python 상주 프로세스.
- 통신: stdin/stdout UTF-8 JSON Lines. 외부 서버·네트워크 추론 없음.
- 같은 Python 프로세스에서 모델을 한 번 로드해 재사용.
- 순수 C# 추론이나 Python 없는 단독 배포는 이번 구현에 포함하지 않음.

## 준비

Windows 10/11 64비트, .NET 10 SDK, Python 3.11 이상이 필요합니다.
.NET SDK: https://dotnet.microsoft.com/download/dotnet/10.0
Visual Studio는 선택 사항이며 .NET 10 지원 버전과 데스크톱 개발 워크로드를 사용합니다.

PowerShell에서 저장소로 이동한 뒤:

```powershell
git fetch origin
git switch --track origin/feature/csharp-dotnet
```

이미 로컬 브랜치가 있으면 `git switch feature/csharp-dotnet` 후 `git pull`을 사용합니다.
기존 미커밋 변경이 있으면 먼저 보관하세요.

가상환경이 없다면 생성:

```powershell
py -3.11 -m venv .venv
```

추론 패키지 설치 및 최초 모델 준비:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[pretrained]"
.\.venv\Scripts\python.exe -m carplate.pretrained prepare
```

기존 정상 models/pretrained 가중치는 재사용합니다. PySide6는 C# 앱에 필요하지 않습니다. 카메라는 EasyOCR 의존성으로 설치되는 OpenCV를 이용합니다. CPU 추론이며 GPU는 필수가 아닙니다.

## 실행

```powershell
dotnet run --project dotnet/CarPlate.Desktop/CarPlate.Desktop.csproj -c Release
```

1. **프로젝트 폴더:** pyproject.toml과 .venv가 있는 CarPlateRegconition 선택.
2. **로컬 모델 폴더:** models/pretrained 선택 (manifest.json과 plate.onnx가 있는 폴더).
3. **JPEG 폴더:** 번호판이 포함된 사진 폴더 선택, 이전/다음 이동.
4. **현재 영상 인식:** 번호값·상태·검출 상자·번호판 확대·시간 표시.
5. **결과 JSON 저장:** 파일 위치를 직접 지정해 결과 저장.
6. **내장 카메라:** 모델이 준비돼 있고 자동 인식 체크가 켜져 있으면 주기적으로 현재 프레임을 인식합니다. 체크를 끄면 표시만 합니다. 현재 영상 인식 버튼은 정지 후 1회 인식합니다.
7. **입력 JPEG 저장:** 인식에 사용하는 640×480 프레임을 저장해 사진 모드에서도 비교할 수 있습니다.

카메라 표시 간격은 200ms 요청 기준이며 실제 FPS를 보장하지 않습니다. 자동 인식은 이전 추론 완료 후 약 1초 간격이고 추론 시간만큼 영상 갱신이 늦어집니다. 프리뷰 중에도 버튼을 누를 수 있고 작업은 순차 실행합니다. 모델 로딩·추론은 UI 비동기 처리이고 응답 제한은 120초입니다. 시간 초과 시 백엔드를 종료하므로 앱을 다시 시작합니다. 프로젝트 폴더를 바꾸려면 앱을 다시 시작합니다.

## 빌드와 배포

```powershell
dotnet build dotnet/CarPlate.Desktop/CarPlate.Desktop.csproj -c Release
dotnet publish dotnet/CarPlate.Desktop/CarPlate.Desktop.csproj -c Release -r win-x64 --self-contained false -o outputs/dotnet-win-x64
```

게시 폴더의 CarPlate.Desktop.exe를 실행합니다. 게시 파일만으로 모델 추론이 되지는 않습니다. 대상 PC에 .NET 10 Desktop Runtime과 프로젝트의 Python 가상환경·코드·모델이 필요합니다. 모델은 사용자 선택 경로에서 읽습니다. 빌드 결과·가중치는 Git에 포함하지 않습니다.

## 검증 결과와 한계

- .NET 10.0.404 SDK로 Windows 대상 Release 교차 빌드 성공: 경고 0, 오류 0.
- Python 자동 시험 14건 통과: 한글 경로, JPEG→base64 640×480, 오류 후 다음 요청 처리 포함.
- 실제 공개 모델을 상주 브리지에서 로드하고 이미지 인식 응답 확인.
- Cloud Linux에서는 Windows Forms 실행이 불가능하므로 Windows 실제 UI·카메라는 미검증.
- 기존 모델의 한국 번호판 문자 오독 한계는 그대로 존재. success도 실제 정답 확인을 뜻하지 않음.
- 영문·두 줄·구형 형식 검증, MCU 추론, 일괄 평가 UI는 후속.
- 모델 라이선스·알려진 실패 사례: ../docs/pretrained.md.

## 카메라 인식 보완 (2026-12-09)

- 프리뷰마다 전체 버튼을 비활성화하던 동작을 수정하고, 사용자 작업을 버리지 않고 순서대로 처리합니다.
- 모델 준비 여부 표시, 자동 인식 체크(기본 켜짐), 미검출/불확실 안내를 추가했습니다. 모델이 없어도 카메라 표시 자체는 가능하며 그때는 인식을 수행하지 않습니다.
- OCR 원본 결과가 불확실하면 확대·대비 조정 및 ±12도 회전을 최대 4회(원본 포함) 시도합니다. 원근 보정이나 모든 기울기에 대한 지원 보장은 아닙니다. 오인식 숫자·문자를 임의 치환하지 않습니다.
- JSON diagnostics에 검출 후보 수·검출 점수·번호판 크기·OCR 후보/선택 변형을 기록합니다.
- 휴대폰 화면 재촬영은 초점·반사·모아레·원근 왜곡 영향을 받습니다. 화면을 정면으로 고정하고 번호판이 충분히 크게 보이게 하세요. 가능하면 원본 JPEG 인식과 비교합니다.
- 실패 시 입력 JPEG 저장과 결과 JSON 저장을 함께 사용하면 검출 실패인지 OCR 실패인지 재현할 수 있습니다.
- 자동 시험 17건 통과, Windows 대상 빌드 경고·오류 0. 사용자 카메라 원본 장면의 재현 시험 및 Windows 실제 UI 검증은 아직 수행하지 못했습니다.
