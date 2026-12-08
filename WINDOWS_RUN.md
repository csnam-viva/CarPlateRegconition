> 최신 공개 모델 인식 실행 방법은 [공개 모델 설치·실행](docs/pretrained.md)을 참고하세요. 아래는 초기 영상 입력·통신 시험 안내입니다.

# Windows 다운로드 및 실행

현재 버전은 JPEG 입력·카메라 표시·시험 파일 생성 단계입니다.
번호판 검출/OCR, 학습 코드, ESP 펌웨어는 아직 구현되지 않았습니다.

## 1. 준비

Python 3.11 64비트를 설치합니다. PowerShell에서 확인합니다.

```powershell
py -3.11 --version
```

## 2. 다운로드

GitHub 저장소 https://github.com/csnam-viva/CarPlateRegconition 에서
Code → Download ZIP을 선택하고 압축을 풉니다.
pyproject.toml이 있는 폴더에서 PowerShell을 엽니다.

Git을 사용하는 경우:

```powershell
git clone https://github.com/csnam-viva/CarPlateRegconition.git
cd CarPlateRegconition
```

채팅에서 제공된 소스 ZIP으로도 실행할 수 있지만 최신 코드는 GitHub에서 받습니다.

## 3. 설치

프로젝트 폴더에서 PowerShell을 열고 실행합니다.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[app]"
```

최초 패키지 설치에는 인터넷이 필요합니다. 가상환경 활성화는 필요하지 않습니다.

## 4. 앱 실행

```powershell
.\.venv\Scripts\carplate-app.exe
```

JPEG 폴더 버튼으로 사진 폴더를 선택하고 이전/다음으로 이동합니다.
내장 카메라 버튼은 기본 카메라(인덱스 0)를 엽니다.
권한 오류 시 Windows 설정의 카메라 개인정보에서 데스크톱 앱 접근을 허용합니다.
번호값은 모델 미준비 상태로 표시됩니다.

## 5. 동일 JPEG 시험 자료 생성

사진이 C:\plate_images에 있다면 다음을 실행합니다.

```powershell
.\.venv\Scripts\carplate.exe C:\plate_images --output outputs --prepare
```

outputs/jpeg: 640×480 Baseline JPEG.
outputs/results.json: 이미지 정보·해시·처리 시간·상태.
outputs/results.csv: 파일별 요약.
현재 ESP 전송 기능은 미구현입니다.

## 6. 자동 시험

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Cloud Linux에서 자동 시험 및 Qt offscreen 표시를 확인했습니다.
실제 Windows 화면·내장 카메라·ESP 보드는 별도 시험이 필요합니다.
