# AudioVault 개발 인수인계

## 새 채팅에서 먼저 읽기

- **단계** — Windows용 [v1.1.5 정식 배포 완료](https://github.com/u987412365/AudioVault/releases/tag/v1.1.5).
- **v1.1.5 변경** — 업데이트 확인용으로 버전을 올리고 README 화면을 교체했다. 가상 경로와 합성 오디오만 사용했다. 별도 로컬 테스트는 생략했다.
- **v1.1.4 변경** — SoundVault → AudioVault, BGM → Music. 관련 테스트 14건 통과. SoundVault 사용자는 첫 전환 시 수동 다운로드가 필요하다. Windows 빌드 및 기동 자동 검사 통과. 실제 GUI 수동 확인은 남아 있다.
- **이전 배포** — 페이지 버튼 기준 하단 바 높이 유지, 업데이트 도우미에 재실행 안내 추가. v1.1.3에서 다음 버전으로 업데이트할 때부터 표시된다.
- **가장 큰 주의점** — 파일을 이동하고 다시 스캔하면 이전 경로의 메타데이터가 사라진다. 먼저 임시 DB에서 이동·복원 경계를 검증하는 것을 권장한다. 자동 재연결 정책은 미정이다.
- **유지할 기준** — 원본 보호, 접근 불가 시 기록 보존, DB·설정 호환, 다크 테마와 기존 조작, 공식 공개 배포 경로를 유지한다.
- **시작점** — [개발 지침](AGENTS.md)과 Git 상태를 확인한다. 데이터는 `library.py`와 `projects.py`, 화면은 `audiovault.py`, 회귀 검사는 `test_audiovault.py`부터 읽는다. 과거 배포 내용은 [변경 이력](CHANGELOG.md)을 참조한다.

## 기준 정보와 기술 스택

2026-12-19 UTC 갱신. 작업 기준은 `c8d6723`. 배포 기준은 v1.1.5 `f42f539`, 버전 기준은 updater.py의 VERSION이다.

게임·영상 작업용 로컬 음원을 검색하고 원본을 옮기지 않고 정리하는 Windows 10·11 x64 데스크톱 앱이다. 개발은 Python 3.12 x64 가상 환경, 검증은 Linux offscreen 및 Windows Actions를 사용한다. .NET 프로젝트, NuGet, XAML, 별도 서버는 없다.

| 영역 | 실제 구성과 진입점 |
|---|---|
| 루트 앱 | `audiovault.py`의 Window가 Qt Widgets 화면과 상태를 연결한다. Wave가 파형을 그리며 Task와 Signals가 작업 결과를 전달한다. `widgets.py`의 Preferences, FolderTree, FileTable이 설정과 목록을 담당한다. |
| 데이터 | `library.py`의 sqlite3 및 SQL 검색, Qt QSettings. `projects.py`는 컬렉션 트리와 복사 계획, `collection_ui.py`의 CollectionTree는 조작을 담당한다. |
| 미디어 | `audio.py`의 open_audio, MP4Reader, waveform, Player. `requirements.txt`에 PySide6-Essentials 6.9.3, soundfile 0.13.1, sounddevice 0.5.3, numpy 2.2.6, av 16.1.0 고정. |
| 업데이트 | `about.py`의 Updates가 확인·선택·백업을 연결한다. `updater.py`가 공개 GitHub Releases 조회, 다운로드 및 PowerShell 교체를 담당한다. |
| 리소스 | `assets/`의 Pretendard 1.3.9, AudioVault SVG·ICO 및 `assets/lucide/`의 아이콘 0.468.0과 라이선스. `docs/design/selection.html`, `docs/design/ui-reference.png`는 시안과 참고 이미지다. |
| 검증 | unittest와 Qt Test. `test_audiovault.py`는 DB·오디오·화면, `test_updater.py`는 업데이트, `test_windows_install.py`는 Windows 전용 독립 검사다. |
| 빌드 | `AudioVault.cmd`, `build_windows.py`와 PyInstaller 6.16.0. `.github/workflows/windows-release.yml`은 배포, `.github/workflows/windows-update-test.yml`은 수동 교체 검사다. 사용법은 [README](README.md)에 있다. |

## 기능별 상태

완료는 명시한 범위에서 동작을 확인했다는 뜻이다. 검증 열의 test_ 이름은 unittest 메서드다. 상태 값은 완료, 구현 완료 / 검증 필요, 진행 중, 미구현, 보류, 문제 발생을 사용한다.

| 기능 | 상태 | 구현 내용 | 관련 파일 | 검증 | 비고 |
|---|---|---|---|---|---|
| 초기 구성 | 완료 | 가상 환경·의존성·앱 시작 | AudioVault.cmd, requirements.txt | CI 기동 | Windows x64 |
| UI·다크 테마 | 구현 완료 / 검증 필요 | 패널·설정·글꼴 | audiovault.py, widgets.py | test_window | 실화면 배율 미검증 |
| 폴더 등록·제거 | 완료 | 추가·드롭·등록 해제 | library.py, audiovault.py | test_drop_and_folder_filter, test_deleted_registered_folder | 원본 유지 |
| 폴더 트리 | 완료 | 하위 폴더 필터·순서 유지 | widgets.py, audiovault.py | test_folder_order_persistence | 세션 복원 |
| 인덱싱·재검색 | 완료 | 재귀 탐색, 새 파일·변경·오류 재분석 | library.py, audio.py | test_scan, test_mp4 | 수동 재스캔 |
| SQLite | 완료 | 초기화·기존 스키마 보완 | library.py, projects.py | test_memo_migration_and_backup, test_extended_kind_migration | 하단 참조 |
| 검색·필터 | 완료 | 경로·태그·메모, 분류·길이·폴더·컬렉션 | library.py | test_scan, test_project_storage, 합성 검색 | 공백 단어 AND |
| 오디오 목록 | 완료 | 자연 정렬·페이지·다중 선택 | widgets.py, library.py | test_pages, test_natural_and_batch | 페이지당 300개 |
| 재생·탐색 | 구현 완료 / 검증 필요 | 자동 재생, 이전·다음, 위치 이동, 출력 장치 | audio.py, audiovault.py | test_audio, test_session_and_controls | 실제 청취 미실시 |
| 볼륨·반복 | 완료 | 음소거, 볼륨, 파일 전체 반복 | audio.py, audiovault.py | test_audio, test_window, test_session_and_controls | 제어 및 버퍼 검사 |
| 파형 | 구현 완료 / 검증 필요 | 피크 계산·그리기·확대 | audio.py, audiovault.py | test_audio | 긴 파일 시각 검증 필요 |
| 즐겨찾기·최근 재생 | 구현 완료 / 검증 필요 | fav 전환, played 필터 | library.py, audiovault.py | test_window, 검색 코드 확인 | 최근 재생 실기 미확인 |
| 태그 | 완료 | 자동완성·Enter 확정·일괄 편집 | widgets.py, library.py | test_tag_entry_and_ctrl_selection | 포커스 이동으로 저장 금지 |
| 분류·색상 | 완료 | 경로 추론·폴더 기본값·수동 지정 | library.py, widgets.py | test_new_file_rules_and_color_backup | 미분류 포함 |
| 상세·메모 | 완료 | 경로·기술 정보·메모 자동 저장 | audiovault.py | test_window, 메모 마이그레이션 검사 | 메모 저장 지연 450ms |
| 설정 | 완료 | 단축키·글꼴·시작 옵션·탐색 상태 | widgets.py, audiovault.py | test_session_and_controls, test_session_before_collections | 이전 세션 대응 |
| 누락·연결 해제 | 완료 | 삭제 확인 시 정리, 확인 불가 시 보존 | library.py | test_rescan_removes_only_missing_files, test_disconnected_parent | 물리 장치 분리 미실시 |
| 백업·복원 | 완료 | SQLite 백업·검증 후 복원 | library.py, projects.py | test_memo_migration_and_backup, test_project_storage | 원본 제외 |
| 컬렉션·내보내기 | 완료 | 계층·중복 복제·다중 연결·명시적 복사 | projects.py, collection_ui.py | test_project_storage, test_project_entry_points | 원본 이동 없음 |
| 외부 드래그 | 구현 완료 / 검증 필요 | 선택 파일을 다른 앱으로 전달 | widgets.py | 코드 확인 | 타 앱 연동 미실시 |
| 성능 최적화 | 완료 | 변경 감지·일괄 처리·비동기 조회·블록 디코딩 | library.py, audiovault.py, audio.py | test_pages 및 합성 측정 | 실제 대규모 폴더 미측정 |
| 자동화·빌드·배포 | 완료 | 테스트 후 단일 EXE 업로드 | .github/workflows/windows-release.yml | v1.1.3 성공 | 게시 이벤트 |
| 업데이트 | 구현 완료 / 검증 필요 | 정식판 판정·필수 설치·검증·백업·교체 | about.py, updater.py | 모의 구버전 다운로드 및 Windows 교체 성공 | 실제 차기 버전 전환 미실시 |
| 이동 파일 자동 재연결 | 미구현 | 새 경로는 신규 등록 | library.py | README와 코드 확인 | 정책 미정 |
| 속도·구간 반복 등 | 보류 | 별도 요청 전 추가하지 않음 | AGENTS.md | 범위 확인 | 아래 참고 |

## UI와 조작 기준

상단 검색·분류 탭·길이 필터, 왼쪽 컬렉션·폴더·태그, 중앙 파일 표, 오른쪽 접이식 상세 패널, 하단 파형·시간·이전/재생/다음·음량·반복으로 구성한다. 표는 파일명, 분류, 형식, 재생 시간, 크기, 수정일시, 경로, 태그를 표시한다. 로고는 전체 보기로 돌아가 필터·정렬·선택을 초기화한다.

- 기존 지침의 확정 기준은 어두운 배경, 민트 `#40F2CB`, Pretendard 기본, 일자 탭 밑줄과 일관된 사이드바 들여쓰기다. 화면 글꼴은 Pretendard·Malgun Gothic·Segoe UI다. 디자인 자료 중 별도 승인된 시안은 확인되지 않았다.
- 분류 배지 배경은 Music `#c4a2ff`, SFX `#ffbc65`, AMB `#78dfbe`, Voice `#88c9ff`, 미분류 `#26333d`다. 탭·상세·메뉴·폴더 기본값·단축키를 함께 유지한다.
- 파형은 구간 최대 진폭을 중앙선 위아래로 그린다. 클릭으로 탐색하고 휠과 − / 1× / +로 확대율을 바꾼다. 우클릭·Ctrl 다중 선택 시 자동 재생하지 않는다.
- 기본 키는 Ctrl+K 검색, Space 재생 전환, Alt+좌우 이전·다음, Ctrl+R 반복, Ctrl+D 즐겨찾기, Ctrl+1~4 분류, Ctrl+0 해제, Esc 상세 닫기다.
- 긴 한글명, 13~18px, 상세 패널 양쪽 상태의 겹침·잘림은 Windows에서 재확인한다. 속도 조절, 최근 검색어 저장, 표 메모 아이콘, 샘플레이트·형식 필터, 구간 반복은 요청 전 범위에서 제외한다.

## 저장 구조와 호환성

Windows의 `%LOCALAPPDATA%\AudioVault` 아래 `library.sqlite3`와 QSettings의 `library.ini`를 쓴다. LOCALAPPDATA가 없으면 홈 아래 AudioVault를 사용한다. INI에는 session, 글꼴, 음량, 반복, workspaceSplit 등 설정을 보관한다.

기존 SoundVault 폴더는 보존한다. 새 폴더가 없거나 비어 있을 때만 SQLite 읽기 전용 연결로 WAL을 포함한 백업을 만들고 INI와 함께 임시 경로에서 이전한다. 실패 시 시작을 중단한다. 기존 백업은 이전 위치에 남는다. rules의 CHECK 제약과 백업 호환성을 위해 files와 rules에는 BGM을 저장하고 Music으로 표시한다. 기존 세션과 단축키도 읽는다.

| 테이블 | 키와 역할 |
|---|---|
| roots | path 기본키. 등록한 루트 경로 |
| subfolders | (root,folder) 기본키. 직접 포함한 오디오가 없는 하위 경로를 기록하고 접근 오류 시 보존한다. 이전 백업에도 대응한다. |
| files | path 기본키, root로 등록 경로 참조(논리 관계), folder/name/ext, size/modified, duration/rate/channels/subtype, kind/tags/memo/fav/played, seen/problem. tags는 쉼표 구분 |
| rules / colors | rules는 folder별 기본 kind, colors는 (scope,name)별 color |
| collections | id 기본키, name/position/color, parent가 상위 id 참조. 최대 깊이 32 |
| collection_files | (collection,path) 복합키로 컬렉션과 파일을 연결. 양쪽 외래키 삭제 시 연결도 삭제. 상위 컬렉션 삭제 시 하위도 연쇄 삭제 |

- `library.setup`은 WAL에서 테이블과 인덱스를 초기화한다. connect는 외래키와 filename_key를 활성화한다. 별도 스키마 버전 번호는 없다. table_info로 memo 누락을 보완하고 이전 rules의 CHECK 제약은 트랜잭션에서 재구성한다.
- natural_names, roots_idx, folder_idx, history는 자연 정렬·루트·폴더·재생 기록용이다. sibling_name은 같은 부모 아래 이름 중복을 막고 collection_path는 경로 조회를 지원한다. 전문 검색 인덱스는 없다.
- 원본은 경로로 참조한다. 크기·수정 시각(ns)이 같고 오류가 없으면 재분석을 건너뛴다. 파형은 메모리에 최대 32,768개 피크를 둔다. 별도 영구 파형 캐시는 없다.
- 설정 → 라이브러리에서 새 SQLite 파일로 백업한다. 스캔 중에는 백업·복원을 막는다. 복원은 quick_check, 열 구조와 관계를 검사하며 확인 후 현재 기록을 교체한다. 시작 시 마이그레이션과 백업 파일 호환 검사는 별개다. 업데이트 직전에는 `backup-<버전>-…` 폴더에 DB와 INI를 함께 복사한다. 수동 DB 복원은 INI와 음원을 복원하지 않는다.

## 기술 결정과 개발 주의사항

| 결정·위치 | 근거 또는 목적 | 제약과 변경 시 확인 |
|---|---|---|
| 파일 참조와 가상 컬렉션 · projects.py | 원본을 유지하며 여러 프로젝트에서 공유 | 원본 수정·삭제 금지. 명시적 내보내기만 복사하고 연결 삭제 범위를 검사 |
| SQLite 증분 스캔 · library.py | 로컬 기록 유지와 불필요한 재분석 감소 | 접근 오류와 삭제 구분. 이전 DB·누락 키·백업 복원 회귀 검사 |
| SQL 부분 문자열 검색 · library.py | 경로·태그·메모의 여러 검색어를 동시에 만족 | lower와 instr을 사용하므로 대량 검색 비용 측정 후 변경. 자연 정렬·페이지 경계 유지 |
| Qt 작업 풀 · audiovault.py | 검색·파형 등 긴 작업에서 UI 응답 유지 | 최대 4개 스레드, 검색 입력 180ms 지연. UI 스레드 차단과 오래된 결과 반영 방지 |
| SoundFile·PyAV 읽기, NumPy 피크, sounddevice 출력 · audio.py | WAV·MP3·FLAC·OGG·AIFF·AIF와 MP4 첫 오디오 트랙 처리, 긴 파일 메모리 제한 | 블록 처리·취소 유지. 트랙 전환과 종료 시 파일·스트림 해제. 대안 대비 각 라이브러리 선택 배경은 미확인 |
| 공식 공개 저장소 · updater.py | 인증 없는 최신 정식판 확인과 단일 EXE 제공 | 주소·파일명·크기·SHA-256·백업 유지. v0.x는 첫 교체를 수동으로 안내 |

기존 동작과 디자인을 유지하고 불필요한 전면 재작성이나 승인 없는 방향 변경을 피한다. 개인 파일과 운영 DB 대신 임시 데이터를 사용한다. 외부 리소스 라이선스를 보존한다.

## 최근 작업

날짜는 UTC 기준이다. 확인 가능한 작업만 최신순으로 남긴다.

| 날짜 | 목적과 이전 상태 | 조치·관련 파일 | 확인 결과와 잔여 작업 |
|---|---|---|---|
| 2026-12-19 | 프로그램·분류 명칭 변경 | audiovault.py, library.py, widgets.py, 업데이트·빌드·배포 설정 | 임시 DB 및 Qt 검증 통과. 기존 버전은 새 EXE를 수동으로 받아야 함 |
| 2026-12-18 | 하단 바와 재실행 안내 | soundvault.py, updater.py, windows-release.yml | Windows Forms 안내는 사용자 닫기를 차단하고 새 메인 창 감지·프로세스 종료·최대 90초 대기 후 해제 |
| 2026-12-18 | 검색창 간격과 사이드바 표시 | soundvault.py, widgets.py, assets/categories.svg | 높이 조절 커서 유지, 분류 기능 변경 없음 |
| 2026-12-18 | 버전 위치와 사이드바 표시 수정 | soundvault.py, windows-release.yml | Windows 기동 검사에서 태그와 제목 대조 |
| 2026-12-18 | 필수 업데이트와 첫 재실행 안정화 | about.py, updater.py, soundvault.py, widgets.py, collection_ui.py | 교체 후 SHA-256 재확인, 사이드바 폭과 버전 표시. 동기화 폴더 실사용 재현 필요 |
| 2026-12-18 | 하위 폴더 표시와 선택 화살표 | library.py, soundvault.py, widgets.py, collection_ui.py | 빈 폴더와 선택 상태 펼침 검사 통과 |
| 2026-12-17 | 메인 화면과 사용법 소개 | README.md 재구성, docs/main-window.png 추가 | 합성 오디오와 가상 경로로 Qt 화면 캡처 및 육안 확인 |
| 2026-12-17 | 새 대화용 진행 기록 부재 | PROGRESS.md, CHANGELOG.md 신설 및 AGENTS.md 관리 규칙 통합 | 소스 대조·테스트 25건 통과. 향후 변경마다 갱신 |
| 2026-12-16 | 저장소 공통 작업 기준 필요 | 78d4758에서 AGENTS.md 추가 | 태그 대비 지침만 변경. 다음 작업부터 적용 |
| 2026-12-16 | 태그만 존재하고 EXE 미게시 | v1.0.0 정식 게시, Windows release 및 updater check 실행. 소스 변경 없음 | 배포·다운로드·교체 성공. 차기 버전 전환 검증 남음 |

## 알려진 제한과 다음 작업

P0은 원본 손상·데이터 유실 위험, P1은 실행 불가·주요 기능 오류, P2는 일반 오류·성능, P3는 UI·편의다. 아래는 확인된 제한과 검증 과제다. 미검증 항목에 실제 장애가 발생했다고 판단하지 않는다.

| 우선순위·상태 | 조건과 재현 | 원인·근거 | 권장 대응과 완료 조건 |
|---|---|---|---|
| **P0 예방 · 첫 권장 작업** | 임시 WAV에 태그·메모·즐겨찾기·컬렉션을 지정하고 백업한 뒤 이름 변경 → 재스캔 → 기존 기록 확인 | 경로가 키여서 삭제 확정 시 연결도 정리된다. README에 명시된 동작이며 자동 승계는 없다. library.py, projects.py | test_audiovault.py에서 경로 변경과 접근 불가를 구분해 검사한다. 백업 복원과 원래 경로 복귀 후 기록 유지, 원본 해시 불변을 확인한다. 실제 사용자 파일 금지 |
| P1 검증 대기 | 다음 정식판이 게시되면 v1.1.0에서 확인 → 업데이트 → 재시작 | 실사용 전환 미검증. about.py, updater.py | 격리된 Windows 프로필에서 기존 DB·INI 및 백업, 새 버전 표시와 중복 안내 없음을 확인한다. 검사용 정식판을 임의 게시하지 않는다 |
| P2 측정 필요 | 대규모 DB에서 여러 단어 검색과 정렬 반복 | library.py의 문자열 식과 전체 건수 조회가 비용 후보이며 병목은 미확정 | 아래 합성 검사와 실제 규모의 익명 데이터로 지연·정확도를 비교한다. 결과가 같고 측정 자료가 남으면 완료 |
| P3 검증 대기 | 긴 한글명으로 글자 크기와 상세 패널 상태 변경 | offscreen에서 실제 Windows 배율 차이를 확인할 수 없다. widgets.py, audiovault.py | Windows에서 13~18px로 검사하고 잘림·겹침 여부를 기록한다. 확인된 결함만 수정한다 |

**요청과 제안 구분** — 사용자가 요청한 배포·검증 및 이번 문서 관리 체계 외에 추가로 확정된 개발 작업은 없다. 위 후속 검사는 Codex 제안이다. 이동 시 자동 재연결 여부와 방식은 결정 대기이며, 동명 파일을 추정 연결하지 않는다. 이전 클라우드 환경 삭제나 다른 저장소의 공개 범위 변경은 실행 여부가 확인되지 않았다.

## Windows 개발·실행·배포

Python Launcher와 Python 3.12 x64를 준비하고 저장소 루트 PowerShell에서 필요한 명령을 선택한다. 별도 Debug/Release 구성은 없다. 디버깅은 소스 실행, 배포는 패키징으로 구분한다.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --only-binary=:all: -r requirements.txt
& $py audiovault.py
# 자동 설치 및 실행을 한 번에 하려면
.\AudioVault.cmd
# 자동화 및 Windows 교체 도구 검사
& $py -m unittest -v
& $py test_windows_install.py
# 폴더 배포본과 단일 EXE 중 선택. 두 명령 모두 테스트를 먼저 실행한다.
.\AudioVault.cmd build
.\AudioVault.cmd portable
```

폴더 빌드는 `dist\AudioVault\AudioVault.exe`, 단일 빌드는 `dist\AudioVault.exe`를 만든다. 정식 배포 요청이 있을 때만 [배포 절차](AGENTS.md#공개-저장소와-배포)에 따라 버전과 태그 커밋을 확인하고 다음 명령을 사용한다. 실제 태그와 릴리스 노트를 준비한 뒤 실행한다.

```powershell
$tag = & $py -c "import updater; print('v' + updater.VERSION)"
gh release create $tag --draft --verify-tag --title "AudioVault $tag" --notes (Read-Host "릴리스 노트")
gh workflow run windows-release.yml --ref main -f tag=$tag
gh run list --workflow windows-release.yml
```

태그 푸시만으로 빌드되지 않는다. 초안에서 수동 실행한 validate → test → package → publish와 첨부 파일을 확인하고 성공한 경우에만 정식 게시한다. EXE가 첨부된 초안은 게시 시 재빌드하지 않는다. 기존 릴리스 수동 실행은 같은 이름의 파일을 덮어쓰지 않는다.

### 임시 DB 검색 성능 재측정

전용 벤치마크는 없다. 아래는 위 가상 환경에서 실행하는 일회성 검색 측정이다. 파일 스캔·UI·오디오 출력 시간은 포함하지 않는다.

```powershell
@'
import tempfile, time, statistics
from pathlib import Path
import library
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "test.db"
    library.setup(path)
    db = library.connect(path)
    try:
        db.execute("INSERT INTO roots VALUES ('demo')")
        db.executemany("INSERT INTO files(path,root,name) VALUES (?,'demo',?)",
                       ((f"demo/clip{i}.wav", f"clip{i}.wav") for i in range(100000)))
        db.commit()
        times = []
        for _ in range(5):
            start = time.perf_counter()
            rows, count, page = library.search(db, "clip99")
            times.append((time.perf_counter() - start) * 1000)
            assert count == 1111 and len(rows) == 300 and page == 0
        print(round(statistics.median(times), 1), "ms")
    finally:
        db.close()
'@ | & $py -
```

## 최근 검증

- **2026-12-19 · v1.1.5** — README.md와 docs/main-window.png 갱신. 가상 경로와 PNG 메타데이터 확인. [Windows release](https://github.com/u987412365/AudioVault/actions/runs/50467299405)의 필수 자동 테스트·빌드·교체·기동·업로드 성공. 최신 정식 릴리스와 다운로드한 x64 EXE의 크기(90,908,687바이트)·SHA-256 일치 확인. 사용자 PC의 v1.1.4 → v1.1.5 실제 업데이트는 미확인.

- **2026-12-19 · v1.1.4** — 초안 조회 실패 후 48acace에서 권한이 필요한 확인 단계만 분리했다. [Windows release](https://github.com/u987412365/AudioVault/actions/runs/50466044095)에서 태그 ac1be89의 필수 테스트 28건, Windows x64 단일 EXE 빌드, 아이콘 10개, 격리 교체·기동·종료 및 초안 업로드 통과. 정식 게시 후 최신 버전 판정과 다운로드한 AudioVault.exe의 PE x64, 90,908,628바이트 및 SHA-256 일치 확인. 실제 Windows GUI 조작과 청취, 차기 버전으로의 실전 업데이트는 미검증.

- **2026-12-19 · 배포 전 로컬 검사** — Linux Qt offscreen 관련 unittest 14건 통과. 제목·아이콘, Music 선택·검색·필터, 구버전 세션·단축키, 임시 WAL DB와 INI 이전, 태그·즐겨찾기·폴더 규칙, 실패·재시도·충돌 및 백업 복원 확인. 별도 합성 파일 분류, PyInstaller 인자와 업데이트 환경 변수 연결도 확인했다. `build_windows.py onefile` 1회 시도는 pefile 부재로 중단됐다. 이후 위 Windows Actions에서 빌드와 교체·기동을 검증했다. 전체 회귀·성능 검사는 범위에서 제외했다.

- **2026-12-18 · v1.1.3** — Qt offscreen 하단 바와 업데이트 관련 테스트 2건 통과. 긴 한글명, 13~18px, 상세 패널 열기·닫기에서 여러 페이지·단일 결과·빈 결과 전환 시 높이와 재생 버튼 위치 유지 확인. 첫 빌드에서 외부 제목 감지 실패 후 3b1d509에서 폼 직접 검사로 변경. [Windows release](https://github.com/u987412365/AudioVault/actions/runs/50401278447)에서 안내 표시·닫기 차단·자동 해제, 교체·기동·업로드 성공. EXE 90,906,945바이트와 SHA-256, 버전 판정 검증 완료.

- **2026-12-18 · v1.1.2** — Qt offscreen 관련 테스트 2건 통과. 긴 한글 파일명, 글자 크기 13~18px, 상세 패널 열기·닫기에서 로고와 검색창 간격 30px 및 두 조절바 마우스 오버 전후 이미지 일치 확인. 격자 아이콘 렌더링 확인. [Windows release](https://github.com/u987412365/AudioVault/actions/runs/50360213681) 빌드·교체·기동·업로드 성공. EXE 90,905,377바이트와 SHA-256, 버전 판정 검증 완료.

- **2026-12-18 · v1.1.1** — Qt offscreen 테스트 2건 통과. 긴 한글 파일명과 13~18px, 상세 패널 열기·닫기에서 제목과 배치, 조절바 마우스 오버 전후 이미지 일치 확인. [Windows release](https://github.com/u987412365/AudioVault/actions/runs/50358557499) 빌드·교체·기동·제목 확인 및 업로드 성공. EXE 90,905,932바이트와 SHA-256, 버전 판정 검증 완료.

- **2026-12-18 · v1.1.0** — 업데이트 및 화면 관련 5건 통과. Qt offscreen 긴 한글 파일명, 13~18px, 상세 패널 양쪽 상태 확인. [Windows release](https://github.com/u987412365/AudioVault/actions/runs/50355471017) 테스트·빌드·교체·기동·업로드 성공. EXE 90,905,322바이트와 SHA-256 및 버전 판정 검증 완료. Windows 동기화 폴더의 간헐적 PKG 오류는 직접 재현하지 못했다.

- **2026-12-18 · v1.0.1** — Qt offscreen에서 하위 폴더 DB 업그레이드·복원, 드롭과 선택 화살표, 정렬 유지, 삭제 처리, 컬렉션 진입점 5건 통과. [Windows release](https://github.com/u987412365/AudioVault/actions/runs/50348115537) 테스트·빌드·교체·기동·업로드 성공. EXE 90,904,061바이트와 SHA-256 일치, 두 버전의 업데이트 판정 확인. 실제 Windows 수동 조작은 미검증.

- **2026-12-17 · main 365c42c 기준** — Linux Qt offscreen에서 예시 라이브러리와 파형을 확인했다. 문서 변경으로 Windows 빌드와 단위 테스트는 재실행하지 않았다.

- **2026-12-17 · main 78d4758** — Linux Python 3.12, 임시 HOME·LOCALAPPDATA, Qt offscreen에서 `python -m unittest -v` 실행. 25건 모두 통과(15.604초), 실패·오류·건너뜀 0건. Qt 플랫폼 미지원 메시지 47회(크기 힌트 33, 창 올리기 7, 키보드 가로채기 7). 합성 10만 행에서 clip99 검색 5회 중앙값 53.2ms, 매회 1,111건 일치, 첫 페이지 300건. 현 시점 Windows 빌드·수동 UI·청취·물리 장치·실제 대용량 스캔은 미실시다. 빌드 경고 수는 해당 없음.
- **2026-12-16 · v1.0.0 35f4914** — [Windows release](https://github.com/u987412365/AudioVault/actions/runs/49875083960)에서 테스트·x64 빌드·격리 폴더 교체 후 앱 창 기동과 종료·업로드 성공. [Windows updater check](https://github.com/u987412365/AudioVault/actions/runs/49875070708)도 성공했다. 실패 작업 0개, 빌드 경고 총수는 미집계. 당시 실제 다운로드 90,903,615바이트, SHA-256과 PE x64 확인. 구버전 번호를 모의한 확인·다운로드와 Windows 교체를 따로 검증했다. v0.x 설치본에서 직접 자동 전환한 결과는 아니다.
