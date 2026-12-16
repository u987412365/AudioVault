<p align="center"><img src="assets/SoundVault.svg" width="76" alt=""></p>

# SoundVault

Windows에서 게임과 영상에 쓸 음악, 효과음, 환경음, 음성을 검색하고 파형으로 미리 듣는 로컬 오디오 라이브러리입니다. 원본 파일을 옮기지 않고 여러 프로젝트에 같은 소리를 담을 수 있습니다.

**[SoundVault.exe 다운로드](https://github.com/u987412365/SoundVault/releases/latest/download/SoundVault.exe)** · [변경 내역](https://github.com/u987412365/SoundVault/releases) · [문제 신고](https://github.com/u987412365/SoundVault/issues)

Windows 10·11 x64에서 실행됩니다. 별도 설치나 Python이 필요 없습니다.

## 시작하기

1. `SoundVault.exe`를 쓰기 가능한 폴더에 저장하고 실행합니다.
2. **폴더 추가**를 누르거나 탐색기에서 오디오 폴더를 끌어 놓습니다. 하위 폴더까지 검색합니다.
3. 파일을 선택해 미리 듣습니다. **Space**로 재생을 전환하고 파형을 클릭해 원하는 지점으로 이동합니다.
4. 오른쪽에서 분류와 메모를 편집합니다. 태그는 입력 후 **Enter**를 눌러 추가합니다.

**지원 형식** WAV, MP3, FLAC, OGG, AIFF, AIF, MP4의 첫 번째 오디오 트랙

## 주요 기능

| 기능 | 사용 방법 |
| --- | --- |
| 검색과 필터 | **Ctrl+K**로 파일명·폴더·태그·메모를 검색하고 분류와 길이로 좁힙니다. |
| 분류 | BGM(배경 음악), SFX(효과음), AMB(환경음), Voice(음성)를 지정합니다. 폴더별 기본 분류도 설정할 수 있습니다. |
| 미리듣기 | 마우스 휠로 파형을 확대하고 재생 위치와 시간을 확인합니다. 자동 재생과 파일 전체 반복을 지원합니다. |
| 컬렉션 | **컬렉션 → ＋**로 프로젝트를 만든 뒤 드래그, 파일 우클릭, 상세 정보에서 파일을 추가합니다. |
| 내보내기 | 컬렉션을 우클릭해 파일을 복사하거나 선택한 파일을 드래그해 다른 앱으로 보냅니다. |

## 라이브러리와 백업

라이브러리와 설정은 `%LOCALAPPDATA%\SoundVault`에 저장됩니다. **설정 → 라이브러리**에서 라이브러리 기록을 백업하고 복원할 수 있습니다. 원본 오디오는 별도로 보관하세요.

> 파일이나 폴더를 이동·삭제한 뒤 **다시 스캔**하면 사라진 경로의 태그, 메모, 즐겨찾기, 컬렉션 연결도 정리됩니다. 이름 변경과 이동 전에 백업하세요. 새 경로는 새 파일로 등록됩니다.

## 업데이트

v0.x 사용자는 처음 한 번 위 링크에서 v1.0.0 이상을 내려받아 기존 앱을 종료한 뒤 실행 파일을 교체하세요. 같은 Windows 계정에서는 기존 라이브러리와 설정을 그대로 사용합니다. 이후 업데이트는 이 저장소에서 제공됩니다.

앱을 시작할 때 GitHub에서 최신 정식 버전을 확인합니다. **업데이트**를 선택하면 실행 파일의 크기와 SHA-256을 확인하고 라이브러리와 설정을 백업한 뒤 프로그램을 교체하고 다시 시작합니다. **나중에** 또는 **이 버전 건너뛰기**를 선택할 수도 있습니다.

- **설정 → 정보**에서 자동 확인을 끄거나 수동으로 확인할 수 있습니다.
- 로컬 검색과 재생은 오프라인에서도 가능합니다. 업데이트 확인 시 오디오 파일이나 라이브러리 정보를 전송하지 않습니다.
- 업데이트에 실패하면 앱을 종료하고 위 링크에서 최신 EXE를 내려받아 실행하세요.

## 개발 환경

Python 3.12 x64와 Python Launcher를 설치한 뒤 Windows PowerShell에서 실행합니다.

```powershell
git clone https://github.com/u987412365/SoundVault.git
cd SoundVault
.\SoundVault.cmd
```

첫 실행 시 가상 환경과 의존성을 설치합니다. `.\SoundVault.cmd portable`로 테스트를 실행하고 `dist\SoundVault.exe`를 빌드합니다.

## 기술 스택

| 영역 | 기술 | 용도 |
| --- | --- | --- |
| 실행 환경 | Windows 10·11 x64, Python 3.12 | 데스크톱 앱 |
| 화면 | PySide6 Essentials 6.9.3, Qt Widgets | 파일 목록과 상세 정보, 파형 렌더링 |
| 로컬 저장 | SQLite, QSettings | 라이브러리와 태그, 사용자 설정 |
| 오디오 | SoundFile 0.13.1, sounddevice 0.5.3, PyAV 16.1.0 | 오디오 파일 읽기와 실시간 출력 |
| 파형 분석 | NumPy 2.2.6 | 구간별 최대 진폭 계산 |
| 디자인 | 맑은 고딕, Pretendard 1.3.9, Lucide 0.468.0 | 오프라인 글꼴과 아이콘 |
| 테스트 및 빌드 | unittest, Qt Test, PyInstaller 6.16.0 | 자동화 테스트 및 Windows 실행 파일 생성 |

## 오픈소스 라이선스

아래 라이선스는 SoundVault에서 사용하는 외부 구성 요소에 적용됩니다.

- [PySide6](https://doc.qt.io/qtforpython-6/licenses.html) · [NumPy](https://numpy.org/doc/stable/license.html) · [SoundFile](https://github.com/bastibe/python-soundfile) · [sounddevice](https://github.com/spatialaudio/python-sounddevice) · [PyAV](https://github.com/PyAV-Org/PyAV) · [FFmpeg](https://ffmpeg.org/legal.html)

- [Lucide](https://lucide.dev/) 아이콘 0.468.0은 [ISC 및 MIT 라이선스](assets/lucide/LICENSE)를 따른다.
- [Pretendard Regular · Medium · SemiBold · Bold](https://github.com/orioncactus/pretendard) 1.3.9는 [SIL Open Font License 1.1](assets/Pretendard-LICENSE.txt)을 따른다.
- 두 리소스는 오프라인 사용을 위해 `assets` 폴더에 포함했다.
