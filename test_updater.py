import hashlib
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6 import QtWidgets as W, QtCore as C
from PySide6.QtTest import QTest

import updater
from audiovault import Window


class UpdatesTest(unittest.TestCase):
    def setUp(self):
        self.payload = b"MZ test fixture"
        self.asset = {
            "name": "AudioVault.exe",
            "state": "uploaded",
            "size": len(self.payload),
            "digest": "sha256:" + hashlib.sha256(self.payload).hexdigest(),
            "browser_download_url": updater.URL
            + "/releases/download/v9.0.0/AudioVault.exe",
        }
        self.data = {"tag_name": "v9.0.0", "assets": [self.asset]}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.target = self.root / "테스트 & AudioVault.exe"
        self.target.write_bytes(b"original")

    def test_release(self):
        with patch(
            "urllib.request.urlopen",
            return_value=io.BytesIO(json.dumps(self.data).encode()),
        ) as fetch:
            self.assertEqual(updater.latest().tag, "v9.0.0")
            self.assertEqual(fetch.call_args.args[0].full_url, updater.API)
        for change in (
            {"prerelease": True},
            {"draft": True},
            {"tag_name": "v" + updater.VERSION},
            {"tag_name": "v0.1.1"},
        ):
            self.assertIsNone(updater.parse_release(self.data | change))
        for change in (
            {"state": "new"},
            {"name": "files.zip"},
            {"digest": None},
            {"browser_download_url": "https://example.org/fake.exe"},
        ):
            with self.assertRaises(ValueError):
                updater.parse_release(self.data | {"assets": [self.asset | change]})

    def test_download(self):
        release = updater.parse_release(self.data)
        cancelled = threading.Event()
        progress = []

        def download(data):
            stream = io.BytesIO(data)
            stream.geturl = lambda: release.url
            with patch("urllib.request.urlopen", return_value=stream):
                return updater.download(
                    release, self.target, cancelled, progress.append
                )

        for data in (self.payload[:-1], self.payload + b"!", b"x" * len(self.payload)):
            with self.assertRaises(ValueError):
                download(data)
        cancelled.set()
        with self.assertRaises(InterruptedError):
            download(self.payload)
        self.assertEqual(list(self.root.iterdir()), [self.target])
        cancelled.clear()
        self.assertEqual(download(self.payload).read_bytes(), self.payload)
        self.assertEqual(progress[-1], 100)
        self.assertEqual(self.target.read_bytes(), b"original")

    def test_preferences_and_install(self):
        app = W.QApplication.instance() or W.QApplication([])
        window = Window(self.root / "library.sqlite3")
        self.addCleanup(window.close)
        window.pool.waitForDone()
        app.processEvents()
        updates = window.updates
        updates.portable = True
        release = updater.parse_release(self.data)

        def submit(fn, done):
            done(fn(), None)

        with (
            patch.object(window, "submit", submit),
            patch("updater.latest", return_value=release) as latest,
            patch.object(updates, "offer") as offer,
        ):
            window.settings.setValue("checkUpdates", False)
            updates.startup()
            latest.assert_called_once()
            offer.assert_called_once_with(release)
            window.settings.setValue("skipVersion", release.tag)
            updates.startup()
            self.assertEqual(offer.call_count, 2)

        from widgets import Preferences
        window.show()
        prefs = Preferences(window, window.keys, True)
        prefs.setModal(True)
        prefs.show()
        app.processEvents()
        updates.offer(updater.Release(release.tag, release.size, release.digest, "변경 사항\n" * 100))
        app.processEvents()
        dialog = updates.dialog
        self.assertFalse(dialog.windowFlags() & C.Qt.WindowCloseButtonHint)
        self.assertGreater(dialog.findChild(W.QPlainTextEdit).verticalScrollBar().maximum(), 0)
        QTest.keyClick(dialog, C.Qt.Key_Escape)
        self.assertFalse(dialog.close())
        self.assertFalse(window.close())
        self.assertTrue(dialog.isVisible())
        with patch.object(window, "submit") as pending:
            dialog.install_button.click()
            self.assertFalse(dialog.close())
            self.assertFalse(window.close())
            pending.call_args.args[1](None, "network")
            self.assertTrue(dialog.install_button.isEnabled())

        with patch.object(window, "submit", submit):
            staged = self.root / "stage" / "AudioVault.exe"
            staged.parent.mkdir()
            staged.write_bytes(self.payload)
            with (
                patch("sys.executable", str(self.target)),
                patch("updater.download", return_value=staged),
                patch("updater.launch_installer") as launch,
            ):
                dialog.install_button.click()
                launch.assert_called_once_with(self.target, staged, release.digest)
            self.assertFalse(prefs.isVisible())
            self.assertTrue(window.closed)
            backup = next(self.root.glob("backup-*"))
            self.assertTrue((backup / "library.ini").is_file())
            self.assertTrue((backup / "library.sqlite3").is_file())
