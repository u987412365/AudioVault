<p align="center">
  <img src="assets/AudioVault.svg" width="92" alt="AudioVault 앱 아이콘">
</p>

<h1 align="center">AudioVault</h1>

<p align="center">
  <strong>게임과 영상을 위한 로컬 오디오 라이브러리</strong><br>
  소리를 검색하고, 파형을 보며 미리 듣고, 원본을 옮기지 않고 프로젝트별로 정리하세요.
</p>

<p align="center">
  <a href="https://github.com/u987412365/AudioVault/releases/latest"><strong>↓ 최신 릴리스 다운로드</strong></a>
  · <a href="https://github.com/u987412365/AudioVault/releases">변경 내역</a>
  · <a href="https://github.com/u987412365/AudioVault/issues">문제 신고</a>
</p>

<p align="center">Windows 10·11 x64 &nbsp;·&nbsp; 설치 없이 실행 &nbsp;·&nbsp; 오프라인 검색과 재생</p>

[![AudioVault 메인 화면에서 Forest Rain.wav를 선택한 모습. 왼쪽에 컬렉션, 가운데에 Music 등 분류별 파일 목록, 오른쪽에 상세 정보, 아래에 파형이 보입니다.](docs/main-window.png)](docs/main-window.png)

*예시 화면에는 가상 경로와 합성 오디오를 사용했습니다.*

## 빠르게 시작하기

1. **실행** — 쓰기 가능한 폴더에 `AudioVault.exe`를 저장하고 실행하세요. Python은 필요 없습니다.
2. **폴더 추가** — 탐색기에서 오디오 폴더를 끌어 놓으면 빈 폴더를 포함한 하위 폴더까지 등록합니다. 왼쪽 폴더 이름 앞의 화살표를 눌러 펼치고, 폴더를 선택해 그 아래의 오디오만 보세요. 기존 라이브러리는 **다시 스캔**을 한 번 실행하세요.
3. **미리 듣기** — 파일을 선택하고 파형을 클릭해 원하는 구간으로 이동하세요. <kbd>Space</kbd>로 재생하거나 일시 정지할 수 있습니다.
4. **프로젝트에 담기** — **컬렉션 → ＋**로 프로젝트를 만들고 파일을 끌어 놓으세요. 같은 파일을 여러 컬렉션에 담을 수 있습니다.

**지원 형식** &nbsp; WAV · MP3 · FLAC · OGG · AIFF · AIF · MP4(첫 번째 오디오 트랙)

Windows 제목 표시줄에서 현재 버전을 확인하세요. 왼쪽 사이드바의 오른쪽 경계를 드래그하면 너비가 바뀌고 다음 실행에도 유지됩니다. 폴더와 컬렉션 아이콘은 민트색으로 표시됩니다.

## 원하는 소리 찾기

- **검색** — <kbd>Ctrl</kbd> + <kbd>K</kbd>로 파일명, 폴더, 태그, 메모를 검색하세요. 예를 들어 위 화면에서 `숲 빗소리`를 입력하면 두 태그가 모두 있는 `Forest Rain.wav`를 찾을 수 있습니다.
- **필터** — 재생 길이와 분류(Music, SFX, AMB, Voice, 미분류)로 결과를 좁히세요. 폴더마다 기본 분류를 지정할 수도 있습니다.
- **파형** — 마우스 휠로 확대해 짧은 소리의 시작점을 찾으세요. 자동 재생과 파일 전체 반복도 지원합니다.
- **태그와 메모** — 상세 정보에서 태그를 입력한 뒤 <kbd>Enter</kbd>로 확정하세요. 분류와 메모는 자동으로 저장됩니다.
- **내보내기** — 컬렉션을 우클릭해 파일을 복사하거나 선택한 파일을 편집 프로그램으로 끌어 놓으세요.

## 라이브러리와 백업

SoundVault에서 전환할 때는 구버전을 종료한 뒤 AudioVault를 실행하세요. 새 데이터 폴더가 없거나 비어 있으면 기존 `%LOCALAPPDATA%\SoundVault`의 라이브러리와 설정을 가져옵니다. 원래 폴더와 백업은 그대로 남습니다. 새 폴더에 이미 파일이 있으면 그 폴더를 사용하며 두 라이브러리를 합치지 않습니다. 기존 BGM 분류는 Music으로 표시됩니다.

라이브러리와 설정은 `%LOCALAPPDATA%\AudioVault`에 저장됩니다. **설정 → 라이브러리**에서 라이브러리 기록을 백업하고 복원할 수 있습니다. 원본 오디오는 별도로 보관하세요.

> [!IMPORTANT]
> **파일을 옮기거나 이름을 바꾸기 전에 백업하세요.** 다시 스캔하면 사라진 경로의 태그, 메모, 즐겨찾기, 컬렉션 연결이 정리됩니다. 새 경로는 새 파일로 등록됩니다.

## 업데이트

v1.1.3까지의 자동 업데이트는 `SoundVault.exe`를 찾습니다. 이름 변경 후 첫 릴리스는 [릴리스 페이지](https://github.com/u987412365/AudioVault/releases/latest)에서 `AudioVault.exe`를 직접 받아 실행하세요.

앱을 시작하면 GitHub에서 최신 정식 버전을 확인합니다. **업데이트**를 선택하면 EXE의 크기와 SHA-256을 검증하고 라이브러리와 설정을 백업한 뒤 앱을 교체하고 다시 시작합니다. v1.1.3부터 업데이트를 시작하면 재실행 중에 닫을 수 없는 안내 창이 표시되고 메인 창이 열리면 자동으로 사라집니다.

- v1.1.0부터 설치 가능한 새 버전이 확인되면 스크롤 영역에서 변경 내용을 읽고 **업데이트**를 눌러야 계속 사용할 수 있습니다. 안내와 설치 중에는 창을 닫을 수 없습니다. 다운로드나 백업에 실패하면 다시 시도하거나 프로그램을 종료할 수 있습니다.
- **설정 → 정보**에서 수동으로도 확인할 수 있습니다. 오프라인에서는 기존 라이브러리를 사용할 수 있습니다. 확인 과정에서 오디오나 라이브러리 정보를 전송하지 않습니다.
- **v0.x에서 처음 업그레이드하거나 업데이트에 실패한 경우** 앱을 종료하고 [최신 EXE](https://github.com/u987412365/AudioVault/releases/latest)로 기존 파일을 교체하세요. 같은 Windows 계정에서는 기존 라이브러리와 설정을 그대로 사용합니다.

---

<details>
<summary><strong>개발 환경과 기술 스택</strong></summary>

### 소스에서 실행하기

Python 3.12 x64와 Python Launcher를 설치한 뒤 Windows PowerShell에서 실행합니다.

```powershell
git clone https://github.com/u987412365/AudioVault.git
cd AudioVault
.\AudioVault.cmd
```

첫 실행 시 가상 환경과 의존성을 설치합니다. `.\AudioVault.cmd portable`로 테스트를 실행하고 `dist\AudioVault.exe`를 빌드합니다.

### 기술 스택

| 영역 | 기술 | 용도 |
| --- | --- | --- |
| 실행 환경 | Windows 10·11 x64, Python 3.12 | 데스크톱 앱 |
| 화면 | PySide6 Essentials 6.9.3, Qt Widgets | 파일 목록과 상세 정보, 파형 렌더링 |
| 로컬 저장 | SQLite, QSettings | 라이브러리와 태그, 사용자 설정 |
| 오디오 | SoundFile 0.13.1, sounddevice 0.5.3, PyAV 16.1.0 | 오디오 파일 읽기와 실시간 출력 |
| 파형 분석 | NumPy 2.2.6 | 구간별 최대 진폭 계산 |
| 디자인 | 맑은 고딕, Pretendard 1.3.9, Lucide 0.468.0 | 오프라인 글꼴과 아이콘 |
| 테스트 및 빌드 | unittest, Qt Test, PyInstaller 6.16.0 | 자동화 테스트 및 Windows 실행 파일 생성 |

</details>

<details>
<summary><strong>오픈소스 라이선스</strong></summary>

아래 라이선스는 AudioVault에서 사용하는 외부 구성 요소에 적용됩니다.

- [PySide6](https://doc.qt.io/qtforpython-6/licenses.html) · [NumPy](https://numpy.org/doc/stable/license.html) · [SoundFile](https://github.com/bastibe/python-soundfile) · [sounddevice](https://github.com/spatialaudio/python-sounddevice) · [PyAV](https://github.com/PyAV-Org/PyAV) · [FFmpeg](https://ffmpeg.org/legal.html)

- [Lucide](https://lucide.dev/) 아이콘 0.468.0은 [ISC 및 MIT 라이선스](assets/lucide/LICENSE)를 따른다.
- [Pretendard Regular · Medium · SemiBold · Bold](https://github.com/orioncactus/pretendard) 1.3.9는 [SIL Open Font License 1.1](assets/Pretendard-LICENSE.txt)을 따른다.
- 두 리소스는 오프라인 사용을 위해 `assets` 폴더에 포함했다.

</details>
