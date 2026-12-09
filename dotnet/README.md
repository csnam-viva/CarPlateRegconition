# C# .NET 번호판 인식·순차 평가 앱

브랜치: `feature/csharp-dotnet`. UI는 C# .NET 10 Windows Forms이며, 실제 추론은 기존 공개 ONNX 검출 모델 + 한국어/영어 EasyOCR을 로컬 Python 상주 프로세스로 수행합니다. 외부 서버나 클라우드 OCR을 호출하지 않습니다. Python 없이 실행하는 순수 .NET 추론은 아닙니다.

## 설치·업데이트

Windows 10/11 64비트, .NET 10 SDK, Python 3.11 이상을 준비합니다.

```powershell
git fetch origin
git switch feature/csharp-dotnet
git pull
```

브랜치가 로컬에 없는 경우 `git switch --track origin/feature/csharp-dotnet`을 사용합니다.
가상환경이 없다면 `py -3.11 -m venv .venv`로 생성합니다.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[pretrained]"
.\.venv\Scripts\python.exe -m carplate.pretrained prepare
dotnet run --project dotnet/CarPlate.Desktop/CarPlate.Desktop.csproj -c Release
```

최초 모델·패키지 확보에는 인터넷이 필요합니다. 기존 정상 모델은 재사용하며 PySide6는 C# 앱에 필요하지 않습니다.

## 화면과 사용 순서

1. **프로젝트 폴더:** pyproject.toml과 .venv가 있는 CarPlateRegconition 선택.
2. **로컬 모델 폴더:** manifest.json과 plate.onnx가 있는 models/pretrained 선택.
3. **입력:** JPEG 폴더 또는 카메라 선택.
4. JPEG는 **사진 폴더…**, 카메라는 **카메라 번호** 지정.
5. 필요하면 **정답 CSV (선택)** 로드. 정답 없이도 실행 가능.
6. **시작**: JPEG는 파일명 기준 정렬 후 처음부터 끝까지 1회 순차 처리. 카메라는 프레임별 반복 처리.
7. **정지**: 진행 중인 항목이 끝나면 다음 항목부터 중단. 대기 간격 중에는 즉시 대기를 취소.

왼쪽은 640×480 원본, 오른쪽은 검출 상자를 그린 영상과 번호판 확대입니다. 하단에 인식 번호와 결과 목록이 표시됩니다.

- **간격(ms):** 이전 항목 완료 후 다음 입력까지 대기하는 시간. FPS 목표값이나 추론 제한시간이 아님.
- **최신 결과 따라가기:** 켜면 처리한 결과를 자동 표시. 실행 중 과거 행을 선택하면 체크가 꺼지고 선택 영상을 유지하면서 처리는 계속 진행. 다시 켜면 다음 결과부터 자동 표시.
- **시작을 다시 누르면:** 현재 목록을 초기화하고 새 실행 폴더를 생성. JPEG는 첫 파일부터 다시 처리하며 이전 디스크 기록은 삭제하지 않음.
- **목록 초기화:** 표시 목록만 초기화. 실행 중에는 비활성화.
- 설정·입력·모델 변경은 정지 후 수행. 정지 버튼은 추론 중에도 사용할 수 있음.
- 손상 JPEG는 error 행으로 남기고 다음 파일로 진행. 카메라 획득 실패, 백엔드 종료·120초 시간 초과는 오류 행을 기록하고 실행 중단.
- 창 닫기를 요청하면 현재 항목 완료·카메라 정리 후 닫음.

## 결과 목록과 성능값

| 열 | 의미 |
|---|---|
| 파일/프레임·시각 | 파일 경로 또는 카메라/프레임 번호, 결과 기록 시각 |
| 정답·일치 | CSV가 있을 때만 표시. 없음은 — |
| 인식 번호·상태 | 원래 모델 출력. uncertain도 그대로 보관 |
| 인식 점수 | OCR 원시 점수. 정답 확률·정확도 아님 |
| 후보 수 | 검출 임계값·NMS 이후의 후보 수 |
| 입력 ms | JPEG 읽기·디코딩·정규화 또는 카메라 읽기·정규화 |
| 검출 ms | 검출 모델 추론 시간 |
| OCR ms | OCR 재시도를 포함한 문자 인식 시간 |
| 전체 ms | 입력 시간 + recognition_total (검출 전처리·후처리·OCR 포함) |
| 왕복 ms | C#의 입력 요청부터 인식 응답 수신까지. IPC·이미지 인코딩 포함, 기록 저장·표시 제외 |
| 오류 | 처리 실패 내용 |

미측정 값은 —이며 0으로 꾸미지 않습니다. 하단에 처리 건수·번호 출력·오류, 평균·최대·P95 전체 시간, 실제 처리량(간격·저장 포함)을 표시합니다. P95는 정렬 후 nearest-rank 방식입니다. 첫 실행 워밍업은 별도 제거하지 않습니다.

번호 출력 건수는 문자열이 비어 있지 않은 건수이며 정답 건수나 형식 통과 건수와 다릅니다. 정답이 있으면 해당 정답이 있는 행 전체(error·미검출 포함) 기준 일치율을 계산합니다. 카메라는 이번 버전에서 정답을 연결하지 않습니다. 오류·불일치는 빨간색, 불확실 결과는 황갈색으로 표시합니다.

## 결과 선택·저장 위치

결과 행을 누르면 **당시 저장한 입력·검출 상자·번호판·문자열·시간**을 다시 표시합니다. 원본 파일을 다시 읽거나 재추론하지 않습니다. 카메라 과거 프레임도 동일하게 재표시합니다. 결과 기록은 디스크에 저장하고 목록에는 메타데이터를 보관합니다.

자동 저장:

```text
프로젝트/outputs/desktop-sessions/날짜-시간-식별자/
  000001.input.jpg   # 처리 입력 640×480, 표시용 JPEG 스냅샷
  000001.crop.jpg    # 검출 시 번호판 영역
  000001.json        # 결과·진단·출처·정답·저장 경로
  000002.input.jpg
  ...
```

입력 자체를 읽지 못한 오류 행에는 이미지가 없습니다. 입력 스냅샷은 표시용 JPEG이므로 미압축 입력 픽셀과 바이트 단위로 같지는 않습니다. 검출 상자는 재추론 없이 저장된 좌표를 그립니다. 처리 결과와 원시 OCR 진단은 JSON에 보관합니다.

- **CSV 저장:** 현재 목록 전체를 UTF-8 BOM CSV로 선택 위치에 저장.
- **선택 결과 JSON:** 선택한 행의 기록을 선택 위치로 복사.
- 이전 실행 폴더는 남지만 앱 재시작 후 목록 전체 재불러오기는 이번 범위에 포함되지 않음.

## 선택적 정답 CSV

UTF-8이며 헤더는 `image,plate_text`. image는 CSV 파일 위치 기준 상대 경로 또는 절대 경로입니다. 파일명에서 정답을 자동 추정하지 않습니다.

```csv
image,plate_text
photos/01가5026.jpg,01가5026
photos/55구1601.jpg,55구1601
photos/no_plate.jpg,
```

빈 정답은 번호판 없는 이미지라는 뜻이며 `no_plate`일 때만 일치로 처리합니다. 같은 이미지 경로 중복은 거부합니다. 정답을 해제하려면 정지 후 **정답 해제**를 사용합니다. 기존 실행 목록의 정답은 소급 변경하지 않습니다.

## 카메라·모델 한계

휴대폰 화면 재촬영은 초점·반사·모아레·원근 왜곡의 영향을 받습니다. 정면 고정·충분한 번호판 크기를 확보하고 원본 JPEG 시험과 비교하세요. 모델의 한국 번호판 오독 한계는 그대로 존재합니다. 제한된 확대/대비/±12도 OCR 재시도는 모든 기울기·원근에 대한 보정이 아닙니다. success는 형식·점수 통과이며 실제 정답 보장은 아닙니다. 라이선스·실패 사례는 [공개 모델 문서](../docs/pretrained.md)를 참고하세요.

## 빌드·게시·검증

```powershell
dotnet build dotnet/CarPlate.Desktop/CarPlate.Desktop.csproj -c Release
dotnet run --project dotnet/CarPlate.HistoryTests/CarPlate.HistoryTests.csproj -c Release
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
dotnet publish dotnet/CarPlate.Desktop/CarPlate.Desktop.csproj -c Release -r win-x64 --self-contained false -o outputs/dotnet-win-x64
```

게시 EXE 실행에는 .NET 10 Desktop Runtime과 프로젝트 Python 가상환경·코드·모델이 필요합니다. 게시 파일만으로 추론할 수는 없습니다.

Cloud Linux에서 .NET Windows 대상 빌드와 기록/CSV 테스트, Python 자동 시험을 수행합니다. Windows 실제 화면·카메라는 별도 확인이 필요합니다. 수동 확인 순서는 JPEG 3장 순차 처리 → 정지 → 재시작 → 과거 행 선택 → CSV 저장 → 카메라 시작/정지입니다.

이번 차수 검증: Python 자동 시험 18건 통과, C# 기록·CSV 테스트 9항목 통과, Windows 대상 Release 게시 빌드 성공. 실제 Windows UI의 시작/정지·선택 재표시 및 실제 카메라는 미검증입니다.
