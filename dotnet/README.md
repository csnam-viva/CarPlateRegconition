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
6. **내장 카메라:** 인덱스 0의 영상 표시. 인식 버튼을 누르면 현재 프레임을 정지하고 1회 인식.

카메라 표시 간격은 200ms 요청 기준이며 실제 FPS를 보장하지 않습니다. 모델 로딩·추론은 UI 비동기 처리이고 응답 제한은 120초입니다. 시간 초과 시 백엔드를 종료하므로 앱을 다시 시작합니다. 프로젝트 폴더를 바꾸려면 앱을 다시 시작합니다.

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
