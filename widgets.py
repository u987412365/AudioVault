import os
import sys
from pathlib import Path

from PySide6 import QtCore as C
from PySide6 import QtGui as G
from PySide6 import QtWidgets as W
from PySide6.QtSvg import QSvgRenderer

from audio import output_devices

Qt = C.Qt
MINT = "#40f2cb"
KIND_COLORS = {"BGM": "#c4a2ff", "SFX": "#ffbc65", "AMB": "#78dfbe", "Voice": "#88c9ff"}
ASSETS = Path(__file__).resolve().parent / "assets"
ICONS = {
    "wave": "audio-lines",
    "prev": "skip-back",
    "next": "skip-forward",
    "volume": "volume-2",
    "refresh": "refresh-cw",
}


def icon(name, color="#dce7ee"):
    path = ASSETS / "lucide" / (ICONS.get(name, name) + ".svg")
    if name in ("music", "layers", "edit", "palette"):
        path = ASSETS / (name + ".svg")
    svg = path.read_text(encoding="utf-8").replace("currentColor", color)
    if name in ("star", "play", "pause", "next", "prev"):
        svg = svg.replace('fill="none"', f'fill="{color}"')
    pix = G.QPixmap(96, 96)
    pix.fill(Qt.transparent)
    painter = G.QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return G.QIcon(pix)


def palette_color(parent, initial):
    for i, value in enumerate(
        [
            MINT,
            "#87caff",
            "#be9aff",
            "#ffbf66",
            "#ff8ca2",
            "#f3e77a",
            "#96e497",
            "#b6c8d0",
        ]
    ):
        W.QColorDialog.setCustomColor(i, G.QColor(value))
    color = W.QColorDialog.getColor(
        G.QColor(initial), parent, "색상 선택", W.QColorDialog.DontUseNativeDialog
    )
    return color.name() if color.isValid() else None


def dark_caption(window):
    if sys.platform != "win32":
        return
    import ctypes

    enabled = ctypes.c_int(1)
    hwnd = ctypes.c_void_p(int(window.winId()))
    for attr in (20, 19):
        if (
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(enabled), 4
            )
            == 0
        ):
            break


def label(text, name):
    w = W.QLabel(text)
    w.setObjectName(name)
    return w


class ChoiceDelegate(W.QStyledItemDelegate):
    def sizeHint(self, opt, index):
        return C.QSize(super().sizeHint(opt, index).width() + 32, 36)

    def paint(self, painter, opt, index):
        painter.save()
        rect = opt.rect
        current = index.row() == self.parent().currentIndex()
        hover = opt.state & W.QStyle.State_Selected
        painter.fillRect(
            rect, G.QColor("#094e46" if current else "#223a44" if hover else "#151f26")
        )
        color = KIND_COLORS.get(index.data())
        if color:
            painter.setBrush(G.QColor(color))
            painter.setPen(Qt.NoPen)
            painter.setRenderHint(G.QPainter.Antialiasing)
            painter.drawEllipse(C.QPoint(rect.left() + 15, rect.center().y()), 5, 5)
            rect = rect.adjusted(16, 0, 0, 0)
        painter.setPen(G.QColor(MINT if current else "#e7eff4"))
        text = opt.fontMetrics.elidedText(
            index.data(), Qt.ElideMiddle, max(1, rect.width() - 40)
        )
        painter.drawText(
            rect.adjusted(10, 0, -26, 0), Qt.AlignLeft | Qt.AlignVCenter, text
        )
        if current:
            painter.setRenderHint(G.QPainter.Antialiasing)
            painter.setPen(G.QPen(G.QColor(MINT), 2))
            painter.translate(rect.right() - 17, rect.center().y())
            painter.drawPolyline(
                G.QPolygon([C.QPoint(-5, 0), C.QPoint(-1, 4), C.QPoint(6, -4)])
            )
        painter.restore()


class ComboBox(W.QComboBox):
    """Draw the chevron separately from the platform's button frame."""

    def __init__(self):
        super().__init__()
        self.setView(W.QListView())
        self.setItemDelegate(ChoiceDelegate(self))
        self.view().setMouseTracking(True)
        self.setMaxVisibleItems(8)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(
            G.QPen(
                G.QColor(MINT if self.hasFocus() else "#b7c9d3"),
                1.6,
                Qt.SolidLine,
                Qt.RoundCap,
                Qt.RoundJoin,
            )
        )
        if self.currentText() in KIND_COLORS:
            painter.save()
            painter.setBrush(G.QColor(KIND_COLORS[self.currentText()]))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(C.QPoint(self.width() - 36, self.height() // 2), 5, 5)
            painter.restore()
        painter.translate(self.width() - 16, self.height() / 2)
        painter.drawPolyline(
            G.QPolygonF([C.QPointF(-4, -2), C.QPointF(0, 2), C.QPointF(4, -2)])
        )


class AutoSwitch(W.QCheckBox):
    def sizeHint(self):
        return C.QSize(self.fontMetrics().horizontalAdvance(self.text()) + 46, 38)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.55)
        p.setPen(G.QColor(MINT if self.hasFocus() else "#e7eff4"))
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        x, y = (
            self.width() - 40
            if self.property("aligned")
            else self.fontMetrics().horizontalAdvance(self.text()) + 6,
            self.height() // 2 - 11,
        )
        p.setPen(Qt.NoPen)
        p.setBrush(G.QColor(MINT if self.isChecked() else "#405460"))
        p.drawRoundedRect(x, y, 40, 22, 11, 11)
        p.setBrush(G.QColor("#0e151a" if self.isChecked() else "#dbe7eb"))
        p.drawEllipse(x + (21 if self.isChecked() else 3), y + 3, 16, 16)


class SidebarTree(W.QTreeWidget):
    def drawBranches(self, painter, rect, index):
        # Qt's selected branch background can replace the native indicator.
        if not self.selectionModel().isSelected(index):
            super().drawBranches(painter, rect, index)
            return
        painter.fillRect(rect, G.QColor("#0a5149"))
        if not self.model().hasChildren(index):
            return
        painter.save()
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.translate(rect.right() - self.indentation() // 2, rect.center().y())
        if self.isExpanded(index):
            painter.rotate(90)
        painter.setPen(Qt.NoPen)
        painter.setBrush(G.QColor("#ffffff"))
        painter.drawPolygon(G.QPolygon([C.QPoint(-2, -4), C.QPoint(3, 0), C.QPoint(-2, 4)]))
        painter.restore()


class FolderTree(SidebarTree):
    def __init__(self, settings):
        super().__init__()
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, W.QHeaderView.Stretch)
        self.header().setSectionResizeMode(1, W.QHeaderView.ResizeToContents)
        self.setIndentation(13)
        self.setUniformRowHeights(True)
        self.setMinimumHeight(75)
        self.settings = settings
        self.order = settings.value("folderOrder", {}) or {}
        self.setDragDropMode(W.QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.line = W.QFrame(self.viewport())
        self.line.setStyleSheet("background:#40f2cb")
        self.line.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.line.hide()

    def startDrag(self, actions):
        if not self.path():
            return
        drag = G.QDrag(self)
        mime = C.QMimeData()
        mime.setData("application/x-soundvault-folder", self.path().encode())
        drag.setMimeData(mime)
        drag.setPixmap(self.viewport().grab(self.visualItemRect(self.currentItem())))
        drag.exec(Qt.MoveAction)
        self.line.hide()

    def dragEnterEvent(self, event):
        if event.source() is self:
            event.acceptProposedAction()
        else:
            event.ignore()

    def destination(self, event):
        if event.source() is self:
            target = self.itemAt(event.position().toPoint())
            source = self.currentItem()
            if (
                target
                and target is not source
                and target.parent() is source.parent()
                and target.data(0, Qt.UserRole)
            ):
                rect = self.visualItemRect(target)
                after = event.position().y() > rect.center().y()
                self.line.setGeometry(
                    rect.left(),
                    rect.bottom() - 1 if after else rect.top(),
                    self.viewport().width() - rect.left(),
                    2,
                )
                return target, after
        return None

    def dragMoveEvent(self, event):
        valid = self.destination(event)
        self.line.setVisible(bool(valid))
        if valid:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.line.hide()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.line.hide()
        dest = self.destination(event)
        if dest:
            self.reorder(self.currentItem(), *dest)
            event.acceptProposedAction()
        else:
            event.ignore()

    def reorder(self, source, target, after):
        if (
            source is target
            or source.parent() is not target.parent()
            or not source.data(0, Qt.UserRole)
            or not target.data(0, Qt.UserRole)
        ):
            return
        parent = source.parent() or self.invisibleRootItem()
        selected = self.currentItem()
        expanded = [node for node in self.nodes.values() if node.isExpanded()]
        with C.QSignalBlocker(self):
            parent.takeChild(parent.indexOfChild(source))
            parent.insertChild(parent.indexOfChild(target) + int(after), source)
            for node in expanded:
                node.setExpanded(True)
            self.setCurrentItem(selected)
        self.order[parent.data(0, Qt.UserRole) or ""] = [
            parent.child(i).data(0, Qt.UserRole) for i in range(parent.childCount())
        ]
        self.settings.setValue("folderOrder", self.order)

    def path(self):
        return self.currentItem().data(0, Qt.UserRole) if self.currentItem() else ""

    def rebuild(self, roots, groups):
        selected = self.path()
        expanded = {k for k, v in getattr(self, "nodes", {}).items() if v.isExpanded()}
        self.blockSignals(True)
        self.clear()
        self.nodes = {}
        folder_icon = icon("folder")

        def add(parent, path):
            node = W.QTreeWidgetItem(
                parent, [os.path.basename(path) or path or "모든 폴더"]
            )
            node.setData(0, Qt.UserRole, path)
            node.setToolTip(0, path)
            node.setIcon(0, folder_icon)
            node.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            node.setForeground(1, G.QColor("#99adb9"))
            self.nodes[path] = node
            return node

        all_node = add(self, "")
        for root in roots:
            add(self, root)
        counts = {}
        for root, folder, n in groups:
            node = self.nodes[root]
            path = root
            for part in Path(folder).relative_to(root).parts:
                path = os.path.join(path, part)
                node = self.nodes.get(path) or add(node, path)
            while node:
                key = node.data(0, Qt.UserRole)
                counts[key] = counts.get(key, 0) + n
                node = node.parent()
        for key, paths in self.order.items():
            parent = self.nodes.get(key) if key else self.invisibleRootItem()
            if parent and parent.childCount() > 1:
                rank = {path: i for i, path in enumerate(paths)}
                children = parent.takeChildren()
                parent.addChildren(
                    sorted(
                        children,
                        key=lambda node: rank.get(
                            node.data(0, Qt.UserRole), len(paths)
                        ),
                    )
                )
        for path, node in self.nodes.items():
            if path:
                node.setText(1, f"{counts.get(path, 0):,}")
            if path in expanded:
                node.setExpanded(True)
        self.setCurrentItem(self.nodes.get(selected, all_node))
        self.blockSignals(False)


class RowDelegate(W.QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        table = self.parent()
        if (
            index.column() == 0
            and table.playing_path
            and index.data(Qt.UserRole) == table.playing_path
        ):
            option.icon = table.playing_icon
        if index.column() == 0:
            # Reserve the same leading space for every filename.
            option.features |= W.QStyleOptionViewItem.HasDecoration
        if table.context_path is not None:
            highlight = index.siblingAtColumn(0).data(Qt.UserRole) == table.context_path
            if highlight:
                option.state &= ~W.QStyle.State_Selected
        else:
            highlight = table.hover_row == index.row()
        if highlight:
            option.state |= W.QStyle.State_MouseOver
        else:
            option.state &= ~W.QStyle.State_MouseOver


class KindDelegate(RowDelegate):
    def paint(self, painter, opt, index):
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""
        opt.widget.style().drawControl(
            W.QStyle.CE_ItemViewItem, opt, painter, opt.widget
        )
        bg = KIND_COLORS.get(text, "#26333d")
        fg = "#111926" if text in KIND_COLORS else "#bccbd5"
        box = C.QRect(0, 0, 58, 24)
        box.moveCenter(opt.rect.center())
        painter.save()
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(G.QColor(bg))
        painter.drawRoundedRect(box, 12, 12)
        if text in KIND_COLORS:
            font = G.QFont(opt.font)
            font.setFamilies(["Segoe UI", "Pretendard"])
            font.setPixelSize(14)
            font.setWeight(G.QFont.Normal)
            font.setStyleStrategy(G.QFont.PreferAntialias | G.QFont.NoSubpixelAntialias)
            font.setHintingPreference(G.QFont.PreferVerticalHinting)
            painter.setRenderHint(G.QPainter.TextAntialiasing)
            painter.setFont(font)
        painter.setPen(G.QColor(fg))
        painter.drawText(box, Qt.AlignCenter, text)
        painter.restore()


class TagDelegate(RowDelegate):
    def paint(self, painter, opt, index):
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""
        opt.widget.style().drawControl(
            W.QStyle.CE_ItemViewItem, opt, painter, opt.widget
        )
        if not text:
            return
        painter.save()
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setClipRect(opt.rect)
        painter.setFont(opt.font)
        x = opt.rect.left() + 8
        for tag in text.split(", "):
            available = opt.rect.right() - x - 16
            if available < 12:
                break
            color = self.parent().colors.get(("tag", tag), MINT)
            painter.setPen(Qt.NoPen)
            painter.setBrush(G.QColor(color))
            painter.drawEllipse(C.QPoint(x + 4, opt.rect.center().y()), 4, 4)
            painter.setPen(G.QColor("#e7eff4"))
            name = opt.fontMetrics.elidedText(tag, Qt.ElideRight, available)
            painter.drawText(
                C.QRect(x + 13, opt.rect.y(), available, opt.rect.height()),
                Qt.AlignLeft | Qt.AlignVCenter,
                name,
            )
            x += opt.fontMetrics.horizontalAdvance(name) + 26
        painter.restore()


class CountDelegate(W.QStyledItemDelegate):
    def __init__(self, parent, right_margin=10):
        super().__init__(parent)
        self.right_margin = right_margin

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.text = option.fontMetrics.elidedText(
            option.text, Qt.ElideRight, max(0, self.parent().viewport().width() - 85)
        )

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        painter.save()
        painter.setPen(G.QColor("#bcd1da"))
        painter.drawText(
            option.rect.adjusted(0, 0, -self.right_margin, 0),
            Qt.AlignRight | Qt.AlignVCenter,
            index.data(Qt.UserRole + 1) or "",
        )
        painter.restore()


class FileTable(W.QTableWidget):
    def __init__(self):
        self.colors = {}
        self.context_path = None
        self.hover_row = -1
        self.ctrl_selection = False
        super().__init__(0, 8)
        self.setSelectionMode(W.QAbstractItemView.ExtendedSelection)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.playing_icon = icon("volume", MINT)
        self.playing_path = None
        self.setItemDelegate(RowDelegate(self))
        self.setMouseTracking(True)
        self.setDragEnabled(True)
        self.setDragDropMode(W.QAbstractItemView.DragOnly)
        self.setContextMenuPolicy(Qt.CustomContextMenu)

    def mark_context(self, path):
        self.context_path = path
        if path is None:
            pos = self.viewport().mapFromGlobal(G.QCursor.pos())
            self.hover_row = self.indexAt(pos).row()
        self.viewport().update()

    def mark_playing(self, path):
        if self.playing_path != path:
            self.playing_path = path
            self.viewport().update()

    def viewportEvent(self, event):
        # Let Qt dispatch ContextMenu, but never select or start a track on right-click.
        if (
            event.type()
            in (
                C.QEvent.MouseButtonPress,
                C.QEvent.MouseButtonRelease,
                C.QEvent.MouseButtonDblClick,
            )
            and event.button() == Qt.RightButton
        ):
            event.accept()
            return True
        if event.type() == C.QEvent.ToolTip:
            item = self.itemAt(event.pos())
            if item and not item.toolTip():
                font = path_font(self.font()) if item.column() == 6 else self.font()
                if G.QFontMetrics(font).horizontalAdvance(item.text()) + (
                    40 if item.column() == 0 else 18
                ) > self.columnWidth(item.column()):
                    W.QToolTip.showText(
                        event.globalPos(),
                        item.text(),
                        self.viewport(),
                        self.visualItemRect(item),
                    )
                else:
                    W.QToolTip.hideText()
                return True
        if event.type() in (C.QEvent.MouseMove, C.QEvent.Leave):
            row = (
                -1
                if event.type() == C.QEvent.Leave
                else self.rowAt(int(event.position().y()))
            )
            if row != self.hover_row:
                self.hover_row = row
                self.viewport().update()
        if event.type() in (
            C.QEvent.MouseButtonPress,
            C.QEvent.MouseButtonRelease,
            C.QEvent.MouseButtonDblClick,
        ):
            self.ctrl_selection = bool(event.modifiers() & Qt.ControlModifier)
            try:
                return super().viewportEvent(event)
            finally:
                self.ctrl_selection = False
        return super().viewportEvent(event)

    def enable_fit(self, widths):
        self.preferred = list(widths)
        self.fitting = False
        self.horizontalHeader().sectionResized.connect(self.remember_width)
        self.fit_columns()

    def remember_width(self, index, old, new):
        if not self.fitting:
            self.preferred[index] = new
            if index != 6:
                self.fit_columns()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "preferred"):
            self.fit_columns()

    def fit_columns(self):
        # Keep user widths independent of space temporarily taken by the details pane.
        if self.fitting:
            return
        available = self.viewport().width()
        widths = self.preferred.copy()
        # Let the default filename column flex. Keep manual widths and scroll
        # horizontally once the useful minimum is reached.
        if widths[0] == 330:
            widths[0] = max(220, min(350, 330 + int((available - sum(widths)) * 0.6)))
        widths[7] = max(190, widths[7])
        extra = max(0, available - sum(widths))
        widths[6] += extra * 2 // 5
        widths[7] += extra - extra * 2 // 5
        self.fitting = True
        try:
            for i, width in enumerate(widths):
                self.setColumnWidth(i, width)
        finally:
            self.fitting = False

    def file_mime(self):
        data = C.QMimeData()
        data.setUrls(
            [
                C.QUrl.fromLocalFile(index.data(Qt.UserRole))
                for index in self.selectionModel().selectedRows()
            ]
        )
        return data

    def startDrag(self, actions):
        drag = G.QDrag(self)
        data = self.file_mime()
        if not data.hasUrls():
            return
        drag.setMimeData(data)
        drag.setPixmap(icon("folder", MINT).pixmap(28, 28))
        drag.exec(Qt.CopyAction)


FONT_CHOICES = ("Pretendard", "Malgun Gothic", "Segoe UI")


def display_family(settings):
    family = settings.value("family")
    return family if family in FONT_CHOICES else FONT_CHOICES[0]


DEFAULTS = {
    "검색": "Ctrl+K",
    "상세 정보 닫기": "Esc",
    "재생 / 일시 정지": "Space",
    "이전 파일": "Alt+Left",
    "다음 파일": "Alt+Right",
    "반복": "Ctrl+R",
    "즐겨찾기 전환": "Ctrl+D",
    "BGM 분류": "Ctrl+1",
    "SFX 분류": "Ctrl+2",
    "AMB 분류": "Ctrl+3",
    "Voice 분류": "Ctrl+4",
    "분류 해제": "Ctrl+0",
}


class Preferences(W.QDialog):
    def __init__(self, parent, keys, restore):
        super().__init__(parent)
        self.setWindowTitle("SoundVault 설정")
        self.setFixedSize(
            C.QSize(600, 560).boundedTo(
                self.screen().availableGeometry().size() - C.QSize(24, 50)
            )
        )
        self.owner = parent
        settings = parent.settings
        layout = W.QVBoxLayout(self)
        self.tabs = W.QTabWidget()
        layout.addWidget(self.tabs)

        def page(name):
            box = W.QWidget()
            scroll = W.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(box)
            self.tabs.addTab(scroll, name)
            form = W.QFormLayout(box)
            margins = form.contentsMargins()
            margins.setTop(margins.top() + 10)
            form.setContentsMargins(margins)
            form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
            form.setVerticalSpacing(10)
            form.setHorizontalSpacing(18)
            return form

        def divider(form):
            line = W.QFrame()
            line.setObjectName("divider")
            line.setFixedHeight(1)
            form.addRow(line)

        def option(form, title, description, checked):
            if form.rowCount():
                divider(form)
            toggle = AutoSwitch(title)
            toggle.setProperty("aligned", True)
            toggle.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Fixed)
            toggle.setChecked(checked)
            group = W.QVBoxLayout()
            group.setSpacing(0)
            group.addWidget(toggle)
            hint = label(description, "count")
            hint.setWordWrap(True)
            group.addWidget(hint)
            form.addRow(group)
            return toggle

        general = page("일반")
        self.restore = option(
            general,
            "마지막 탐색 상태 복원",
            "시작할 때 검색어, 분류, 폴더와 선택한 파일을 복원합니다.",
            restore,
        )
        self.compact = option(
            general,
            "촘촘한 파일 목록",
            "행 높이를 줄여 한 화면에 더 많은 파일을 표시합니다.",
            parent.settings.value("compact", False, type=bool),
        )
        divider(general)
        self.family = ComboBox()
        self.family.addItems(FONT_CHOICES)
        self.family.setCurrentText(display_family(settings))
        general.addRow("화면 글꼴", self.family)
        self.font_size = ComboBox()
        self.font_size.addItems([f"{n} px" for n in range(13, 19)])
        self.font_size.setCurrentText(f"{settings.value('fontSize', 15)} px")
        general.addRow("글자 크기", self.font_size)
        self.row_height = ComboBox()
        self.row_height.addItems(["34 px", "38 px", "42 px", "46 px", "50 px"])
        self.row_height.setCurrentText(f"{settings.value('rowHeight', 42)} px")
        general.addRow("기본 행 높이", self.row_height)
        self.compact.toggled.connect(self.row_height.setDisabled)
        self.row_height.setDisabled(self.compact.isChecked())
        self.scale = ComboBox()
        self.scale.addItems(["90%", "100%", "110%", "125%", "150%"])
        self.scale.setCurrentText(settings.value("scale", "100%"))
        general.addRow("화면 배율 · 재시작 후", self.scale)
        self.preview = label("발걸음 · SoundVault  00:01:250", "preview")
        general.addRow("글꼴 미리보기", self.preview)
        self.family.currentTextChanged.connect(self.update_preview)
        self.font_size.currentTextChanged.connect(self.update_preview)
        self.update_preview()
        playback = page("재생")
        playback.addRow(label("오디오 출력", "section"))
        self.device = ComboBox()
        self.device.setSizeAdjustPolicy(
            W.QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        self.device.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Fixed)
        self.refresh_devices(settings.value("device", ""))
        device_line = W.QHBoxLayout()
        device_line.addWidget(self.device, 1)
        refresh = W.QPushButton()
        refresh.setIcon(icon("refresh"))
        refresh.setToolTip("출력 장치 새로고침")
        refresh.setAccessibleName(refresh.toolTip())
        refresh.clicked.connect(lambda: self.refresh_devices(self.device.currentData()))
        device_line.addWidget(refresh)
        playback.addRow("출력 장치", device_line)
        self.volume = W.QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        level = label("", "section")
        level.setFixedWidth(56)
        self.volume.valueChanged.connect(lambda n: level.setText(f"{n}%"))
        self.volume.setValue(
            settings.value("defaultVolume", parent.volume.value(), type=int)
        )
        level.setText(f"{self.volume.value()}%")
        volume_line = W.QHBoxLayout()
        volume_line.addWidget(self.volume)
        volume_line.setSpacing(18)
        volume_line.addWidget(level)
        playback.addRow("기본 음량", volume_line)
        divider(playback)
        playback.addRow(label("시작할 때 적용할 재생 옵션", "section"))
        self.auto = option(
            playback,
            "자동 재생",
            "목록에서 파일을 선택하면 바로 재생합니다.",
            settings.value("startAuto", True, type=bool),
        )
        self.repeat = option(
            playback,
            "파일 전체 반복",
            "재생이 끝나면 같은 파일을 처음부터 다시 재생합니다.",
            settings.value("startRepeat", False, type=bool),
        )
        self.reset_requested = False
        self.initial_auto = self.auto.isChecked()
        self.initial_repeat = self.repeat.isChecked()
        self.initial_volume = self.volume.value()
        library = page("라이브러리")
        library.addRow(label("등록한 폴더 · 파일 수", "section"))
        self.roots = W.QTreeWidget()
        self.roots.setHeaderLabels(["폴더 경로", "파일 수"])
        self.roots.setRootIsDecorated(False)
        self.roots.header().setStretchLastSection(False)
        self.roots.header().setSectionResizeMode(0, W.QHeaderView.Stretch)
        self.roots.setColumnWidth(1, 92)
        self.roots.setFont(path_font(self.font()))
        self.roots.setTextElideMode(Qt.ElideMiddle)
        self.roots.setFixedHeight(162)
        library.addRow(self.roots)
        tools = W.QHBoxLayout()
        tools.setSpacing(6)
        for title, callback in [
            ("폴더 추가", self.add_root),
            ("등록 해제", self.remove_root),
            ("백업", parent.backup_library),
            ("복원", self.restore_library),
        ]:
            btn = W.QPushButton(title)
            if title == "등록 해제":
                self.remove_button = btn
                self.roots.currentItemChanged.connect(
                    lambda item, old: self.remove_button.setEnabled(
                        item is not None and not self.owner.scanning
                    )
                )
            btn.clicked.connect(callback)
            tools.addWidget(btn)
        library.addRow(tools)
        library.addRow(label("폴더 변경과 백업·복원은 즉시 적용됩니다.", "count"))
        self.start_scan = option(
            library,
            "시작할 때 자동 스캔",
            "등록한 폴더의 변경 사항을 백그라운드에서 확인합니다.",
            settings.value("startScan", False, type=bool),
        )
        self.rescan = option(
            library, "저장 후 다시 스캔", "지금 한 번만 전체 폴더를 검사합니다.", False
        )
        self.load_roots()
        parent.library_changed.connect(self.load_roots)
        form = page("단축키")
        self.key_search = W.QLineEdit(placeholderText="기능 또는 단축키 검색")
        self.key_search.addAction(icon("search"), W.QLineEdit.LeadingPosition)
        self.key_search.setClearButtonEnabled(True)
        form.addRow(self.key_search)
        form.addRow(label("키 입력란을 클릭하고 새 키 조합을 누르세요.", "count"))
        self.groups = {}
        self.key_rows = {}
        self.inputs = {}
        self.key_resets = {}
        sections = {
            "검색": ("탐색", "search"),
            "재생 / 일시 정지": ("재생", "wave"),
            "즐겨찾기 전환": ("파일 관리", "folder"),
        }
        for name, default in DEFAULTS.items():
            if name in sections:
                group, symbol = sections[name]
                card = W.QFrame()
                card.setObjectName("keyCard")
                rows = W.QVBoxLayout(card)
                rows.setContentsMargins(13, 9, 13, 10)
                rows.setSpacing(6)
                heading = W.QHBoxLayout()
                glyph = W.QLabel()
                glyph.setPixmap(icon(symbol, MINT).pixmap(17, 17))
                heading.addWidget(glyph)
                heading.addWidget(label(group, "keyHeading"), 1)
                rows.addLayout(heading)
                rule = W.QFrame()
                rule.setObjectName("divider")
                rule.setFixedHeight(1)
                rows.addWidget(rule)
                form.addRow(card)
                members = []
                self.groups[group] = (card, members)
            members.append(name)
            row = W.QWidget()
            rows.addWidget(row)
            self.key_rows[name] = row
            line = W.QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(10)
            line.addWidget(W.QLabel(name), 1)
            edit = W.QKeySequenceEdit(G.QKeySequence(keys.get(name, default)))
            edit.setAccessibleName(name)
            edit.setMaximumSequenceLength(1)
            edit.findChild(W.QLineEdit).setAlignment(Qt.AlignCenter)
            self.inputs[name] = edit
            line.addWidget(edit, 1)
            undo = W.QPushButton("복원")
            undo.setAccessibleName(f"{name} 기본 단축키 복원")
            undo.setToolTip(f"기본값으로 복원 · {default}")
            undo.clicked.connect(
                lambda checked=False, n=name: self.inputs[n].setKeySequence(
                    G.QKeySequence(DEFAULTS[n])
                )
            )
            self.key_resets[name] = undo
            line.addWidget(undo)
        self.no_keys = label("일치하는 단축키가 없습니다.", "count")
        self.no_keys.setAlignment(Qt.AlignCenter)
        self.no_keys.hide()
        form.addRow(self.no_keys)
        self.warning = label("", "warning")
        self.warning.setFixedHeight(26)
        layout.addWidget(self.warning)
        self.key_search.textChanged.connect(self.filter_keys)
        for field in self.inputs.values():
            field.keySequenceChanged.connect(self.validate_keys)
        reset = W.QPushButton("기본 단축키 복원")
        reset.clicked.connect(self.defaults)
        self.save_button = save = W.QPushButton("저장")
        save.setObjectName("primary")
        save.clicked.connect(self.accept)
        form.addRow(reset)
        buttons = W.QHBoxLayout()
        layout.addLayout(buttons)
        cancel = W.QPushButton("취소")
        cancel.clicked.connect(self.reject)
        reset_all = W.QPushButton("설정 초기화")
        reset_all.clicked.connect(self.reset_all)
        buttons.addWidget(reset_all)
        save.setFixedWidth(96)
        cancel.setFixedWidth(96)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        from about import add_about

        add_about(self, page("정보"))
        self.validate_keys()
        dark_caption(self)

    def filter_keys(self):
        text = self.key_search.text().strip().casefold()
        found = False
        for group, (card, names) in self.groups.items():
            matches = []
            for name in names:
                key = self.inputs[name].keySequence().toString()
                visible = text in f"{group} {name} {key}".casefold()
                self.key_rows[name].setVisible(visible)
                matches.append(visible)
            card.setVisible(any(matches))
            found |= any(matches)
        self.no_keys.setVisible(not found)

    def refresh_devices(self, current):
        self.device.clear()
        self.device.addItem("시스템 기본 장치", "")
        for name in output_devices():
            self.device.addItem(name, name)
        self.device.setCurrentIndex(max(0, self.device.findData(current)))

    def update_preview(self):
        family = self.family.currentText()
        size = int(self.font_size.currentText().split()[0])
        self.preview.setStyleSheet(
            f'font-family:"{family}";font-size:{size}px;color:{MINT}'
        )

    def validate_keys(self):
        values = [e.keySequence().toString() for e in self.inputs.values()]
        duplicates = [k for k in values if k and values.count(k) > 1]
        message = (
            f"단축키 중복 · {duplicates[0]}"
            if duplicates
            else ""
            if all(values)
            else "단축키를 입력하세요."
        )
        for name, field in self.inputs.items():
            key = field.keySequence().toString()
            self.key_resets[name].setEnabled(key != DEFAULTS[name])
            color = (
                "#ff907f"
                if not key or key in duplicates
                else MINT
                if key != DEFAULTS[name]
                else None
            )
            field.setStyleSheet(
                f"QLineEdit {{border:1px solid {color}}}" if color else ""
            )
        self.warning.setVisible(bool(message))
        self.warning.setText(message)
        self.save_button.setEnabled(not message)

    def load_roots(self):
        self.roots.clear()
        self.remove_button.setEnabled(False)
        for path, count in self.owner.db.execute(
            "SELECT roots.path,count(files.path) FROM roots LEFT JOIN files ON files.root=roots.path GROUP BY roots.path ORDER BY roots.path"
        ):
            item = W.QTreeWidgetItem(self.roots, [path, f"{count:,}"])
            item.setIcon(
                0, icon("folder", self.owner.colors.get(("folder", path), "#dce7ee"))
            )
            item.setData(0, Qt.UserRole, path)
            item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            item.setToolTip(0, path)
        self.rescan.setEnabled(
            bool(self.roots.topLevelItemCount()) and not self.owner.scanning
        )

    def add_root(self):
        if self.owner.scanning:
            W.QMessageBox.information(
                self, "폴더 추가", "스캔이 끝난 후 다시 시도하세요."
            )
            return
        folder = W.QFileDialog.getExistingDirectory(self, "오디오 폴더 추가")
        if folder:
            self.owner.register_folders([folder])
            self.load_roots()

    def remove_root(self):
        item = self.roots.currentItem()
        if item and not self.owner.scanning:
            self.owner.remove_root(item.data(0, Qt.UserRole))
            self.load_roots()

    def restore_library(self):
        if self.owner.restore_library():
            self.load_roots()

    def reset_all(self):
        self.reset_requested = True
        self.check_updates.setChecked(True)
        self.scale.setCurrentText("100%")
        self.restore.setChecked(True)
        self.compact.setChecked(False)
        self.auto.setChecked(True)
        self.repeat.setChecked(False)
        self.volume.setValue(80)
        self.device.setCurrentIndex(0)
        self.start_scan.setChecked(False)
        self.family.setCurrentIndex(0)
        self.font_size.setCurrentText("15 px")
        self.row_height.setCurrentText("42 px")
        self.rescan.setChecked(False)
        self.defaults()

    def defaults(self):
        for name, key in DEFAULTS.items():
            self.inputs[name].setKeySequence(G.QKeySequence(key))

    def accept(self):
        self.keys = {k: v.keySequence().toString() for k, v in self.inputs.items()}
        if not all(self.keys.values()) or len(set(self.keys.values())) != len(
            self.keys
        ):
            W.QMessageBox.warning(
                self, "단축키", "빈 단축키나 중복된 조합을 수정하세요."
            )
            return
        super().accept()


class PathDelegate(RowDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.font = path_font(option.font)
        option.textElideMode = Qt.ElideLeft
        option.features &= ~W.QStyleOptionViewItem.WrapText


class ElidedLabel(W.QLabel):
    def __init__(self, lines=1):
        super().__init__()
        self.lines = lines
        self.full_text = ""
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)

    def set_value(self, value):
        self.full_text = value
        self.setToolTip(value)
        self.update_text()

    def update_text(self):
        width = max(1, self.contentsRect().width() - 4)
        text = self.full_text
        metrics = self.fontMetrics()
        if self.lines == 2 and metrics.horizontalAdvance(text) > width:
            layout = G.QTextLayout(text, self.font())
            options = G.QTextOption()
            options.setWrapMode(G.QTextOption.WrapAnywhere)
            layout.setTextOption(options)
            layout.beginLayout()
            first = layout.createLine()
            first.setLineWidth(width)
            layout.endLayout()
            # QTextLine offsets use UTF-16, including for emoji in filenames.
            raw = text.encode("utf-16-le")
            split = first.textLength() * 2
            prefix = raw[:split].decode("utf-16-le")
            rest = raw[split:].decode("utf-16-le")
            text = prefix + "\n" + metrics.elidedText(rest, Qt.ElideMiddle, width)
        else:
            text = metrics.elidedText(text, Qt.ElideMiddle, width)
        self.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_text()


def path_font(base):
    font = G.QFont(base)
    font.setFamilies(["Segoe UI", "DejaVu Sans", "Pretendard", "Malgun Gothic"])
    return font


class TagList(W.QListWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.setDragDropMode(W.QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragDropOverwriteMode(False)
        self.model().rowsMoved.connect(self.remember)

    def remember(self, *_):
        self.settings.setValue(
            "tagOrder", [self.item(i).data(Qt.UserRole) for i in range(1, self.count())]
        )

    def dropEvent(self, event):
        pos = event.position().toPoint()
        if (
            self.currentRow() <= 0
            or pos.y() < self.visualItemRect(self.item(0)).bottom()
        ):
            event.ignore()
            return
        super().dropEvent(event)


class TagCompleter(W.QCompleter):
    def eventFilter(self, obj, event):
        # Qt normally consumes Enter inside its popup. Commit a highlighted
        # suggestion on Enter, but let a mouse click only fill the editor.
        if (
            event.type() == C.QEvent.KeyPress
            and event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and obj is self.popup()
        ):
            current = obj.currentIndex()
            edit = self.widget()
            if current.isValid():
                edit.setText(self.pathFromIndex(current))
            obj.hide()
            edit.returnPressed.emit()
            return True
        return super().eventFilter(obj, event)

    def splitPath(self, text):
        return [text.rsplit(",", 1)[-1].lstrip()]

    def pathFromIndex(self, index):
        prefix, sep, _ = self.widget().text().rpartition(",")
        return prefix + sep + super().pathFromIndex(index)


class TagButtons(W.QWidget):
    removed = C.Signal(str)

    def __init__(self):
        super().__init__()
        self.grid = W.QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        self.hide()

    def rebuild(self, tags, colors):
        while self.grid.count():
            btn = self.grid.takeAt(0).widget()
            btn.hide()
            btn.deleteLater()
        self.setVisible(bool(tags))
        for i, tag in enumerate(tags):
            title = self.fontMetrics().elidedText(tag, Qt.ElideRight, 86)
            chip = W.QPushButton(title.replace("&", "&&") + "  ×")
            chip.setObjectName("chip")
            color = colors.get(("tag", tag), MINT)
            chip.setStyleSheet(
                f"#chip {{border:1px solid {color};color:{color if G.QColor(color).lightness() > 115 else '#eefaff'};background:#15242b}} #chip:hover {{background:#263d47}}"
            )
            chip.setToolTip(f"{tag} 제거")
            chip.clicked.connect(lambda checked=False, t=tag: self.removed.emit(t))
            self.grid.addWidget(chip, i // 2, i % 2)


def disclosure(text, content):
    toggle = W.QToolButton()
    toggle.setText(text)
    toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    toggle.setCheckable(True)
    toggle.setChecked(True)
    toggle.setArrowType(Qt.DownArrow)

    def update(opened):
        content.setVisible(opened)
        toggle.setArrowType(Qt.DownArrow if opened else Qt.RightArrow)

    toggle.toggled.connect(update)
    return toggle
