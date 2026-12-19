import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
from PySide6.QtTest import QTest

import library as lib
import projects
from audio import Player, waveform
from audiovault import STYLE, W, Window, configure_fonts


class Suite(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "오디오"
        self.root.mkdir()
        self.path = self.root / "숲속_빗소리.wav"
        self.data = np.sin(np.arange(48000) * 0.1) * 0.5
        sf.write(self.path, self.data, 48000)
        self.database = self.root.parent / "test.db"

    def test_legacy_directory(self):
        base = self.root.parent
        old = base / "SoundVault"
        old.mkdir()
        source = old / "library.sqlite3"
        lib.setup(source)
        db = lib.connect(source)
        self.addCleanup(db.close)
        root = lib.register(db, self.root)
        lib.scan(db, root)
        with db:
            db.execute("UPDATE files SET kind='BGM',tags='BGM',memo='SoundVault',fav=1")
            db.execute("INSERT INTO rules VALUES(?, 'BGM')", (root,))
        self.assertGreater(Path(str(source) + "-wal").stat().st_size, 0)
        ini = old / "library.ini"
        ini.write_bytes(b"[General]\nscale=110%")
        target = base / "AudioVault"
        with patch("library.shutil.copyfile", side_effect=OSError("full")):
            with self.assertRaises(OSError):
                lib.data_directory(base)
        self.assertFalse(target.exists())
        self.assertEqual(lib.search(db, kind="Music", mode=1)[1], 1)
        self.assertEqual(lib.data_directory(base), target)
        self.assertEqual((target / ini.name).read_bytes(), ini.read_bytes())
        new = lib.connect(target / source.name)
        self.addCleanup(new.close)
        row = lib.search(new, kind="Music", root=root, mode=1)[0][0]
        self.assertEqual((row["path"], row["tags"], row["memo"]), (str(self.path), "BGM", "SoundVault"))
        self.assertEqual(lib.display(row)[1], "Music")
        self.assertEqual(new.execute("SELECT path FROM roots").fetchone()[0], root)
        self.assertEqual(dict(new.execute("SELECT * FROM rules"))[root], "BGM")
        lib.classify_folder(new, root, "Voice")
        (target / ini.name).write_bytes(b"new")
        self.assertEqual(lib.data_directory(base), target)
        self.assertEqual((target / ini.name).read_bytes(), b"new")
        self.assertEqual(lib.search(new, kind="Voice")[1], 1)
        self.assertEqual(lib.search(db, kind="Music")[1], 1)

    def test_session_before_collections(self):
        from PySide6 import QtCore as C

        app = W.QApplication.instance() or W.QApplication([])
        lib.setup(self.database)
        db = lib.connect(self.database)
        folder = lib.register(db, self.root)
        lib.scan(db, folder)
        with db:
            db.execute("UPDATE files SET kind='BGM'")
        key = projects.save(db, "게임", None, "#40f2cb")
        projects.link(db, key, [str(self.path)])
        db.close()
        settings = C.QSettings(
            str(self.database.with_suffix(".ini")), C.QSettings.IniFormat
        )
        settings.setValue("keys/BGM 분류", "Alt+1")
        # v0.1.1 saved the current search and track without a collection key.
        state = {
            "search": "빗소리",
            "folder": folder,
            "tag": "",
            "mode": 0,
            "kind": "BGM",
            "limit": 0,
            "order": 0,
            "desc": False,
            "page": 0,
            "track": str(self.path),
            "details": True,
        }
        for extra, expected in [
            ({}, None),
            ({"collection": 999}, None),
            ({"collection": key}, key),
        ]:
            with self.subTest(extra=extra), patch.object(Window, "start") as play:
                settings.setValue("session", state | extra)
                settings.sync()
                w = Window(self.database)
                try:
                    w.show()
                    deadline = time.monotonic() + 5
                    while w.restoring and time.monotonic() < deadline:
                        QTest.qWait(10)
                    self.assertFalse(w.restoring)
                    self.assertEqual(w.tabs.tabText(w.tabs.currentIndex()), "Music")
                    self.assertEqual(w.kind.currentText(), "Music")
                    self.assertEqual(w.keys["Music 분류"], "Alt+1")
                    self.assertEqual(w.collections.active(), expected)
                    self.assertEqual(w.query.text(), "빗소리")
                    self.assertEqual(w.folders.path(), folder)
                    self.assertEqual(w.current["path"], str(self.path))
                    play.assert_not_called()
                finally:
                    w.close()
                    app.processEvents()

    def test_project_storage(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        lib.scan(db, lib.register(db, self.root))
        parent = projects.save(db, "A", None, "#ff8899")
        child = projects.save(db, "B", parent, "#88ff99")
        second = projects.save(db, "C", parent, "#66aaee", before=child)
        self.assertEqual(
            [r["id"] for r in projects.tree(db) if r["parent"] == parent],
            [second, child],
        )
        with self.assertRaises(ValueError):
            projects.save(db, "A", child, "#ff8899", parent)
        for cid in [parent, child]:
            self.assertEqual(projects.link(db, cid, [str(self.path)] * 2), 1)
        self.assertEqual(lib.search(db, collection=parent)[1], 1)
        self.assertEqual(lib.search(db, collection=child, kind="Voice")[1], 0)
        self.assertEqual(lib.search(db, collection=second)[1], 0)
        other = projects.duplicate(db, parent)
        self.assertEqual(lib.search(db, collection=other)[1], 1)
        plan = projects.export_plan(db, parent, False)
        self.assertEqual(len(plan), 2)
        self.assertEqual(len(projects.export_plan(db, parent, True)), 1)
        dest = self.root.parent / "exported"
        projects.export(plan, dest, False)
        self.assertEqual(
            (dest / "B" / self.path.name).read_bytes(), self.path.read_bytes()
        )
        (dest / self.path.name).write_bytes(b"original")
        self.assertIn("건너뜀 2", projects.export(plan, dest, False))
        projects.export(plan, dest, True)
        self.assertEqual((dest / self.path.name).read_bytes(), b"original")
        self.assertTrue((dest / (self.path.stem + " (2).wav")).exists())
        backup = self.root.parent / "backup.db"
        lib.backup(db, backup)
        with db:
            db.execute("DELETE FROM collections WHERE id=?", (parent,))
        self.assertFalse(lib.search(db, collection=child)[1])
        self.assertTrue(self.path.exists())
        lib.restore(db, backup)
        self.assertEqual(lib.search(db, collection=child)[1], 1)
        old = lib.connect(backup)
        with old:
            old.execute("DROP TABLE collection_files")
            old.execute("DROP TABLE collections")
        old.close()
        lib.restore(db, backup)
        self.assertFalse(projects.tree(db))
        self.assertEqual(lib.search(db)[1], 1)
        restored = projects.save(db, "복원", None, "#aabbcc")
        projects.link(db, restored, [str(self.path)])
        with db:
            db.execute("DELETE FROM files")
        self.assertEqual(
            db.execute("SELECT count(*) FROM collection_files").fetchone()[0], 0
        )

    def test_project_entry_points(self):
        from unittest.mock import Mock

        from PySide6 import QtCore as C

        app = W.QApplication.instance() or W.QApplication([])
        lib.setup(self.database)
        db = lib.connect(self.database)
        sf.write(self.root / "두번째.wav", self.data, 48000)
        lib.scan(db, lib.register(db, self.root))
        ids = [
            projects.save(db, n, None, "#66ccbb") for n in ("드래그", "메뉴", "상세")
        ]
        db.close()
        w = Window(self.database)
        self.addCleanup(w.close)
        w.resize(1500, 900)
        w.auto.setChecked(False)
        w.show()

        def wait(fn):
            start = time.monotonic()
            while not fn():
                QTest.qWait(10)
                self.assertLess(time.monotonic() - start, 5)

        wait(lambda: len(w.rows) == 2)
        w.table.selectAll()
        app.processEvents()
        tree = w.collections
        event = Mock()
        event.source.return_value = w.table
        event.position.return_value = C.QPointF(
            tree.visualItemRect(tree.nodes[ids[0]]).center()
        )
        tree.dragEnterEvent(event)
        tree.dragMoveEvent(event)
        tree.dropEvent(event)
        event.accept.assert_called_once()
        menu = w.build_file_menu(w.selected())
        sub = next(a for a in menu.actions() if a.text() == "컬렉션에 추가")
        next(a for a in sub.menu().actions() if a.text() == "메뉴").trigger()

        def choose():
            menu = app.activePopupWidget()
            menu.close()
            next(a for a in menu.actions() if a.text() == "상세").trigger()

        C.QTimer.singleShot(20, choose)
        w.member_add.click()
        for cid in ids:
            self.assertEqual(lib.search(w.db, collection=cid)[1], 2)
        self.assertEqual(w.members.count(), 3)

        def fill_name():
            form = app.activeModalWidget()
            form.findChild(W.QLineEdit).setText("하위")
            form.accept()

        C.QTimer.singleShot(20, fill_name)
        tree.edit_project(parent=ids[0])
        self.assertIn("드래그 / 하위", tree.labels.values())
        tree.setCurrentItem(tree.nodes[ids[0]])
        tree.link(ids[0], [str(self.path)], True)
        wait(lambda: len(w.rows) == 1)
        self.assertEqual(w.heading.text(), "드래그")
        self.assertTrue(self.path.exists())
        self.assertFalse(w.sort_reset.isEnabled())
        w.sort(1)
        self.assertTrue(w.sort_reset.isEnabled())
        self.assertEqual(w.table.item(0, 6).toolTip(), str(self.root))

        option = W.QStyleOptionViewItem()
        w.table.itemDelegateForColumn(6).initStyleOption(
            option, w.table.model().index(0, 6)
        )
        self.assertEqual(option.text, str(self.root))
        self.assertEqual(option.textElideMode, C.Qt.ElideLeft)
        from updater import VERSION
        self.assertEqual(w.windowTitle(), f"AudioVault v{VERSION}")
        self.assertFalse(any(label.text() == "v" + VERSION for label in w.findChildren(W.QLabel)))
        self.assertGreaterEqual(w.query.x() - w.logo.geometry().right() - 1, 24)
        for handle, cursor in [
            (w.body.handle(1), C.Qt.SplitHCursor),
            (w.side_split.handle(1), C.Qt.SplitVCursor),
            (w.side_split.handle(2), C.Qt.SplitVCursor),
        ]:
            QTest.mouseMove(w.logo, w.logo.rect().center())
            normal = handle.grab().toImage()
            QTest.mouseMove(handle, handle.rect().center())
            self.assertEqual(handle.cursor().shape(), cursor)
            self.assertEqual(handle.grab().toImage(), normal)
        before = w.body.sizes()[0]
        w.body.moveSplitter(before + 60, 1)
        self.assertGreater(w.body.sizes()[0], before)
        w.save_state()
        self.assertEqual(w.settings.value("workspaceSplit"), w.body.saveState())
        sidebar = w.findChild(W.QFrame, "sidebar")
        self.assertEqual(w.repeat.x(), w.main_split.x())
        self.assertEqual(w.status.x(), w.main_split.x())
        self.assertGreater(w.status.y(), w.play.geometry().bottom())
        self.assertGreaterEqual(
            sidebar.mapTo(w, sidebar.rect().bottomLeft()).y(),
            w.status.mapTo(w, w.status.rect().bottomLeft()).y(),
        )
        self.assertGreater(w.edit.y() - w.kind.geometry().bottom(), 6)
        self.assertGreater(w.memo.y() - w.member_add.geometry().bottom(), 6)
        self.assertIn("환경음", w.tabs.tabToolTip(3))
        w.table.selectRow(0)
        self.assertTrue(w.selected())
        w.nav.setCurrentRow(2)
        w.tabs.setCurrentIndex(3)
        w.limit.setCurrentIndex(1)
        w.folders.setCurrentItem(tree_root := w.folders.nodes[str(self.root)])
        self.assertIs(w.folders.currentItem(), tree_root)
        w.query.setText("검색어")
        w.logo.click()
        wait(lambda: len(w.rows) == 2)
        self.assertEqual(w.heading.text(), "전체 사운드")
        self.assertFalse(w.selected())
        self.assertFalse(w.table.currentIndex().isValid())
        self.assertIsNone(w.current)
        self.assertTrue(w.details.isHidden())
        self.assertEqual(w.wave.duration, 0)
        self.assertIsNone(tree.active())
        self.assertEqual(w.folders.path(), "")
        self.assertEqual(w.tags.currentRow(), 0)
        self.assertEqual(w.query.text(), "")
        self.assertEqual((w.tabs.currentIndex(), w.limit.currentIndex()), (0, 0))
        self.assertEqual((w.order, w.desc), (0, False))
        self.assertFalse(w.debounce.isActive())

    def test_submenu_bounds(self):
        from PySide6 import QtCore as C
        from PySide6.QtGui import QIcon

        from audiovault import SideMenu

        app = W.QApplication.instance() or W.QApplication([])
        menu = W.QMenu()
        self.addCleanup(menu.close)
        for i in range(6):
            menu.addAction(str(i))
        child = SideMenu(menu, QIcon(), "컬렉션에 추가")
        short = SideMenu(menu, QIcon(), "기존 파일 일괄 분류")
        short.addAction("Music")
        short.addAction("SFX")
        for i in range(15):
            child.addAction(str(i))
        menu.popup(C.QPoint(40, 40))
        app.processEvents()
        parent = menu.geometry()
        child.popup(parent.bottomRight())
        app.processEvents()
        self.assertFalse(child.geometry().intersects(parent))
        screen = menu.screen().availableGeometry()
        target = menu.mapToGlobal(menu.actionGeometry(child.menuAction()).topLeft())
        offset = child.actionGeometry(child.actions()[0]).top()
        self.assertEqual(
            child.y(), min(target.y() - offset, screen.bottom() + 1 - child.height())
        )
        self.assertLessEqual(child.geometry().bottom(), screen.bottom())
        more = child.actions()[-1].menu()
        self.assertIsNotNone(more)
        items = child.actions()[:-1] + more.actions()
        self.assertEqual([a.text() for a in items], list(map(str, range(15))))
        child.close()
        short.popup(parent.bottomRight())
        app.processEvents()
        target = menu.mapToGlobal(menu.actionGeometry(short.menuAction()).topLeft())
        first = short.mapToGlobal(short.actionGeometry(short.actions()[0]).topLeft())
        self.assertEqual(first.y(), target.y())
        short.close()
        menu.move(parent.x(), screen.bottom() + 1 - parent.height())
        short.popup(menu.geometry().bottomRight())
        app.processEvents()
        self.assertEqual(short.geometry().bottom(), screen.bottom())
        short.close()

    def test_update_comparison(self):
        from about import VERSION, compare_release

        self.assertIn("최신", compare_release("v" + VERSION))
        self.assertIn("최신", compare_release("v0.10.0"))
        major, minor, patch = map(int, VERSION.split("."))
        self.assertIn("새 버전", compare_release(f"v{major}.{minor}.{patch + 1}"))
        self.assertIn("읽지", compare_release("not-a-version"))

    def test_windows_icon(self):
        from PySide6.QtGui import QIcon

        from widgets import ASSETS

        app = W.QApplication.instance() or W.QApplication([])
        icon = QIcon(str(ASSETS / "AudioVault.ico"))
        self.assertTrue({16, 32, 48, 256} <= {s.width() for s in icon.availableSizes()})
        self.assertFalse(icon.pixmap(32, 32).isNull())
        app.processEvents()

    def test_memo_migration_and_backup(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        root = lib.register(db, self.root)
        lib.scan(db, root)
        with db:
            db.execute("ALTER TABLE files DROP COLUMN memo")
            db.execute("UPDATE files SET kind='SFX',fav=1,tags='비'")
        db.close()
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        self.assertEqual(lib.search(db, "비", "SFX", mode=1)[1], 1)
        with db:
            db.execute("UPDATE files SET memo=?", ("성문 앞\n밤 장면",))
        backup = self.root.parent / "library-backup.sqlite3"
        lib.backup(db, backup)
        with self.assertRaises(FileExistsError):
            lib.backup(db, backup)
        with db:
            db.execute("DELETE FROM files")
            db.execute("DELETE FROM roots")
        lib.restore(db, backup)
        self.path.touch()
        lib.scan(db, root)
        self.assertEqual(lib.search(db, "성문 장면", "SFX", tag="비", mode=1)[1], 1)
        bad = lib.connect(backup)
        with bad:
            bad.execute("DELETE FROM roots")
        bad.close()
        with self.assertRaises(ValueError):
            lib.restore(db, backup)
        self.assertEqual(lib.search(db, "성문")[1], 1)

    def test_extended_kind_migration(self):
        db = lib.connect(self.database)
        with db:
            db.execute(
                "CREATE TABLE rules(folder TEXT PRIMARY KEY, kind TEXT CHECK(kind IN ('BGM','SFX')))"
            )
            db.execute("INSERT INTO rules VALUES('old','SFX')")
        db.close()
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        self.assertEqual(
            db.execute("SELECT kind FROM rules WHERE folder='old'").fetchone()[0], "SFX"
        )
        root = lib.register(db, self.root)
        for kind in ("aMb", "VOICE"):
            sf.write(self.root / (kind + "_샘플.wav"), self.data, 48000)
        lib.scan(db, root)
        for kind in ("AMB", "Voice"):
            self.assertEqual(lib.search(db, kind=kind)[1], 1)
            lib.set_rule(db, root, kind)
        self.assertEqual(lib.classify_folder(db, root, "Voice"), 3)
        lib.scan(db, root)
        self.assertEqual(lib.search(db, kind="Voice")[1], 3)

    def test_scan(self):
        for ext in ["ogg", "flac", "mp3", "aiff"]:
            sf.write(self.root / ("BGM_전투." + ext), self.data, 48000)
        (self.root / "bad.wav").write_bytes(b"bad")
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        root = lib.register(db, self.root)
        self.assertEqual(lib.scan(db, root), (6, 0))
        self.assertEqual(lib.search(db, "전투", "Music")[1], 4)
        self.assertEqual(
            db.execute("select count(*) from files where problem<>''").fetchone()[0], 1
        )
        with patch("library.open_audio", wraps=lib.open_audio) as read:
            lib.scan(db, root)
            self.assertEqual(read.call_count, 1)
        with patch("library.os.scandir", side_effect=PermissionError(root)):
            self.assertEqual(lib.scan(db, root), (0, 1))
        rows, count, _ = lib.search(db)
        self.assertEqual(count, 6)
        self.assertTrue(all(row["problem"] for row in rows))
        lib.scan(db, root)
        self.assertFalse(lib.search(db, "숲")[0][0]["problem"])

    def test_deleted_registered_folder(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        folder = self.root.parent / "testBGM"
        folder.mkdir()
        track = folder / "music.wav"
        sf.write(track, self.data, 48000)
        root = lib.register(db, folder)
        sibling = lib.register(db, self.root)
        lib.scan(db, root)
        lib.scan(db, sibling)
        lib.set_rule(db, root, "Music")
        project = projects.save(db, "게임", None, "#40f2cb")
        projects.link(db, project, [str(track), str(self.path)])
        with db:
            db.execute("UPDATE files SET problem='접근 불가' WHERE root=?", (root,))
        track.unlink()
        folder.rmdir()
        lib.scan(db, root, stop=lambda: True)
        self.assertEqual(lib.search(db)[1], 2)
        self.assertEqual(lib.scan(db, root), (0, 0))
        self.assertEqual(
            [r[0] for r in db.execute("SELECT path FROM roots")], [sibling]
        )
        self.assertEqual([r["path"] for r in lib.search(db)[0]], [str(self.path)])
        self.assertEqual(lib.search(db, collection=project)[1], 1)
        self.assertFalse(db.execute("SELECT * FROM rules").fetchall())

    def test_disconnected_parent(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        parent = self.root.parent / "drive"
        folder = parent / "testBGM"
        folder.mkdir(parents=True)
        self.path.rename(folder / self.path.name)
        root = lib.register(db, folder)
        lib.scan(db, root)
        detached = parent.rename(parent.with_name("offline"))
        self.assertEqual(lib.scan(db, root), (0, 1))
        self.assertEqual(lib.search(db)[1], 1)
        detached.rename(parent)
        lib.scan(db, root)
        self.assertFalse(lib.search(db)[0][0]["problem"])

    def test_rescan_removes_only_missing_files(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        root = lib.register(db, self.root)
        lib.scan(db, root)
        project = projects.save(db, "테스트", None, "#40f2cb")
        projects.link(db, project, [str(self.path)])
        with db:
            db.execute("UPDATE files SET problem='접근 불가', tags='이전'")
        folder = self.root / "이동"
        folder.mkdir()
        moved = self.path.rename(folder / self.path.name)
        original = moved.read_bytes()
        lib.scan(db, root, stop=lambda: True)
        self.assertEqual(lib.search(db)[0][0]["tags"], "이전")
        lib.scan(db, root, inventory=([], [PermissionError()]))
        self.assertEqual(lib.search(db, collection=project)[1], 1)
        lib.scan(db, root)
        rows, total, _ = lib.search(db)
        self.assertEqual(total, 1)
        self.assertEqual(rows[0]["path"], str(moved))
        self.assertFalse(rows[0]["problem"])
        self.assertEqual(lib.search(db, collection=project)[1], 0)
        outside = moved.rename(self.root.parent / moved.name)
        lib.scan(db, root)
        self.assertEqual(lib.search(db)[1], 0)
        self.assertEqual(outside.read_bytes(), original)

    def test_mp4(self):
        import av

        path = self.root / "숲 영상.MP4"
        with av.open(str(path), "w", format="mp4") as container:
            stream = container.add_stream("aac", rate=48000)
            stream.layout = "mono"
            frame = av.AudioFrame.from_ndarray(
                self.data.astype("float32")[None, :], format="fltp", layout="mono"
            )
            frame.sample_rate = 48000
            frame.pts = 0
            container.mux(stream.encode(frame))
            container.mux(stream.encode(None))
        with av.open(str(self.root / "무음.mp4"), "w") as container:
            video = container.add_stream("mpeg4", rate=24)
            video.width = video.height = 32
            container.mux(video.encode(av.VideoFrame(32, 32, "yuv420p")))
            container.mux(video.encode(None))
        original = path.read_bytes()
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        lib.scan(db, lib.register(db, self.root))
        row = lib.search(db, "숲 영상")[0][0]
        self.assertEqual(
            (row["ext"], row["subtype"], row["rate"]), ("MP4", "AAC", 48000)
        )
        self.assertAlmostEqual(row["duration"], 1000, delta=1)
        self.assertEqual(lib.search(db, "무음")[0][0]["problem"], "오디오 트랙 없음")
        self.assertGreater(max(waveform(path, lambda: False)), 0.3)
        player = Player()
        self.addCleanup(player.close)
        player.file = lib.open_audio(path)
        player.file.seek(24000)
        out = np.empty((4800, 2), np.float32)
        self.assertFalse(player.fill(out))
        self.assertEqual(player.position, 600)
        self.assertGreater(abs(out).max(), 0.2)
        np.testing.assert_array_equal(out[:, 0], out[:, 1])
        player.loop = True
        player.file.seek(48000)
        self.assertFalse(player.fill(out))
        self.assertEqual(player.position, 100)
        self.assertEqual(original, path.read_bytes())

    def test_audio(self):
        self.assertEqual(lib.clock(62305), "01:02:305")
        self.assertAlmostEqual(max(waveform(self.path, lambda: False)), 0.5, places=3)
        player = Player()
        player.file = sf.SoundFile(self.path)
        self.addCleanup(player.close)
        out = np.empty((50000, 2), np.float32)
        self.assertTrue(player.fill(out))
        np.testing.assert_allclose(out[:48000, 0], self.data * 0.8, atol=0.0001)
        self.assertFalse(out[48000:].any())
        player.loop = True
        player.file.seek(0)
        self.assertFalse(player.fill(out))
        np.testing.assert_array_equal(out[48000:], out[:2000])

    def test_collection_footer_height(self):
        app = W.QApplication.instance() or W.QApplication([])
        lib.setup(self.database)
        db = lib.connect(self.database)
        key = projects.save(db, "빈 컬렉션", None, "#40f2cb")
        sf.write(self.root / ("긴한글파일명" * 8 + ".wav"), self.data, 48000)
        lib.scan(db, lib.register(db, self.root))
        db.close()
        with patch.object(lib, "PAGE", 1):
            w = Window(self.database)
            self.addCleanup(w.close)
            w.resize(1366, 768)
            w.show()

            def geometry(count):
                for _ in range(200):
                    QTest.qWait(10)
                    if w.result_count == count:
                        break
                self.assertEqual(w.result_count, count)
                app.processEvents()
                self.assertEqual(w.nextpage.isVisible(), count > 1)
                return w.status.height(), w.main_split.height(), w.play.y()

            full = geometry(2)
            self.assertGreaterEqual(full[0], w.nextpage.height())
            w.collections.setCurrentItem(w.collections.nodes[key])
            self.assertEqual(geometry(0), full)
            w.collections.setCurrentItem(w.collections.topLevelItem(0))
            self.assertEqual(geometry(2), full)

    def test_pages(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        with db:
            db.executemany(
                "INSERT INTO files(path,name,duration) VALUES(?,?,?)",
                ((str(i), str(i), i) for i in range(601)),
            )
        rows, count, page = lib.search(db, order=3, desc=True, page=2)
        self.assertEqual((len(rows), count, page, rows[0]["duration"]), (1, 601, 2, 0))
        self.assertEqual(lib.search(db, limit_ms=30)[1], 31)

    def test_subfolder_upgrade(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        root = lib.register(db, self.root)
        db.execute("DROP TABLE subfolders")
        backup = self.root.parent / "old.db"
        lib.backup(db, backup)
        db.close()
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        empty = self.root / "empty"
        empty.mkdir()
        def count():
            return db.execute("SELECT count(*) FROM subfolders").fetchone()[0]
        lib.scan(db, root)
        self.assertEqual(count(), 1)
        lib.scan(db, root, inventory=([], [PermissionError()]))
        self.assertEqual(count(), 1)
        lib.restore(db, backup)
        self.assertEqual(count(), 0)
        lib.scan(db, root)
        empty.rmdir()
        lib.scan(db, root)
        self.assertEqual(count(), 0)

    def test_folder_order_persistence(self):
        from unittest.mock import Mock

        from PySide6 import QtCore as C

        from widgets import FolderTree

        app = W.QApplication.instance() or W.QApplication([])
        filename = str(self.database.with_suffix(".ini"))
        tree = FolderTree(C.QSettings(filename, C.QSettings.IniFormat))
        roots = ["A", "B", "C"]
        tree.rebuild(roots, [])
        tree.show()
        app.processEvents()
        tree.setCurrentItem(tree.nodes["C"])
        event = Mock()
        event.source.return_value = tree
        event.position.return_value = C.QPointF(
            tree.visualItemRect(tree.nodes["A"]).topLeft() + C.QPoint(5, 1)
        )
        tree.dragMoveEvent(event)
        self.assertFalse(tree.line.isHidden())
        tree.dropEvent(event)
        self.assertEqual(tree.path(), "C")
        tree.settings.sync()
        tree.close()
        restored = FolderTree(C.QSettings(filename, C.QSettings.IniFormat))
        restored.rebuild(roots + ["D"], [])
        self.assertEqual(
            [restored.topLevelItem(i).text(0) for i in range(5)],
            ["모든 폴더", "C", "A", "B", "D"],
        )

    def test_new_file_rules_and_color_backup(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        root = lib.register(db, self.root)
        lib.scan(db, root)
        lib.set_rule(db, root, "Music")
        sub = self.root / "밤"
        sub.mkdir()
        lib.set_rule(db, str(sub), "SFX")
        for file in (self.root / "SFX_물.wav", sub / "새.wav"):
            sf.write(file, self.data, 48000)
        lib.scan(db, root)
        kinds = dict(db.execute("SELECT name,kind FROM files"))
        self.assertEqual(
            kinds, {self.path.name: "미분류", "SFX_물.wav": "BGM", "새.wav": "SFX"}
        )
        with db:
            db.execute("UPDATE files SET tags='비,여름비,비바람'")
            db.execute("INSERT INTO colors VALUES('tag','비','#123456')")
        lib.rename_tag(db, "비", "물")
        self.assertEqual(lib.search(db, tag="물")[1], 3)
        self.assertEqual(lib.search(db)[0][0]["tags"], "물,여름비,비바람")
        with self.assertRaises(ValueError):
            lib.rename_tag(db, "물", "여름비")
        backup = self.root.parent / "before.db"
        lib.backup(db, backup)
        with db:
            db.execute("DELETE FROM colors")
            db.execute("DELETE FROM rules")
        lib.restore(db, backup)
        self.assertEqual(
            dict(db.execute("SELECT name,color FROM colors")), {"물": "#123456"}
        )
        self.assertEqual(dict(db.execute("SELECT folder,kind FROM rules"))[root], "BGM")

    def test_tag_entry_and_ctrl_selection(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor

        app = W.QApplication.instance() or W.QApplication([])
        lib.setup(self.database)
        db = lib.connect(self.database)
        sf.write(self.root / "둘.wav", self.data, 48000)
        lib.scan(db, lib.register(db, self.root))
        db.close()
        w = Window(self.database)
        self.addCleanup(w.close)
        w.resize(1500, 860)
        w.show()

        def wait(condition):
            start = time.monotonic()
            while not condition():
                QTest.qWait(10)
                self.assertLess(time.monotonic() - start, 5)

        wait(lambda: len(w.rows) == 2)
        t = w.table
        with patch.object(w, "start") as play:
            for row in (0, 1, 0):
                QTest.mouseClick(
                    t.viewport(),
                    Qt.LeftButton,
                    Qt.ControlModifier,
                    t.visualItemRect(t.item(row, 0)).center(),
                )
                app.processEvents()
                if row == 1:
                    self.assertEqual(len(t.file_mime().urls()), 2)
                    with patch("widgets.G.QDrag") as drag:
                        t.startDrag(Qt.CopyAction)
                        drag.return_value.exec.assert_called_once_with(Qt.CopyAction)
            play.assert_not_called()
        self.assertEqual(len(w.selected()), 1)
        w.edit.setFocus()
        for tag in ("rain", "밤"):
            w.edit.setText(tag)
            QTest.keyClick(w.edit, Qt.Key_Return)
            self.assertFalse(w.edit.text())
        wait(lambda: t.item(1, 7).text() == "rain, 밤")
        self.assertEqual(len(set(w.colors.values())), 3)
        with patch.object(W.QColorDialog, "getColor", return_value=QColor("#574321")):
            w.pick_color("tag", "밤")
        with patch.object(W.QInputDialog, "getText", return_value=("야간", True)):
            w.rename_tag("밤")
        wait(lambda: t.item(1, 7).text() == "rain, 야간")
        self.assertEqual(w.colors["tag", "야간"], "#574321")
        self.assertEqual(w.chips.grid.count(), 2)
        app.processEvents()
        self.assertFalse(w.tags.item(0).icon().isNull())
        for tree in (w.collections, w.folders):
            self.assertEqual(w.tags.iconSize(), tree.iconSize())
            self.assertEqual(w.tags.font().pixelSize(), tree.font().pixelSize())
            self.assertEqual(
                w.tags.visualItemRect(w.tags.item(1)).height(),
                tree.visualItemRect(tree.topLevelItem(0)).height(),
            )
        w.auto.setChecked(False)
        t.selectRow(0)
        w.edit.setFocus()
        QTest.keyClicks(w.edit, "wind,ra")
        wait(w.completer.popup().isVisible)
        QTest.keyClick(w.completer.popup(), Qt.Key_Down)
        QTest.keyClick(w.completer.popup(), Qt.Key_Return)
        wait(lambda: t.item(0, 7).text() == "wind, rain")
        self.assertFalse(w.edit.text())
        w.edit.setFocus()
        QTest.keyClicks(w.edit, "ya,wi")
        popup = w.completer.popup()
        wait(popup.isVisible)
        pos = popup.visualRect(popup.model().index(0, 0)).center()
        QTest.mouseClick(popup.viewport(), Qt.LeftButton, pos=pos)
        self.assertEqual(w.edit.text(), "ya,wind")
        t.setFocus()
        QTest.qWait(520)
        self.assertFalse(lib.search(w.db, tag="ya")[1])
        for kind in ("AMB", "Voice"):
            menu = w.build_file_menu(w.selected())
            next(a for a in menu.actions() if a.text().startswith(kind)).trigger()
            wait(lambda kind=kind: w.kind.currentText() == kind)
            self.assertIn(kind, [w.tabs.tabText(i) for i in range(w.tabs.count())])
        w.sort(7)
        self.assertEqual(w.order, 7)
        w.sort_reset.click()
        self.assertEqual((w.order, w.desc), (0, False))

        t.selectAll()
        self.assertEqual(len(w.selected()), 2)
        self.assertIn("전체 2개 · 선택 2개", w.status.text())
        self.assertIn(lib.file_size(2 * self.path.stat().st_size), w.status.text())
        self.assertIn("총 00:02:000", w.status.text())
        w.logo.click()
        self.assertNotIn("선택", w.status.text())
        self.assertFalse(w.selected())
        self.assertIsNone(w.current)

    def test_window(self):
        original = self.path.read_bytes()
        app = W.QApplication.instance() or W.QApplication([])
        app.setStyle("Fusion")
        configure_fonts(app)
        app.setStyleSheet(STYLE)

        def wait(condition):
            start = time.monotonic()
            while not condition():
                QTest.qWait(10)
                self.assertLess(time.monotonic() - start, 5)

        window = Window(self.database)
        window.show()
        try:
            empty = self.root.parent / "빈 폴더"
            empty.mkdir()
            roots = [lib.register(window.db, self.root), lib.register(window.db, empty)]
            progress = []
            window.signals.progress.connect(progress.append)
            window.scan(roots)
            self.assertFalse(window.cancel_scan.isHidden())
            wait(lambda: len(window.rows) == 1)
            self.assertTrue(window.cancel_scan.isHidden())
            self.assertIn("1 / 1개 · 100%", progress[-1])
            stamp = window.last_scan.text()
            self.assertIn("마지막 스캔", stamp)
            window.scan(roots)
            window.cancel_scan.click()
            wait(lambda: not window.scanning)
            self.assertEqual(window.last_scan.text(), stamp)
            window.folders.setCurrentItem(window.folders.nodes[str(empty)])
            wait(lambda: not window.rows)
            self.assertEqual(window.action.text(), "이 폴더 다시 스캔")
            with patch.object(window, "scan") as scan:
                window.action.click()
                scan.assert_called_once_with([str(empty)])
            window.folders.setCurrentItem(window.folders.nodes[""])
            wait(lambda: len(window.rows) == 1)
            window.auto.setChecked(False)
            window.table.selectRow(0)
            wait(lambda: len(window.wave.peaks) > 0)
            self.assertTrue(window.details.isVisible())
            self.assertEqual(window.table.item(0, 3).text(), "00:01:000")
            window.kind.setCurrentText("SFX")
            window.kind.activated.emit(window.kind.currentIndex())
            window.folder_toggle.click()
            self.assertTrue(window.folders.isHidden())
            window.folder_toggle.click()
            window.tag_toggle.click()
            self.assertTrue(window.tags.isHidden())
            window.tag_toggle.click()
            window.edit.setText("자연, 비,자연,임시")
            QTest.qWait(600)
            window.edit.editingFinished.emit()
            self.assertEqual(lib.search(window.db)[0][0]["tags"], "")
            window.edit.returnPressed.emit()
            wait(lambda: window.rows[0]["tags"] == "자연,비,임시")
            self.assertEqual(window.chips.grid.count(), 3)
            window.chips.grid.itemAt(2).widget().click()
            self.assertEqual(window.chips.grid.count(), 2)

            wait(lambda: window.rows[0]["tags"] == "자연,비")
            app.processEvents()
            size = window.favorite.size()
            for expected in (True, False, True):
                window.favorite.click()
                wait(lambda expected=expected: bool(window.rows[0]["fav"]) == expected)
                app.processEvents()
                self.assertEqual(window.favorite.size(), size)
                self.assertEqual(window.favorite.isChecked(), expected)
                self.assertEqual(window.favorite.text().strip(), "즐겨찾기")
            long_name = "오디오🎧" * 24 + ".mp4"
            window.info.set_value(long_name)
            self.assertEqual(len(window.info.text().splitlines()), 2)
            self.assertTrue(window.info.text().endswith(".mp4"))
            self.assertEqual(window.info.toolTip(), long_name)
            self.assertFalse(window.table.item(0, 0).icon().isNull())
            window.query.setText("없는태그")
            wait(lambda: not window.rows)
        finally:
            window.close()
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        self.assertEqual(lib.search(db, "빗소리 비", "SFX", tag="자연", mode=1)[1], 1)
        self.assertEqual(original, self.path.read_bytes())

    def test_drop_and_folder_filter(self):
        from PySide6 import QtCore as C
        from PySide6 import QtGui as G

        app = W.QApplication.instance() or W.QApplication([])
        configure_fonts(app)
        app.setStyleSheet(STYLE)
        empty = self.root / "숲" / "빈 폴더"
        empty.mkdir(parents=True)
        for folder in ["숲", "숲/밤", "숲속"]:
            directory = self.root / folder
            directory.mkdir(parents=True, exist_ok=True)
            sf.write(directory / "비.wav", self.data, 48000)
        window = Window(self.database)
        self.addCleanup(window.close)
        window.resize(1280, 700)
        window.show()

        def wait(condition):
            start = time.monotonic()
            while not condition():
                QTest.qWait(10)
                self.assertLess(time.monotonic() - start, 5)

        wait(window.empty.isVisible)
        mime = C.QMimeData()
        mime.setUrls([C.QUrl.fromLocalFile(str(self.root))])
        args = (
            C.QPoint(450, 220),
            C.Qt.CopyAction,
            mime,
            C.Qt.LeftButton,
            C.Qt.NoModifier,
        )
        for event in [G.QDragEnterEvent(*args), G.QDropEvent(*args)]:
            app.sendEvent(window, event)
            self.assertTrue(event.isAccepted())
        wait(lambda: len(window.rows) == 4)
        tree = window.folders
        root = tree.topLevelItem(1)
        self.assertEqual(root.text(1), "4")
        self.assertEqual(tree.nodes[str(empty)].text(1), "0")
        tree.setCurrentItem(root)
        app.processEvents()
        center = tree.visualItemRect(root).center().y()
        area = C.QRect(0, center - 6, tree.indentation(), 13)
        for expanded in (False, True):
            self.assertEqual(root.isExpanded(), expanded)
            image = tree.viewport().grab(area).toImage()
            self.assertTrue(any(image.pixelColor(x, y).lightness() > 190
                                for x in range(image.width()) for y in range(image.height())))
            QTest.mouseClick(tree.viewport(), C.Qt.LeftButton, pos=area.center())
        self.assertTrue(window.unregister.isEnabled())
        node = tree.nodes[str(self.root / "숲")]
        self.assertEqual(node.text(1), "2")
        sibling = tree.nodes[str(self.root / "숲속")]
        tree.reorder(sibling, node, False)
        window.sidebar()
        tree = window.folders
        node = tree.nodes[str(self.root / "숲")]
        self.assertEqual(node.parent().child(0).text(0), "숲속")
        tree.setCurrentItem(node)
        self.assertFalse(window.unregister.isEnabled())
        wait(lambda: len(window.rows) == 2)
        self.assertEqual(window.heading.text(), "숲")
        self.assertEqual(
            {r["folder"] for r in window.rows},
            {str(self.root / "숲"), str(self.root / "숲" / "밤")},
        )
        window.auto.setChecked(False)
        window.table.selectRow(0)
        QTest.qWait(10)
        self.assertEqual(window.fields[1].text(), "00:01:000")
        self.assertLessEqual(window.height(), 700)
        self.assertTrue(window.table.horizontalScrollBar().isVisible())
        self.assertTrue(window.fields[-1].toolTip())
        window.auto.setChecked(True)
        table = window.table
        pos = table.visualItemRect(table.item(1, 0)).center()
        with (
            patch.object(window, "start") as play,
            patch.object(window, "build_file_menu") as build,
        ):
            QTest.mouseClick(table.viewport(), C.Qt.RightButton, pos=pos)

            def check_menu(_pos):
                self.assertEqual(table.context_path, window.rows[1]["path"])
                for col in range(table.columnCount()):
                    index = table.model().index(1, col)
                    opt = W.QStyleOptionViewItem()
                    table.itemDelegateForIndex(index).initStyleOption(opt, index)
                    self.assertTrue(opt.state & W.QStyle.State_MouseOver)

            build.return_value.exec.side_effect = check_menu
            window.file_menu(pos)
            self.assertIsNone(table.context_path)
            build.return_value.exec.assert_called()
            self.assertEqual(table.currentRow(), 0)
            play.assert_not_called()
            target = build.call_args.args[0]
            self.assertEqual([r["path"] for r in target], [window.rows[1]["path"]])
        window.auto.setChecked(False)
        menu = window.build_file_menu(target)
        next(a for a in menu.actions() if a.text() == "SFX로 분류").trigger()
        wait(lambda: window.rows[1]["kind"] == "SFX")
        self.assertEqual(window.rows[0]["kind"], "미분류")
        next(a for a in menu.actions() if a.text() == "즐겨찾기 추가").trigger()
        wait(lambda: window.rows[1]["fav"])
        self.assertFalse(window.rows[0]["fav"])
        speaker = window.mute.icon().cacheKey()
        window.mute.click()
        self.assertNotEqual(speaker, window.mute.icon().cacheKey())
        self.assertEqual(window.player.volume, 0)
        window.mute.click()
        self.assertEqual(window.player.volume, 0.8)
        self.assertEqual(speaker, window.mute.icon().cacheKey())
        old_path = window.rows[0]["path"]
        window.memo.setPlainText("로비 입장\n발걸음")
        window.edit.setText("첫째")
        QTest.keyClick(window.edit, C.Qt.Key_Return)
        window.edit.setText("미확정")
        scroll = window.detail_scroll.verticalScrollBar()
        scroll.setValue(scroll.maximum())
        window.table.selectRow(1)
        self.assertEqual(scroll.value(), 0)
        self.assertEqual(window.memo.toPlainText(), "")
        self.assertEqual(lib.search(window.db, "로비")[0][0]["path"], old_path)
        self.assertEqual(
            window.db.execute(
                "SELECT tags FROM files WHERE path=?", (old_path,)
            ).fetchone()[0],
            "첫째",
        )
        self.assertEqual(window.edit.text(), "")
        window.table.selectAll()
        window.edit.setText("공통")
        QTest.keyClick(window.edit, C.Qt.Key_Enter)
        wait(lambda: {r["tags"] for r in window.rows} == {"첫째,공통", "공통"})
        menu = window.build_file_menu(window.selected())
        next(a for a in menu.actions() if a.text() == "Music으로 분류").trigger()
        wait(lambda: all(r["kind"] == "BGM" for r in window.rows))
        self.assertEqual({r["tags"] for r in window.rows}, {"첫째,공통", "공통"})
        for action, expected in [("즐겨찾기 추가", True), ("즐겨찾기 해제", False)]:
            menu = window.build_file_menu(window.selected())
            next(a for a in menu.actions() if a.text() == action).trigger()
            wait(
                lambda expected=expected: all(
                    bool(row["fav"]) == expected for row in window.rows
                )
            )
        window.details.hide()
        QTest.qWait(30)
        scroll_x = window.table.horizontalScrollBar()
        self.assertGreater(scroll_x.maximum(), 0)
        scroll_x.setValue(scroll_x.maximum())
        self.assertEqual(window.table.columnAt(window.table.viewport().width() - 2), 7)
        window.query.setText("검색없음")
        self.assertFalse(window.key.isVisible())
        wait(window.empty.isVisible)
        window.action.click()
        wait(lambda: len(window.rows) == 4)

    def test_natural_and_batch(self):
        lib.setup(self.database)
        db = lib.connect(self.database)
        self.addCleanup(db.close)
        folder = self.root / "숲"
        folder.mkdir()
        for name in ("소리 10.wav", "소리 2.wav", "소리 1.wav"):
            sf.write(folder / name, self.data, 48000)
        lib.scan(db, lib.register(db, self.root))
        self.assertEqual(lib.classify_folder(db, str(folder), "SFX"), 3)
        lib.scan(db, str(self.root))
        rows, count, _ = lib.search(db, kind="SFX")
        self.assertEqual(count, 3)
        self.assertEqual(
            [r["name"] for r in rows], ["소리 1.wav", "소리 2.wav", "소리 10.wav"]
        )

    def test_session_and_controls(self):
        from PySide6 import QtCore as C
        from PySide6 import QtGui as G

        from widgets import Preferences

        app = W.QApplication.instance() or W.QApplication([])
        configure_fonts(app)
        app.setStyleSheet(STYLE)
        lib.setup(self.database)
        db = lib.connect(self.database)
        lib.scan(db, lib.register(db, self.root))
        db.close()

        def ready(window):
            window.show()
            start = time.monotonic()
            while not window.rows:
                QTest.qWait(10)
                self.assertLess(time.monotonic() - start, 5)

        w = Window(self.database)
        try:
            ready(w)
            self.assertTrue(w.auto.isChecked())
            with patch.object(w, "start") as preview:
                w.table.selectRow(0)
                preview.assert_called_once_with(0)
            w.auto.setChecked(False)
            w.side_split.setSizes([145, 120])
            w.main_split.setSizes([415, 160])
            with patch.object(W.QApplication, "clipboard") as clipboard:
                menu = w.build_file_menu(w.selected())
                next(
                    a for a in menu.actions() if a.text() == "파일 경로 복사"
                ).trigger()
                clipboard.return_value.setText.assert_called_once_with(str(self.path))
            self.assertEqual(
                w.table.file_mime().urls()[0].toLocalFile(), str(self.path)
            )
            w.table.setColumnWidth(0, 243)
            w.volume.setValue(43)
            self.assertFalse(w.auto.isChecked())
            w.query.setText("빗소리")
            wave = w.wave
            QTest.mousePress(wave, C.Qt.LeftButton, pos=C.QPoint(20, 40))
            QTest.mouseRelease(wave, C.Qt.LeftButton, pos=C.QPoint(300, 40))
            self.assertFalse(w.player.loop)
            self.assertFalse(w.repeat.isChecked())
            self.assertEqual(wave.position, 0)
            QTest.mouseClick(wave, C.Qt.LeftButton, pos=C.QPoint(100, 40))
            self.assertEqual(wave.position, wave.time_at(100))
            w.repeat.click()
            self.assertTrue(w.player.loop)
            controls = {
                b.toolTip(): b
                for b in w.findChildren(W.QPushButton)
                if b.objectName() == "zoom"
            }
            controls["파형 확대"].click()
            self.assertEqual(wave.zoom, 1.5)
            self.assertEqual(controls["전체 파형 보기"].text(), "1.5×")
            self.assertAlmostEqual(wave.offset, 1 / 6)
            wave.scroll.setValue(wave.scroll.maximum())
            self.assertEqual(wave.time_at(wave.width() - 1), wave.duration)
            controls["파형 축소"].click()
            self.assertEqual(wave.zoom, 1)
            point = C.QPointF((wave.width() - 1) / 2, 40)
            for delta, expected in [(120, 1.5), (120, 2), (-120, 1.5), (-120, 1)]:
                app.sendEvent(
                    wave,
                    G.QWheelEvent(
                        point,
                        wave.mapToGlobal(point),
                        C.QPoint(),
                        C.QPoint(0, delta),
                        C.Qt.NoButton,
                        C.Qt.NoModifier,
                        C.Qt.ScrollUpdate,
                        False,
                    ),
                )
                self.assertEqual(wave.zoom, expected)
                self.assertEqual(wave.time_at(point.x()), wave.duration // 2)
            wave.set_zoom(4)
            self.assertAlmostEqual(wave.offset, 0.375)
            self.assertTrue(wave.scroll.isVisible())
            wave.scroll.setValue(wave.scroll.maximum())
            with patch.object(w, "seek"):
                QTest.mousePress(wave, C.Qt.LeftButton, pos=C.QPoint(5, 40))
                QTest.mouseRelease(
                    wave, C.Qt.LeftButton, pos=C.QPoint(wave.width() - 1, 40)
                )
                pos = C.QPointF(130, 40)
                app.sendEvent(
                    wave,
                    G.QMouseEvent(
                        C.QEvent.MouseMove,
                        pos,
                        wave.mapToGlobal(pos),
                        C.Qt.NoButton,
                        C.Qt.NoButton,
                        C.Qt.NoModifier,
                    ),
                )
                self.assertEqual(wave.hover, 130)
                self.assertGreater(wave.time_at(wave.hover), 750)
                wave.grab()
            wave.set_zoom(1)
            self.assertEqual(wave.offset, 0)
            w.repeat.click()
            w.settings.setValue("family", "시스템 기본")
            w.apply_font()
            dialog = Preferences(w, w.keys, True)
            self.assertEqual(
                [dialog.tabs.tabText(i) for i in range(5)],
                ["일반", "재생", "라이브러리", "단축키", "정보"],
            )
            w.repeat.click()
            self.assertTrue(w.player.loop)
            dialog.show()
            heights = []
            top_margins = []
            for i in range(dialog.tabs.count()):
                dialog.tabs.setCurrentIndex(i)
                app.processEvents()
                form = dialog.tabs.currentWidget().widget().layout()
                top_margins.append(form.contentsMargins().top())
                heights.append(dialog.tabs.height())
            self.assertEqual(len(set(top_margins)), 1)
            self.assertGreaterEqual(top_margins[0], 10)
            self.assertEqual(len(set(heights)), 1)
            self.assertEqual(dialog.family.findText("시스템 기본"), -1)
            self.assertEqual(dialog.family.currentText(), "Pretendard")
            self.assertEqual(app.font().families()[0], "Pretendard")
            dialog.tabs.setCurrentIndex(3)
            dialog.key_search.setText("Alt+Left")
            self.assertTrue(dialog.key_rows["이전 파일"].isVisible())
            self.assertFalse(dialog.key_rows["다음 파일"].isVisible())
            self.assertFalse(dialog.groups["탐색"][0].isVisible())
            dialog.key_search.setText("없는 기능")
            self.assertTrue(dialog.no_keys.isVisible())
            dialog.key_search.clear()
            self.assertFalse(dialog.no_keys.isVisible())
            self.assertTrue(dialog.groups["탐색"][0].isVisible())
            undo = dialog.key_resets["즐겨찾기 전환"]
            self.assertFalse(undo.isEnabled())
            dialog.inputs["즐겨찾기 전환"].setKeySequence(
                dialog.inputs["검색"].keySequence()
            )
            self.assertFalse(dialog.save_button.isEnabled())
            self.assertIn("중복", dialog.warning.text())
            self.assertTrue(undo.isEnabled())
            undo.click()
            self.assertFalse(undo.isEnabled())
            self.assertTrue(dialog.save_button.isEnabled())
            dialog.volume.setValue(10)
            dialog.reset_all()
            self.assertTrue(dialog.save_button.isEnabled())
            self.assertEqual(dialog.volume.value(), 80)
            self.assertTrue(dialog.auto.isChecked())
            self.assertFalse(dialog.repeat.isChecked())
            self.assertTrue(w.player.loop)
            dialog.accept()
            self.assertEqual(dialog.keys, w.keys)
        finally:
            w.close()
        with patch.object(Window, "start") as play:
            restored = Window(self.database)
            try:
                ready(restored)
                self.assertTrue(restored.auto.isChecked())
                self.assertFalse(restored.repeat.isChecked())
                self.assertFalse(restored.player.loop)
                self.assertEqual(restored.volume.value(), 43)
                self.assertEqual(restored.table.columnWidth(0), 243)
                self.assertEqual(restored.query.text(), "빗소리")
                self.assertEqual(restored.current["path"], str(self.path))
                play.assert_not_called()
            finally:
                restored.close()
