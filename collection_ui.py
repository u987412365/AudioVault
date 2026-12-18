import sqlite3

from PySide6 import QtCore as C
from PySide6 import QtGui as G
from PySide6 import QtWidgets as W

import projects
from widgets import ComboBox, SidebarTree, icon, palette_color

Qt = C.Qt


class CollectionTree(SidebarTree):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.nodes = {}
        self.rows = {}
        self.labels = {}
        self.setHeaderHidden(True)
        self.setColumnCount(2)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, W.QHeaderView.Stretch)
        self.header().setSectionResizeMode(1, W.QHeaderView.ResizeToContents)
        self.setIndentation(13)
        self.setMinimumHeight(42)
        self.setDragDropMode(W.QAbstractItemView.DragDrop)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        self.currentItemChanged.connect(lambda *_: owner.reset())
        self.line = W.QFrame(self.viewport())
        self.line.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.line.hide()

    @property
    def db(self):
        return self.owner.db

    def active(self):
        node = self.currentItem()
        return node.data(0, Qt.UserRole) if node else None

    def reload(self, focus=None):
        selected = focus or self.active()
        expanded = {k for k, n in self.nodes.items() if n.isExpanded()}
        with C.QSignalBlocker(self):
            self.clear()
            self.nodes = {}
            self.labels = {}
            self.rows = {r["id"]: r for r in projects.tree(self.db)}
            children = {}
            for key, r in self.rows.items():
                children.setdefault(r["parent"], []).append(key)

            def add(k, parent):
                name, count, color = (
                    (
                        "컬렉션 필터 해제" if self.rows else "첫 컬렉션 만들기",
                        None,
                        "#9bb0bd",
                    )
                    if not k
                    else (
                        self.rows[k]["name"],
                        self.rows[k]["total"],
                        self.rows[k]["color"],
                    )
                )
                node = W.QTreeWidgetItem(
                    parent, [name, "" if count is None else f"{count:,}"]
                )
                node.setIcon(0, icon("layers", color))
                node.setData(0, Qt.UserRole, k)
                node.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                node.setForeground(1, G.QColor("#b7c9d3"))
                self.nodes[k] = node
                if k:
                    pid = self.rows[k]["parent"]
                    self.labels[k] = (self.labels[pid] + " / " if pid else "") + name
                    node.setToolTip(0, self.labels[k])
                    for child in children.get(k, []):
                        add(child, node)
                    node.setExpanded(k in expanded)

            add(None, self)
            for key in children.get(None, []):
                add(key, self)
            self.setCurrentItem(self.nodes.get(selected, self.nodes[None]))
            self.scrollToItem(self.currentItem())
        self.owner.show_memberships()

    def changed(self, focus=None):
        self.reload(focus)
        self.owner.reset()

    def edit_project(self, key=None, parent=None, paths=()):
        row = self.rows.get(key)
        if row:
            parent = row["parent"]
        dialog = W.QDialog(self)
        dialog.setWindowTitle("컬렉션 편집" if row else "새 컬렉션")
        dialog.setMinimumWidth(360)
        form = W.QFormLayout(dialog)
        name = W.QLineEdit(row["name"] if row else "")
        name.setMaxLength(100)
        name.setPlaceholderText("프로젝트 또는 장면 이름")
        form.addRow("이름", name)
        box = ComboBox()
        box.addItem("최상위", None)
        blocked = {r[0] for r in self.db.execute(projects.DESCENDANTS, (key,))}
        for cid, title in self.labels.items():
            if cid not in blocked:
                box.addItem(title, cid)
        box.setCurrentIndex(max(0, box.findData(parent)))
        form.addRow("상위 컬렉션", box)
        color = (
            row["color"]
            if row
            else G.QColor.fromHsv((len(self.rows) * 137 + 255) % 360, 135, 250).name()
        )
        btn = W.QPushButton("색상 선택")

        def choose():
            nonlocal color
            color = palette_color(dialog, color) or color
            btn.setIcon(icon("layers", color))

        btn.setIcon(icon("layers", color))
        btn.clicked.connect(choose)
        form.addRow("색상", btn)
        buttons = W.QDialogButtonBox(
            W.QDialogButtonBox.Save | W.QDialogButtonBox.Cancel
        )
        buttons.button(W.QDialogButtonBox.Save).setText("저장" if row else "만들기")
        buttons.button(W.QDialogButtonBox.Cancel).setText("취소")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        while dialog.exec():
            try:
                cid = projects.save(self.db, name.text(), box.currentData(), color, key)
            except (ValueError, sqlite3.IntegrityError) as e:
                self.error(e)
                continue
            if paths:
                self.link(cid, paths)
            elif row:
                self.changed()
            else:
                # Keep the source list visible so files can be dragged immediately.
                self.reload()
                if parent:
                    self.nodes[parent].setExpanded(True)
                self.scrollToItem(self.nodes[cid])
                self.owner.notify_status(
                    "컬렉션을 만들었습니다. 목록에서 파일을 드래그해 추가하세요."
                )
            break
        dialog.deleteLater()

    def error(self, error):
        W.QMessageBox.warning(
            self,
            "컬렉션",
            str(error)
            if isinstance(error, ValueError)
            else "같은 위치에 동일한 이름이 있습니다.",
        )

    def link(self, key, paths, remove=False):
        n = projects.link(self.db, key, paths, remove)
        name = (
            self.rows[key]["name"]
            if key in self.rows
            else self.db.execute(
                "SELECT name FROM collections WHERE id=?", (key,)
            ).fetchone()[0]
        )
        self.changed()
        self.owner.notify_status(
            f"{name} · {n}개 연결 해제"
            if remove
            else f"{name} · {n}개 추가 · 중복 {len(paths) - n}개 제외"
        )

    def add_menu(self, menu, paths):
        menu.addAction(
            icon("plus"), "새 컬렉션 만들기", lambda: self.edit_project(paths=paths)
        )
        menu.addSeparator()
        for key, title in self.labels.items():
            menu.addAction(
                icon("layers", self.rows[key]["color"]),
                title.replace("&", "&&"),
                lambda checked=False, k=key: self.link(k, paths),
            )

    def menu(self, pos):
        node = self.itemAt(pos)
        key = node.data(0, Qt.UserRole) if node else None
        menu = W.QMenu(self)
        menu.addAction(
            icon("plus"),
            "하위 컬렉션 만들기" if key else "새 컬렉션 만들기",
            lambda: self.edit_project(parent=key),
        )
        if key:
            menu.addAction(
                icon("edit"), "이름 · 색상 · 위치 변경", lambda: self.edit_project(key)
            )
            menu.addAction(
                icon("copy"),
                "컬렉션 복제",
                lambda: self.changed(projects.duplicate(self.db, key)),
            )
            menu.addSeparator()
            menu.addAction(icon("folder"), "컬렉션 내보내기", lambda: self.export(key))
            menu.addAction(
                icon("copy"),
                "파일 경로 목록 복사",
                lambda: W.QApplication.clipboard().setText(
                    "\n".join(
                        r[0]
                        for r in self.db.execute(
                            "SELECT DISTINCT path FROM ("
                            + projects.FILTER
                            + ") ORDER BY path",
                            (key,),
                        )
                    )
                ),
            )
            menu.addSeparator()
            menu.addAction(
                icon("x", "#ff9185"), "컬렉션 삭제", lambda: self.delete(key)
            )
        menu.exec(self.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def delete(self, key):
        count = len(self.db.execute(projects.DESCENDANTS, (key,)).fetchall()) - 1
        if (
            W.QMessageBox.question(
                self,
                "컬렉션 삭제",
                f"{self.labels[key]} 및 하위 컬렉션 {count}개를 삭제할까요?\n원본 파일은 그대로 유지됩니다.",
                W.QMessageBox.Yes | W.QMessageBox.No,
                W.QMessageBox.No,
            )
            == W.QMessageBox.Yes
        ):
            with self.db:
                self.db.execute("DELETE FROM collections WHERE id=?", (key,))
            self.changed()

    def export(self, key):
        dialog = W.QDialog(self)
        dialog.setWindowTitle("컬렉션 내보내기")
        form = W.QVBoxLayout(dialog)
        flat = W.QCheckBox("하위 폴더 없이 한 곳에 복사")
        rename = W.QCheckBox("같은 이름은 번호 붙이기 (해제 시 건너뛰기)")
        rename.setChecked(True)
        info = W.QLabel()
        plan = []

        def update():
            plan[:] = projects.export_plan(self.db, key, flat.isChecked())
            info.setText(
                f"{len(plan):,}개 · {sum(r[2] for r in plan) / 1048576:.2f} MB"
            )
            submit.setEnabled(bool(plan))

        flat.toggled.connect(update)
        submit = W.QPushButton("대상 폴더 선택 후 복사")
        submit.clicked.connect(dialog.accept)
        for widget in (info, flat, rename, submit):
            form.addWidget(widget)
        update()
        if dialog.exec() and (
            folder := W.QFileDialog.getExistingDirectory(self, "복사할 폴더 선택")
        ):
            numbered = rename.isChecked()
            self.owner.notify_status("컬렉션 내보내는 중…")
            self.owner.submit(
                lambda: projects.export(plan, folder, numbered),
                lambda msg, err: self.owner.notify_status(err or msg),
            )
        dialog.deleteLater()

    def startDrag(self, actions):
        if not self.active():
            return
        drag = G.QDrag(self)
        data = C.QMimeData()
        data.setData("application/x-soundvault-collection", str(self.active()).encode())
        drag.setMimeData(data)
        drag.setPixmap(self.viewport().grab(self.visualItemRect(self.currentItem())))
        drag.exec(Qt.MoveAction)
        self.line.hide()

    def dragEnterEvent(self, event):
        if event.source() is self or event.source() is self.owner.table:
            event.acceptProposedAction()
        else:
            event.ignore()

    def target(self, event):
        pos = event.position().toPoint()
        node = self.itemAt(pos)
        if node is None:
            return None
        key = node.data(0, Qt.UserRole)
        rect = self.visualItemRect(node)
        if event.source() is self.owner.table and key:
            return key, "files", rect
        if event.source() is self and self.active() and key != self.active():
            if key and pos.y() < rect.top() + 9:
                return key, "before", C.QRect(rect.left(), rect.top(), rect.width(), 3)
            if key and pos.y() > rect.bottom() - 9:
                return (
                    key,
                    "after",
                    C.QRect(rect.left(), rect.bottom() - 2, rect.width(), 3),
                )
            return key, "inside", rect
        return None

    def dragMoveEvent(self, event):
        result = self.target(event)
        if not result:
            self.line.hide()
            event.ignore()
            return
        self.line.setGeometry(result[2])
        self.line.setStyleSheet(
            "border:2px solid #40f2cb;background:rgba(64,242,203,40)"
        )
        self.line.show()
        if result[1] == "inside":
            self.nodes[result[0]].setExpanded(True)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.line.hide()
        event.accept()

    def dropEvent(self, event):
        self.line.hide()
        result = self.target(event)
        if not result:
            event.ignore()
            return
        target, mode, _ = result
        if mode == "files":
            paths = [r["path"] for r in self.owner.selected()]
            self.link(target, paths)
            event.setDropAction(Qt.CopyAction)
        else:
            src = self.active()
            row = self.rows[src]
            parent = target
            before = None
            if mode != "inside":
                parent = self.rows[target]["parent"]
                ids = [
                    k
                    for k, r in self.rows.items()
                    if r["parent"] == parent and k != src
                ]
                before = (
                    target if mode == "before" else (ids + [0])[ids.index(target) + 1]
                )
            try:
                projects.save(self.db, row["name"], parent, row["color"], src, before)
            except (ValueError, sqlite3.IntegrityError) as e:
                self.error(e)
                event.ignore()
                return
            self.changed(src)
            event.setDropAction(Qt.MoveAction)
        event.accept()
