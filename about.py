"""Version information and interactive Windows updates."""

import shutil
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

from PySide6 import QtCore as C
from PySide6 import QtGui as G
from PySide6 import QtWidgets as W

import library
import updater
from updater import URL, VERSION
from widgets import ASSETS, Preferences, label


def compare_release(tag):
    try:
        if updater.newer(tag):
            return f"새 버전 {tag}을 사용할 수 있습니다."
    except ValueError as exc:
        return str(exc)
    return "최신 버전을 사용 중입니다."


class UpdateDialog(W.QDialog):
    def __init__(self, owner, release):
        super().__init__(owner)
        self.setWindowTitle("AudioVault 업데이트")
        self.setWindowFlags(C.Qt.Dialog | C.Qt.CustomizeWindowHint | C.Qt.WindowTitleHint)
        self.setWindowModality(C.Qt.ApplicationModal)
        self.resize(520, 380)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(label(f"AudioVault  v{VERSION} → {release.tag}", "heading"))
        layout.addWidget(W.QLabel(f"업데이트 내용  ·  {release.size / 1048576:.1f} MB"))
        notes = W.QPlainTextEdit()
        notes.setReadOnly(True)
        notes.setPlainText(release.notes or "등록된 변경 내용이 없습니다.")
        notes.setVerticalScrollBarPolicy(C.Qt.ScrollBarAlwaysOn)
        layout.addWidget(notes, 1)
        self.status = W.QLabel("계속 사용하려면 업데이트하세요. 라이브러리와 설정을 백업한 뒤 자동으로 다시 시작합니다.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(C.Qt.PlainText)
        layout.addWidget(self.status)
        self.progress = W.QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        row = W.QHBoxLayout()
        layout.addLayout(row)
        row.addStretch()
        self.exit_button = W.QPushButton("프로그램 종료")
        self.exit_button.hide()
        row.addWidget(self.exit_button)
        self.install_button = W.QPushButton("업데이트")
        self.install_button.setObjectName("primary")
        self.install_button.setDefault(True)
        row.addWidget(self.install_button)

    def reject(self):
        pass  # Escape must not dismiss a required update.

    def closeEvent(self, event):
        event.ignore()


class Updates(C.QObject):
    message = C.Signal(str)
    progress = C.Signal(int)

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.dialog = None
        self.busy = False
        self.cancelled = threading.Event()
        self.portable = (
            sys.platform == "win32"
            and getattr(sys, "frozen", False)
            and Path(sys._MEIPASS).parent != Path(sys.executable).parent
        )

    def startup(self):
        if self.portable:
            self.check()

    def check(self):
        if self.busy:
            return
        self.busy = True
        self.message.emit("최신 릴리스 확인 중…")

        def checked(release, error):
            self.busy = False
            if error:
                self.message.emit("확인 실패 · " + error)
                return
            if not release:
                self.message.emit("최신 버전을 사용 중입니다.")
                return
            self.message.emit(compare_release(release.tag))
            if not self.portable:
                self.message.emit(
                    "새 버전이 있습니다. 최신 릴리스에서 AudioVault.exe를 받으세요."
                )
                return
            self.offer(release)

        self.owner.submit(updater.latest, checked)

    def offer(self, release):
        self.busy = True
        # Let existing modal editors finish before blocking the main window.
        modal = W.QApplication.activeModalWidget()
        if modal and not isinstance(modal, Preferences):
            C.QTimer.singleShot(200, self, lambda: self.offer(release) if not self.owner.closed else None)
            return
        self.dialog = UpdateDialog(modal or self.owner, release)
        if modal:
            self.dialog.status.setText(self.dialog.status.text() + " 저장하지 않은 설정은 취소됩니다.")
        self.dialog.install_button.clicked.connect(lambda: self.install(release))
        self.dialog.exit_button.clicked.connect(self.exit_app)
        self.dialog.show()

    def exit_app(self):
        parent = self.dialog.parentWidget()
        self.dialog.hide()
        if isinstance(parent, Preferences):
            parent.reject()
        self.dialog = None
        self.owner.close()

    def install(self, release):
        dialog = self.dialog
        dialog.install_button.setEnabled(False)
        dialog.exit_button.hide()
        if self.owner.scanning or self.owner.pool.activeThreadCount():
            dialog.status.setText("진행 중인 작업이 끝나면 다운로드를 시작합니다.")
            C.QTimer.singleShot(200, self, lambda: self.install(release))
            return
        target = Path(sys.executable)
        dialog.status.setText("업데이트 다운로드 및 검증 중…")
        dialog.progress.setValue(0)
        dialog.progress.show()
        self.progress.connect(dialog.progress.setValue)

        def ready(staged, error):
            self.progress.disconnect(dialog.progress.setValue)
            try:
                if error:
                    raise OSError(error)
                dialog.status.setText("라이브러리와 설정을 백업하고 다시 시작합니다…")
                self.owner.save_memo()
                self.owner.save_state()
                if self.owner.settings.status() != C.QSettings.NoError:
                    raise OSError("설정을 저장할 수 없습니다.")
                backup = Path(
                    tempfile.mkdtemp(
                        dir=self.owner.path.parent, prefix=f"backup-{VERSION}-"
                    )
                )
                library.backup(self.owner.db, backup / "library.sqlite3")
                shutil.copy2(self.owner.settings.fileName(), backup / "library.ini")
                updater.launch_installer(target, staged, release.digest)
                staged = None
                self.exit_app()
            except (OSError, sqlite3.Error) as exc:
                dialog.progress.hide()
                dialog.status.setText(f"업데이트 실패 · {exc}\n다시 시도하거나 종료 후 최신 EXE를 직접 설치하세요.")
                dialog.install_button.setText("다시 시도")
                dialog.install_button.setEnabled(True)
                dialog.exit_button.show()
            finally:
                if staged:
                    shutil.rmtree(staged.parent, ignore_errors=True)

        self.owner.submit(
            lambda: updater.download(
                release, target, self.cancelled, self.progress.emit
            ),
            ready,
        )


def add_about(dialog, form):
    logo = W.QLabel()
    logo.setPixmap(G.QIcon(str(ASSETS / "AudioVault.ico")).pixmap(64, 64))
    logo.setAlignment(C.Qt.AlignCenter)
    form.addRow(logo)
    title = label("AudioVault  v" + VERSION, "heading")
    title.setAlignment(C.Qt.AlignCenter)
    form.addRow(title)
    status = label("시작할 때 새 버전을 확인합니다. 새 버전이 있으면 업데이트가 필요합니다.", "count")
    status.setTextFormat(C.Qt.PlainText)
    status.setWordWrap(True)
    form.addRow(status)
    dialog.owner.updates.message.connect(status.setText)
    check = W.QPushButton("업데이트 확인")
    check.clicked.connect(lambda: dialog.owner.updates.check())
    form.addRow(check)
    for name, suffix in [
        ("최신 릴리스 열기", "/releases/latest"),
        ("GitHub 저장소", ""),
        ("라이선스 및 오픈소스 정보", "/blob/main/README.md#오픈소스-라이선스"),
    ]:
        button = W.QPushButton(name)
        button.clicked.connect(
            lambda checked=False, path=suffix: G.QDesktopServices.openUrl(
                C.QUrl(URL + path)
            )
        )
        form.addRow(button)
