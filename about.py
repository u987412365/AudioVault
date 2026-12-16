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
from widgets import ASSETS, AutoSwitch, label


def compare_release(tag):
    try:
        if updater.newer(tag):
            return f"새 버전 {tag}을 사용할 수 있습니다."
    except ValueError as exc:
        return str(exc)
    return "최신 버전을 사용 중입니다."


class Updates(C.QObject):
    message = C.Signal(str)
    progress = C.Signal(int)

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.busy = False
        self.cancelled = threading.Event()
        self.portable = (
            sys.platform == "win32"
            and getattr(sys, "frozen", False)
            and Path(sys._MEIPASS).parent != Path(sys.executable).parent
        )

    def startup(self):
        if self.portable and self.owner.settings.value("checkUpdates", True, type=bool):
            self.check(automatic=True)

    def check(self, automatic=False):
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
            if automatic and (
                self.owner.settings.value("skipVersion") == release.tag
                or not self.owner.settings.value("checkUpdates", True, type=bool)
            ):
                return
            if not self.portable:
                self.message.emit(
                    "새 버전이 있습니다. 최신 릴리스에서 SoundVault.exe를 받으세요."
                )
                return
            self.offer(release)

        self.owner.submit(updater.latest, checked)

    def offer(self, release):
        parent = W.QApplication.activeModalWidget() or self.owner
        box = W.QMessageBox(parent)
        box.setWindowTitle("SoundVault 업데이트")
        box.setTextFormat(C.Qt.PlainText)
        box.setText(f"SoundVault  v{VERSION} → {release.tag}")
        box.setInformativeText(
            f"{release.size / 1048576:.1f} MB · 다운로드 후 라이브러리와 설정을 백업하고 다시 시작합니다.\n설정 창에서 저장하지 않은 변경은 취소됩니다."
        )
        if release.notes:
            box.setDetailedText(release.notes)
        install = box.addButton("업데이트", W.QMessageBox.AcceptRole)
        skip = box.addButton("이 버전 건너뛰기", W.QMessageBox.ActionRole)
        later = box.addButton("나중에", W.QMessageBox.RejectRole)
        box.setDefaultButton(later)
        box.exec()
        if box.clickedButton() == skip:
            self.owner.settings.setValue("skipVersion", release.tag)
        elif box.clickedButton() == install:
            if self.owner.scanning or self.owner.pool.activeThreadCount():
                W.QMessageBox.information(
                    parent, "업데이트", "작업 완료 후 설정 → 정보에서 다시 확인하세요."
                )
                return
            if parent is not self.owner:
                parent.reject()
            self.install(release)

    def install(self, release):
        target = Path(sys.executable)
        self.busy = True
        self.cancelled.clear()
        dialog = W.QProgressDialog(
            "SoundVault 다운로드 중…", "취소", 0, 100, self.owner
        )
        dialog.setWindowTitle("업데이트")
        dialog.setWindowModality(C.Qt.ApplicationModal)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.canceled.connect(self.cancelled.set)
        self.progress.connect(dialog.setValue)
        dialog.show()

        def ready(staged, error):
            self.busy = False
            self.progress.disconnect(dialog.setValue)
            dialog.hide()
            dialog.deleteLater()
            try:
                if self.cancelled.is_set():
                    return
                if error:
                    raise OSError(error)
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
                self.owner.close()
            except (OSError, sqlite3.Error) as exc:
                W.QMessageBox.warning(
                    self.owner,
                    "업데이트 실패",
                    f"{exc}\n최신 릴리스에서 직접 내려받을 수 있습니다.",
                )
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
    logo.setPixmap(G.QIcon(str(ASSETS / "SoundVault.ico")).pixmap(64, 64))
    logo.setAlignment(C.Qt.AlignCenter)
    form.addRow(logo)
    title = label("SoundVault  v" + VERSION, "heading")
    title.setAlignment(C.Qt.AlignCenter)
    form.addRow(title)
    dialog.check_updates = AutoSwitch("시작할 때 업데이트 확인")
    dialog.check_updates.setProperty("aligned", True)
    dialog.check_updates.setChecked(
        dialog.owner.settings.value("checkUpdates", True, type=bool)
    )
    form.addRow(dialog.check_updates)
    status = label("새 버전이 있으면 설치 전에 알려드립니다.", "count")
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
