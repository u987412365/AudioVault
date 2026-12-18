# Changelog

SoundVault의 주요 변경 사항을 기록합니다. [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/) 형식과 [Semantic Versioning](https://semver.org/lang/ko/)을 따릅니다. 날짜는 GitHub 게시일(UTC) 기준입니다.

## [Unreleased]

### Added

### Changed

### Deprecated

### Removed

### Fixed

### Security

## [1.0.1] - 2026-12-18

### Fixed

- 폴더를 추가하거나 다시 스캔하면 오디오가 없는 하위 폴더도 사이드바에 표시됩니다.
- 폴더와 컬렉션을 선택해도 하위 항목을 펼치고 접는 화살표가 보입니다.

## [1.0.0] - 2026-12-16

공식 저장소에서 확인되는 첫 정식 배포입니다. 이전 버전별 도입 시점이 불분명한 기능은 이 배포본의 제공 범위로 기록합니다.

### Added

- Windows 10·11 x64용 단일 실행 파일과 GitHub Actions 기반 테스트·빌드·배포 절차를 제공합니다.
- 어두운 테마의 화면에서 폴더 트리, 자연 정렬 파일 목록, 상세 정보, 파형 플레이어를 함께 사용합니다. 글꼴과 단축키를 설정하고 마지막 탐색 상태를 복원할 수 있습니다.
- 폴더를 재귀적으로 스캔해 SQLite에 음원 정보를 저장합니다. 재스캔 시 변경이 없는 정상 파일의 재분석을 생략하고 접근할 수 없는 드라이브의 기록을 보존합니다.
- 파일 경로·태그·메모에서 여러 단어를 검색하고 분류·길이·즐겨찾기·최근 재생 등으로 좁힐 수 있습니다. 결과를 300개씩 표시합니다.
- WAV, MP3, FLAC, OGG, AIFF, AIF와 MP4 첫 오디오 트랙을 지원합니다. 파형 확대와 위치 이동, 자동 재생, 음량 조절과 파일 전체 반복을 제공합니다.
- 폴더 기본 분류, 태그, 메모, 계층형 가상 컬렉션과 내보내기를 지원합니다. 라이브러리 기록을 별도 파일로 백업하고 복원할 수 있습니다.

### Changed

- 기존 DB를 열 때 누락된 메모 열을 추가하고, 기존 두 분류용 폴더 규칙을 BGM·SFX·AMB·Voice에 맞춰 이전합니다.
- v0.x 사용자는 처음 한 번 EXE를 수동 교체합니다. 이후 앱에서 공식 저장소의 최신 정식판을 확인하고 업데이트하거나 해당 버전을 건너뛸 수 있습니다.

### Security

- 업데이트 시 다운로드 주소와 크기, SHA-256을 검증하고 실행 파일 교체 전에 라이브러리와 설정을 백업합니다.

[Unreleased]: https://github.com/u987412365/SoundVault/compare/v1.0.1...main
[1.0.1]: https://github.com/u987412365/SoundVault/releases/tag/v1.0.1
[1.0.0]: https://github.com/u987412365/SoundVault/releases/tag/v1.0.0
