import os
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

from PySide6 import QtCore as C
from PySide6 import QtGui as G
from PySide6 import QtWidgets as W

import library as lib
from about import Updates, VERSION
from audio import Player, output_devices, waveform
from collection_ui import CollectionTree
from widgets import (
    ASSETS,
    DEFAULTS,
    display_family,
    KIND_COLORS,
    AutoSwitch,
    ComboBox,
    CountDelegate,
    ElidedLabel,
    FileTable,
    FolderTree,
    KindDelegate,
    PathDelegate,
    Preferences,
    TagButtons,
    TagCompleter,
    TagDelegate,
    TagList,
    dark_caption,
    disclosure,
    icon,
    label,
    palette_color,
    path_font,
)

Qt = C.Qt
mint = "#40f2cb"


class Wave(W.QWidget):
    levels = (1, 1.5, 2, 4, 8, 16)
    scroll_units = 12000  # Divisible by every zoom level, including 1.5.
    changed = C.Signal(float)
    seek = C.Signal(int)
    press = hover = None

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(95)
        self.setMouseTracking(True)
        self.zoom = 1
        self.scroll = W.QScrollBar(Qt.Horizontal)
        self.scroll.valueChanged.connect(lambda: self.update())
        self.scroll.hide()
        self.setCursor(Qt.PointingHandCursor)
        self.peaks = []
        self.position = self.duration = 0

    def step_zoom(self, direction, anchor=0.5):
        index = self.levels.index(self.zoom) + direction
        if 0 <= index < len(self.levels):
            self.set_zoom(self.levels[index], anchor)

    def set_zoom(self, factor, anchor=0.5):
        pos = self.offset + anchor / self.zoom
        self.zoom = min(self.levels, key=lambda level: abs(level - factor))
        page = round(self.scroll_units / self.zoom)
        self.scroll.setRange(0, self.scroll_units - page)
        self.scroll.setPageStep(page)
        self.scroll.setValue(round((pos - anchor / self.zoom) * self.scroll_units))
        self.scroll.setVisible(self.zoom > 1)
        self.changed.emit(self.zoom)
        self.update()

    @property
    def offset(self):
        return self.scroll.value() / self.scroll_units

    def wheelEvent(self, event):
        if self.duration and event.angleDelta().y():
            self.step_zoom(
                1 if event.angleDelta().y() > 0 else -1,
                event.position().x() / max(1, self.width() - 1),
            )
            event.accept()
        else:
            event.ignore()

    def time_at(self, x):
        fraction = min(1, max(0, x / max(1, self.width() - 1)))
        return round((self.offset + fraction / self.zoom) * self.duration)

    def pixel(self, ms):
        return round(
            (ms / max(1, self.duration) - self.offset) * self.width() * self.zoom
        )

    def mousePressEvent(self, event):
        if self.duration and event.button() == Qt.LeftButton:
            self.press = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if (
            self.press is not None
            and (event.position().toPoint() - self.press).manhattanLength() >= 4
        ):
            self.press = None
        self.hover = (
            event.position().toPoint().x()
            if self.rect().contains(event.position().toPoint())
            else None
        )
        self.update()

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if (
                self.press is not None
                and (event.position().toPoint() - self.press).manhattanLength() < 4
            ):
                self.seek.emit(self.time_at(event.position().toPoint().x()))
            self.press = None

    def paintEvent(self, event):
        p = G.QPainter(self)
        w, h = self.width(), self.height()
        if not self.duration:
            p.setPen(G.QColor("#99adb9"))
            p.drawText(self.rect(), Qt.AlignCenter, "파일을 선택하면 파형이 표시됩니다")
            return
        ruler = p.fontMetrics().height() + 10
        mid = (h + ruler) // 2
        p.setPen(G.QColor("#2b3b43"))
        p.drawLine(0, mid, w, mid)
        label_width = p.fontMetrics().horizontalAdvance(lib.clock(self.duration)) + 12
        steps = max(1, w // max(160, 2 * label_width))
        for i in range(steps + 1):
            x = round((w - 1) * i / steps)
            p.setPen(G.QColor("#25343a"))
            p.drawLine(x, ruler, x, h)
            if self.duration:
                p.setPen(G.QColor("#b6ccd3"))
                ms = round(self.duration * (self.offset + i / (steps * self.zoom)))
                left = min(max(0, x - label_width // 2), w - label_width)
                p.drawText(
                    C.QRect(left, 0, label_width, ruler), Qt.AlignCenter, lib.clock(ms)
                )

        cursor = self.pixel(self.position)
        p.fillRect(
            0, ruler, max(0, min(cursor, w)), h - ruler, G.QColor(64, 242, 203, 35)
        )
        if self.peaks:
            n = len(self.peaks)
            p.setPen(G.QColor(mint if cursor > 0 else "#708a99"))
            for x in range(w):
                if x == cursor:
                    p.setPen(G.QColor("#708a99"))
                start = min(n - 1, int(n * (self.offset + x / (w * self.zoom))))
                end = int(n * (self.offset + (x + 1) / (w * self.zoom)))
                amplitude = int(
                    max(self.peaks[start : max(start + 1, end)]) * (h - ruler - 4) / 2
                )
                p.drawLine(x, mid - amplitude, x, mid + amplitude)

        def marker(x, ms, color, y):
            box = C.QRect(
                max(0, min(x + 4, w - label_width)),
                y,
                label_width,
                p.fontMetrics().height() + 4,
            )
            p.fillRect(x, ruler, 2, h - ruler, color)
            p.fillRect(box, color)
            p.setPen(G.QColor("#08191b"))
            p.drawText(box, Qt.AlignCenter, lib.clock(ms))

        if 0 <= cursor <= w:
            marker(
                min(cursor, w - 2),
                self.position,
                G.QColor(mint),
                h - p.fontMetrics().height() - 4,
            )
        if self.hover is not None:
            marker(self.hover, self.time_at(self.hover), G.QColor("#ffb365"), ruler)


class Signals(C.QObject):
    result = C.Signal(object, object, object)
    progress = C.Signal(str)


class Task(C.QRunnable):
    def __init__(self, signals, fn, done):
        super().__init__()
        self.signals, self.fn, self.done = signals, fn, done

    def run(self):
        try:
            value = self.fn()
        except Exception as exc:  # noqa: BLE001 - report worker and audio backend errors to the user
            self.signals.result.emit(self.done, None, str(exc))
        else:
            self.signals.result.emit(self.done, value, None)


def bar(parent, *items):
    line = W.QHBoxLayout()
    parent.addLayout(line)
    for item in items:
        if item is None:
            line.addStretch()
        else:
            line.addWidget(item)
    return line


def button(text, fn, check=False):
    b = W.QPushButton(text)
    b.setCheckable(check)
    b.clicked.connect(fn)
    b.setCursor(Qt.PointingHandCursor)
    return b


def panel(layout, width=0):
    box = W.QFrame()
    if width:
        box.setFixedWidth(width)
    if isinstance(layout, W.QSplitter):
        layout.addWidget(box)
    else:
        layout.addWidget(box, 0 if width else 1)
    return W.QVBoxLayout(box)


class SideMenu(W.QMenu):
    """Keep a submenu beside its parent, including near the screen edges."""

    def __init__(self, parent, image, title):
        super().__init__(title, parent)
        self.setIcon(image)
        parent.addMenu(self)
        self.aboutToShow.connect(self.fit_items)

    def fit_items(self):
        # Reserve one row for overflow so even large collections stay reachable.
        actions = self.actions()
        if len(actions) < 3:
            return
        height = self.parentWidget().height()
        first = self.actionGeometry(actions[0])
        for i, action in enumerate(actions):
            rect = self.actionGeometry(action)
            if rect.bottom() + 1 + first.top() > height and i >= 2:
                cut = i - 1
                if actions[cut].isSeparator():
                    cut += 1
                more = SideMenu(self, G.QIcon(), "더 보기")
                for item in actions[cut:]:
                    self.removeAction(item)
                    more.addAction(item)
                break

    def showEvent(self, event):
        super().showEvent(event)
        menu = self.parentWidget()
        parent = menu.geometry()
        screen = menu.screen().availableGeometry()
        right = parent.right() + 1
        left = parent.left() - self.width()
        x = right if right + self.width() <= screen.right() + 1 else left
        # Align the two action rows, accounting for each menu's own padding.
        y = parent.top() + menu.actionGeometry(self.menuAction()).top()
        if actions := self.actions():
            y -= self.actionGeometry(actions[0]).top()
        y = max(screen.top(), min(y, screen.bottom() + 1 - self.height()))
        self.move(max(screen.left(), x), y)


class Window(W.QWidget):
    library_changed = C.Signal()

    def __init__(self, path):
        super().__init__()
        self.setWindowTitle(f"AudioVault v{VERSION}")
        self.resize(
            min(1560, self.screen().availableGeometry().width() - 40),
            min(910, self.screen().availableGeometry().height() - 65),
        )
        self.path = path
        self.settings = C.QSettings(
            str(Path(path).with_suffix(".ini")), C.QSettings.IniFormat
        )
        self.apply_font()
        lib.setup(path)
        self.db = lib.connect(path)
        self.pool = C.QThreadPool(self)
        self.pool.setMaxThreadCount(4)
        self.updates = Updates(self)
        self.signals = Signals()
        self.signals.result.connect(self.finish)
        self.closed = self.scanning = False
        self.version = self.track = self.page = self.order = 0
        self.desc = False
        self.rows = []
        self.current = None
        self.player = Player()
        layout = W.QVBoxLayout(self)
        self.setAcceptDrops(True)
        self.setWindowIcon(G.QIcon(str(ASSETS / "AudioVault.ico")))
        dark_caption(self)
        self.logo = button("  AudioVault", self.home)
        self.logo.setObjectName("logo")
        self.logo.setIcon(icon("wave", mint))
        self.logo.setIconSize(C.QSize(40, 40))
        self.logo.setToolTip("홈으로 이동 · 파일 선택 해제 및 필터와 정렬 초기화")
        self.logo.setAccessibleName("AudioVault 홈")
        self.query = W.QLineEdit(placeholderText="파일명, 태그, 메모, 폴더 검색")
        self.query.addAction(icon("search"), W.QLineEdit.LeadingPosition)
        self.query.setClearButtonEnabled(True)
        self.query.setAcceptDrops(False)
        key = label("Ctrl + K", "key")
        key.setParent(self.query)
        key.setAttribute(Qt.WA_TransparentForMouseEvents)
        key.adjustSize()
        self.query.setTextMargins(0, 0, key.width() + 8, 0)
        self.key = key
        self.query.textChanged.connect(lambda text: self.key.setVisible(not text))
        self.query.installEventFilter(self)
        self.add = button(" 폴더 추가", self.add_folder)
        self.add.setIcon(icon("plus", "#0b191c"))
        self.add.setObjectName("primary")
        self.rescan = button(" 다시 스캔", lambda: self.scan(self.roots()))
        self.rescan.setIcon(icon("refresh"))
        for control in (self.rescan, self.add):
            control.setStyleSheet(
                'QPushButton {font-family:"Pretendard";font-weight:400;font-size:16px;padding:9px 14px;}'
            )
        settings = button("", self.preferences)
        settings.setIcon(icon("settings"))
        settings.setToolTip("설정")
        settings.setAccessibleName("설정")
        header = bar(layout, self.logo, self.query, self.rescan, self.add, settings)
        header.insertSpacing(1, 24)
        self.body = W.QSplitter(Qt.Horizontal)
        self.body.setObjectName("workspace")
        self.body.setChildrenCollapsible(False)
        layout.addWidget(self.body, 1)
        side_scroll = W.QScrollArea()
        side_scroll.setMinimumWidth(205)
        side_scroll.setWidgetResizable(True)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body.addWidget(side_scroll)
        side_panel = W.QFrame()
        side_scroll.setWidget(side_panel)
        side = W.QVBoxLayout(side_panel)
        side.parentWidget().setObjectName("sidebar")
        side.addWidget(label("라이브러리", "section"))
        self.nav = W.QListWidget()
        self.nav.setItemDelegate(CountDelegate(self.nav))
        self.navNames = ["전체 사운드", "즐겨찾기", "최근 재생"]
        self.nav.addItems(self.navNames)
        for i, (name, color) in enumerate(
            [("wave", mint), ("star", "#ffce54"), ("clock", "#cad8de")]
        ):
            self.nav.item(i).setIcon(icon(name, color))
        self.nav.setFixedHeight(123)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setCurrentRow(0)
        side.addWidget(self.nav)
        self.unregister = button("등록 해제", self.remove)
        self.unregister.setObjectName("small")

        self.folders = FolderTree(self.settings)
        self.folders.setContextMenuPolicy(Qt.CustomContextMenu)
        self.folders.customContextMenuRequested.connect(self.folder_menu)
        self.folder_toggle = disclosure("폴더", self.folders)

        self.side_split = W.QSplitter(Qt.Vertical)
        self.side_split.setObjectName("sidebarSections")
        self.side_split.setChildrenCollapsible(False)
        self.collections = CollectionTree(self)
        self.collection_toggle = disclosure("컬렉션", self.collections)
        add_collection = button("", lambda: self.collections.edit_project())
        add_collection.setIcon(icon("plus", mint))
        add_collection.setObjectName("mini")
        add_collection.setToolTip("새 컬렉션")
        self.collections.itemClicked.connect(
            lambda *_: (
                self.collections.edit_project() if not self.collections.rows else None
            )
        )
        for toggle, action, tree in [
            (self.collection_toggle, add_collection, self.collections),
            (self.folder_toggle, self.unregister, self.folders),
        ]:
            box = W.QWidget()
            section = W.QVBoxLayout(box)
            section.setContentsMargins(0, 0, 0, 0)
            bar(section, toggle, None, action)
            section.addWidget(tree)
            toggle.toggled.connect(
                lambda opened, b=box, a=action: b.setMaximumHeight(
                    16777215 if opened else a.sizeHint().height() + 5
                )
            )
            self.side_split.addWidget(box)
        tags_box = W.QWidget()
        tags_layout = W.QVBoxLayout(tags_box)
        tags_layout.setContentsMargins(0, 0, 0, 0)
        self.tags = TagList(self.settings)
        self.tags.setObjectName("tagList")
        for view in (self.collections, self.folders, self.tags):
            view.setIconSize(C.QSize(16, 16))
        self.tags.setMinimumHeight(40)
        self.tags.setItemDelegate(CountDelegate(self.tags, right_margin=7))
        self.tags.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tags.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tags.customContextMenuRequested.connect(self.tag_menu)
        self.tag_toggle = disclosure("태그", self.tags)
        tags_layout.addWidget(self.tag_toggle)
        self.tag_toggle.toggled.connect(
            lambda opened: tags_box.setMaximumHeight(
                16777215 if opened else self.tag_toggle.sizeHint().height()
            )
        )

        tags_layout.addWidget(self.tags)
        self.no_tags = label("등록된 태그가 없습니다", "count")
        tags_layout.addWidget(self.no_tags)
        self.tag_toggle.toggled.connect(lambda _: self.show_tags())
        self.side_split.addWidget(tags_box)
        self.side_split.setSizes([164, 170, 140])
        side.addWidget(self.side_split, 1)
        self.browser_split = W.QSplitter(Qt.Horizontal)
        self.browser_split.setChildrenCollapsible(False)
        self.main_split = W.QSplitter(Qt.Vertical)
        self.main_split.setChildrenCollapsible(False)
        content = W.QWidget()
        workspace = W.QVBoxLayout(content)
        workspace.setContentsMargins(0, 0, 0, 0)
        self.body.addWidget(content)
        self.body.setStretchFactor(1, 1)
        self.body.setSizes([235, 1100])
        workspace.addWidget(self.main_split, 1)
        self.main_split.addWidget(self.browser_split)
        center = panel(self.browser_split)
        center.parentWidget().setMinimumWidth(380)
        self.heading = label("전체 사운드", "heading")
        self.heading.setTextFormat(Qt.PlainText)
        self.heading.setMinimumWidth(0)
        self.total = label("", "count")
        bar(center, self.heading, self.total, None)
        self.tabs = W.QTabBar()
        self.tabs.setDrawBase(False)
        tips = {
            "Music": "Music · 음악",
            "SFX": "Sound Effects · 효과음",
            "AMB": "Ambience · 빗소리, 바람 소리 같은 환경음",
            "Voice": "Voice · 대사, 내레이션 등 목소리",
        }
        for t in ["전체", *lib.KINDS, "미분류"]:
            index = self.tabs.addTab(t)
            if t in tips:
                self.tabs.setTabToolTip(index, tips[t])
        self.limit = ComboBox()
        self.limit.addItems(
            ["전체 길이", "1초 이하", "5초 이하", "30초 이하", "1분 이하"]
        )
        self.sort_reset = button(
            "정렬 초기화", lambda: self.nav_changed(self.nav.currentRow())
        )
        self.sort_reset.setToolTip("파일명 오름차순으로 복원 · 최근 재생에서는 최신순")
        bar(center, self.tabs, None, self.sort_reset, self.limit)
        self.table = t = FileTable()
        t.customContextMenuRequested.connect(self.file_menu)
        t.setSortingEnabled(False)
        t.setHorizontalScrollMode(W.QAbstractItemView.ScrollPerPixel)
        t.setHorizontalHeaderLabels(lib.HEADERS)
        t.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        t.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        t.setShowGrid(False)
        t.verticalHeader().hide()
        t.setWordWrap(False)
        self.set_density(self.settings.value("compact", False, type=bool))
        t.setItemDelegateForColumn(6, PathDelegate(t))
        t.setItemDelegateForColumn(7, TagDelegate(t))
        t.setItemDelegateForColumn(1, KindDelegate(t))
        t.setMouseTracking(True)
        head = t.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        head.setSectionResizeMode(W.QHeaderView.Interactive)
        head.setMinimumSectionSize(55)
        for i, width in enumerate([330, 74, 65, 107, 96, 156, 170, 165]):
            t.setColumnWidth(i, width)
        head.sectionClicked.connect(self.sort)
        self.stack = W.QStackedWidget()
        center.addWidget(self.stack, 1)
        self.stack.addWidget(t)
        self.empty = W.QWidget()
        self.stack.addWidget(self.empty)
        self.has_files = False
        empty = W.QVBoxLayout(self.empty)
        empty.addStretch()
        art = W.QLabel()
        art.setPixmap(icon("folder", mint).pixmap(54, 54))
        self.prompt = label("", "heading")
        self.hint = label("", "count")
        self.action = button("폴더 추가", self.empty_action)
        self.action.setObjectName("primary")
        for w in (art, self.prompt, self.hint, self.action):
            empty.addWidget(w, 0, Qt.AlignCenter)
        empty.setSpacing(13)
        empty.addStretch()
        self.details = W.QWidget()
        self.details.setAttribute(Qt.WA_StyledBackground)
        detail_layout = W.QVBoxLayout(self.details)
        detail_layout.setContentsMargins(1, 0, 0, 10)
        self.detail_scroll = scroll = W.QScrollArea()
        self.details.setMinimumWidth(294)
        self.details.setMaximumWidth(800)
        scroll.setWidgetResizable(True)
        self.browser_split.addWidget(self.details)
        self.browser_split.setStretchFactor(0, 1)
        self.browser_split.setStretchFactor(1, 0)
        self.browser_split.setSizes([950, 310])
        content = W.QWidget()
        scroll.setWidget(content)
        right = W.QVBoxLayout(content)
        right.setSpacing(5)
        self.details.setObjectName("details")
        close = button("", self.details.hide)
        close.setIcon(icon("x"))
        close.setToolTip("상세 정보 닫기")
        header = bar(detail_layout, label("상세 정보", "heading"), None, close)
        header.setContentsMargins(9, 8, 9, 0)
        self.info = ElidedLabel(lines=2)
        self.info.setObjectName("fileName")
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.copy_name = button("", lambda: self.copy_files(self.selected(), "name"))
        self.copy_name.setFixedWidth(36)
        self.copy_name.setIcon(icon("copy"))
        self.copy_name.setObjectName("mini")
        self.copy_name.setToolTip("파일명 복사")
        filename = bar(detail_layout, self.info, self.copy_name)
        filename.setContentsMargins(10, 0, 10, 0)
        detail_layout.addWidget(scroll)
        right.setContentsMargins(9, 0, 9, 8)
        self.meta = W.QWidget()
        form = W.QGridLayout(self.meta)
        form.setVerticalSpacing(2)
        form.setContentsMargins(0, 4, 0, 4)
        form.setColumnStretch(1, 1)
        self.fields = []
        for i, key in enumerate(
            [
                "형식",
                "재생 시간",
                "크기",
                "수정일시",
                "샘플레이트",
                "인코딩",
                "채널",
                "경로",
            ]
        ):
            if key == "경로":
                value = ElidedLabel()
                value.setFont(path_font(value.font()))
                value.setObjectName("field")
            else:
                value = label("", "field")
                value.setTextFormat(Qt.PlainText)
                value.setTextInteractionFlags(Qt.TextSelectableByMouse)
                value.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
                value.setWordWrap(True)
            form.addWidget(label(key, "fieldName"), i, 0)
            form.addWidget(value, i, 1)
            self.fields.append(value)
        right.addWidget(self.meta)
        right.addSpacing(5)
        self.favorite = button("  즐겨찾기", self.star, True)
        self.favorite.setObjectName("favorite")
        self.reveal_button = button("", lambda: self.reveal(self.current["path"]))
        self.reveal_button.setIcon(icon("folder"))
        self.reveal_button.setToolTip("탐색기에서 열기")
        self.reveal_button.setText("  위치 열기")
        actions = bar(right, self.reveal_button, self.favorite)
        for index, control in enumerate((self.reveal_button, self.favorite)):
            control.setStyleSheet("padding:8px 3px")
            actions.setStretch(index, 1)
        right.addSpacing(6)
        divider = W.QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        right.addWidget(divider)
        right.addSpacing(6)
        self.kind = ComboBox()
        self.kind.addItems(["미분류", *lib.KINDS])
        bar(right, label("분류", "section"), self.kind).setStretch(1, 1)
        right.addSpacing(6)
        self.edit = W.QLineEdit(placeholderText="태그를 쉼표로 구분")
        bar(right, label("태그", "section"), self.edit).setStretch(1, 1)
        self.suggestions = C.QStringListModel(self)
        self.completer = TagCompleter(self.suggestions, self)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchContains)
        self.edit.setCompleter(self.completer)
        self.completer.popup().setStyleSheet(
            "QListView{background:#151f26;border:1px solid #405460;outline:0} QListView::item{padding:8px 12px} QListView::item:selected,QListView::item:hover{background:#094e46;color:#75f7df}"
        )
        self.chips = TagButtons()
        right.addWidget(self.chips)
        self.edit_paths = ()
        self.edit.returnPressed.connect(self.commit_tags)
        self.edit.setToolTip("쉼표로 구분하고 Enter로 태그 추가")
        self.chips.removed.connect(self.remove_tag)
        self.kind.activated.connect(self.save_kind)
        self.save_hint = label("", "count")
        self.save_hint.setWordWrap(True)
        self.hint_timer = C.QTimer(self, singleShot=True, interval=2000)
        self.hint_timer.timeout.connect(self.save_hint.clear)
        right.addSpacing(6)
        self.member_add = button("", self.membership_menu)
        self.member_add.setIcon(icon("plus", mint))
        self.member_add.setObjectName("mini")
        self.member_add.setToolTip("컬렉션에 추가")
        bar(right, label("컬렉션", "section"), None, self.member_add)
        self.members = W.QVBoxLayout()
        right.addLayout(self.members)
        right.addSpacing(6)
        self.memo_title = label("메모", "section")
        self.memo_title.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.memo = W.QPlainTextEdit()
        self.memo.setPlaceholderText("사용할 장면이나 작업 메모를 입력하세요")
        self.memo.setFixedHeight(76)
        self.memo_timer = C.QTimer(self, singleShot=True, interval=450)
        self.memo_dirty = False
        self.memo.textChanged.connect(self.queue_memo)
        self.memo_timer.timeout.connect(self.save_memo)
        bar(right, self.memo_title, self.memo).setStretch(1, 1)
        self.save_hint.setStyleSheet("font-size:13px")
        right.addWidget(self.save_hint)
        right.addStretch()
        self.details.hide()
        preview = W.QWidget()
        preview_layout = W.QVBoxLayout(preview)
        preview_layout.setContentsMargins(0, 5, 0, 0)
        self.main_split.addWidget(preview)
        self.title = ElidedLabel()
        self.title.set_value("미리듣기")
        self.title.setTextFormat(Qt.PlainText)
        self.title.setObjectName("track")
        self.title.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        self.audio_info = label("", "count")
        self.audio_info.setTextFormat(Qt.PlainText)
        self.wave = Wave()
        zoom_out = button("−", lambda: self.wave.step_zoom(-1))
        zoom_in = button("＋", lambda: self.wave.step_zoom(1))
        zoom_reset = button("1×", lambda: self.wave.set_zoom(1))
        for b, tip in [
            (zoom_out, "파형 축소"),
            (zoom_in, "파형 확대"),
            (zoom_reset, "전체 파형 보기"),
        ]:
            b.setObjectName("zoom")
            b.setToolTip(tip)
            b.setAccessibleName(tip)
        self.wave.changed.connect(lambda n: zoom_reset.setText(f"{n:g}×"))
        top = bar(
            preview_layout,
            self.title,
            self.audio_info,
            None,
            zoom_out,
            zoom_reset,
            zoom_in,
        )
        top.setStretch(0, 3)
        top.setStretch(2, 1)
        preview_layout.addWidget(self.wave, 1)
        preview_layout.addWidget(self.wave.scroll)
        self.main_split.setSizes([610, 190])
        self.play = button("", self.toggle)
        self.play.setFixedSize(50, 50)
        self.play.setObjectName("play")
        self.play.setIconSize(C.QSize(24, 24))
        self.playIcons = [icon("play", "#09171a"), icon("pause", "#09171a")]
        self.play.setIcon(self.playIcons[0])
        self.play.setAccessibleName("재생 및 일시 정지")
        self.play.setToolTip("재생 및 일시 정지 (Space)")
        self.timerLabel = W.QLabel()
        mono = G.QFontDatabase.systemFont(G.QFontDatabase.FixedFont)
        mono.setFamilies(
            ["Cascadia Mono", "Consolas", "DejaVu Sans Mono", mono.family()]
        )
        mono.setPixelSize(15)
        self.timerLabel.setFont(mono)
        self.wave.setFont(mono)
        self.fields[1].setFont(mono)
        self.time_font = G.QFont(mono)
        self.time_font.setWeight(G.QFont.Normal)
        self.time_font.setFamilies(["Consolas", "DejaVu Sans Mono", mono.family()])
        self.volume = volume = W.QSlider(Qt.Horizontal)
        volume.setRange(0, 100)
        volume.setValue(80)
        volume.setFixedWidth(150)
        volume.valueChanged.connect(self.update_volume)
        level = label("80%", "count")
        level.setFixedWidth(46)
        volume.valueChanged.connect(lambda v: level.setText(f"{v}%"))
        self.mute = speaker = button("", self.update_volume, True)
        speaker.setObjectName("speaker")
        speaker.setIconSize(C.QSize(20, 20))
        self.volume_icons = (icon("volume"), icon("volume-x"))
        speaker.setFixedSize(30, 32)
        self.update_volume()
        self.auto = AutoSwitch("자동 재생")
        self.repeat = button("", self.set_loop, True)
        previous = button("", lambda: self.move(-1))
        following = button("", lambda: self.move(1))
        for control, name, tip in [
            (self.repeat, "repeat", "반복"),
            (previous, "prev", "이전"),
            (following, "next", "다음"),
        ]:
            control.bright = icon(name)
            control.dim = icon(name, "#51616b")
            control.dim.addPixmap(control.dim.pixmap(24, 24), G.QIcon.Disabled)
            control.setIcon(control.bright)
            control.setIconSize(C.QSize(21, 21))
            control.setToolTip(tip)
            control.setAccessibleName(tip)
            control.setObjectName("transport")
        controls = bar(
            workspace,
            self.repeat,
            previous,
            self.play,
            following,
            self.timerLabel,
            None,
            self.auto,
            speaker,
            volume,
            level,
        )
        controls.insertSpacing(7, 20)
        self.prevpage = button("‹ 이전", lambda: self.refresh(self.page - 1))
        self.nextpage = button("다음 ›", lambda: self.refresh(self.page + 1))
        self.result_count = 0
        self.status = label("", "count")
        self.last_scan = label(self.settings.value("lastScan", ""), "count")
        self.cancel_scan = button("취소", self.stop_scan)
        self.cancel_scan.setObjectName("mini")
        self.cancel_scan.hide()
        self.notice_timer = C.QTimer(self, singleShot=True, interval=5000)
        self.notice_timer.timeout.connect(self.update_status)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setMinimumWidth(0)
        self.update_footer_height()
        self.status.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        self.signals.progress.connect(self.status.setText)
        self.paging = W.QLabel()
        rule = W.QFrame()
        rule.setFixedHeight(1)
        rule.setObjectName("divider")
        workspace.addWidget(rule)
        bar(
            workspace,
            self.status,
            self.cancel_scan,
            self.last_scan,
            self.prevpage,
            self.paging,
            self.nextpage,
        ).setStretch(0, 5)
        self.wave.seek.connect(self.seek)
        self.wave.setAccessibleDescription("클릭으로 이동 · 휠로 확대 및 축소")
        self.track_controls = [
            self.play,
            previous,
            following,
            zoom_in,
            zoom_out,
            zoom_reset,
            self.wave,
        ]
        self.enable_track(False)
        self.debounce = C.QTimer(self, singleShot=True, interval=180)
        self.debounce.timeout.connect(self.reset)
        self.query.textChanged.connect(lambda: self.debounce.start())
        for sig in [
            self.tabs.currentChanged,
            self.limit.currentIndexChanged,
            self.folders.itemSelectionChanged,
            self.tags.currentRowChanged,
        ]:
            sig.connect(self.reset)
        self.folders.itemSelectionChanged.connect(self.update_remove)
        self.nav.currentRowChanged.connect(self.nav_changed)
        t.itemSelectionChanged.connect(self.select)
        t.cellClicked.connect(
            lambda *_: self.details.show() if self.selected() else None
        )
        t.cellDoubleClicked.connect(
            lambda *_: (
                None if t.ctrl_selection or len(self.selected()) != 1 else self.start(0)
            )
        )
        self.bind_keys()
        self.timer = C.QTimer(self, interval=33)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.sidebar()
        self.restore_state()
        if self.settings.value("startScan", False, type=bool):
            self.scan(self.roots())

    def update_volume(self):
        muted = self.mute.isChecked()
        self.player.volume = 0 if muted else self.volume.value() / 100
        tip = "음소거 해제" if muted else "음소거"
        self.mute.setIcon(self.volume_icons[muted])
        self.mute.setToolTip(tip)
        self.mute.setAccessibleName(tip)

    def file_menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        rows = (
            self.selected()
            if self.table.selectionModel().isSelected(index)
            else [self.rows[index.row()]]
        )
        menu = self.build_file_menu(rows)
        self.table.mark_context(self.rows[index.row()]["path"])
        try:
            menu.exec(self.table.viewport().mapToGlobal(pos))
        finally:
            self.table.mark_context(None)
            menu.deleteLater()

    def membership_menu(self):
        menu = W.QMenu(self)
        self.collections.add_menu(menu, self.edit_paths)
        menu.exec(self.member_add.mapToGlobal(self.member_add.rect().bottomLeft()))
        menu.deleteLater()

    def show_memberships(self):
        while self.members.count():
            self.members.takeAt(0).widget().deleteLater()
        if not self.edit_paths:
            return
        for key, _, paths in self.membership_groups(self.edit_paths):
            title = self.collections.labels[key]
            b = button(
                "",
                lambda checked=False, k=key, ps=paths: self.collections.link(
                    k, ps, True
                ),
            )
            b.setObjectName("member")
            b.setText(
                b.fontMetrics()
                .elidedText(title, Qt.ElideMiddle, 175)
                .replace("&", "&&")
                + "  ×"
            )
            b.setToolTip(f"{title} · {len(paths)}개 파일 연결 해제")
            b.setIcon(icon("layers", self.collections.rows[key]["color"]))
            self.members.addWidget(b)

    def membership_groups(self, paths):
        marks = ",".join("?" for _ in paths)
        groups = {}
        for key, path in self.db.execute(
            f"SELECT collection,path FROM collection_files WHERE path IN ({marks})",
            paths,
        ):
            groups.setdefault(key, []).append(path)
        for key, items in groups.items():
            yield key, self.collections.labels[key], items

    def build_file_menu(self, rows):
        menu = W.QMenu(self)
        menu.addAction(
            icon("folder"),
            "탐색기에서 파일 위치 열기",
            lambda: self.reveal(rows[0]["path"]),
        )
        for key, title in [("path", "파일 경로 복사"), ("name", "파일명 복사")]:
            menu.addAction(
                icon("copy"),
                title,
                lambda checked=False, k=key: self.copy_files(rows, k),
            )
        paths = tuple(row["path"] for row in rows)
        menu.addSeparator()
        add = not all(row["fav"] for row in rows)
        menu.addAction(
            icon("star", "#ffce54" if add else "#9aabb5"),
            "즐겨찾기 추가" if add else "즐겨찾기 해제",
            lambda: self.set_favorites(paths, add),
        )
        menu.addSeparator()
        self.collections.add_menu(
            SideMenu(menu, icon("layers", mint), "컬렉션에 추가"), paths
        )
        groups = list(self.membership_groups(paths))
        if groups:
            remove = SideMenu(menu, icon("x"), "컬렉션에서 제거")
            for key, title, items in groups:
                remove.addAction(
                    title.replace("&", "&&"),
                    lambda checked=False, k=key, ps=items: self.collections.link(
                        k, ps, True
                    ),
                )
        menu.addSeparator()
        for kind, title in [
            ("Music", "Music으로 분류"),
            ("SFX", "SFX로 분류"),
            ("AMB", "AMB로 분류"),
            ("Voice", "Voice로 분류"),
            ("미분류", "분류 해제"),
        ]:
            color = KIND_COLORS.get(kind, "#9aabb5")
            action = menu.addAction(
                icon(
                    {
                        "Music": "music",
                        "SFX": "wave",
                        "AMB": "wave",
                        "Voice": "volume",
                        "미분류": "x",
                    }[kind],
                    color,
                ),
                title,
                lambda checked=False, k=kind: self.classify_files(paths, k),
            )
            action.setEnabled(any(lib.kind_label(row["kind"]) != kind for row in rows))
        return menu

    def copy_files(self, rows, key):
        W.QApplication.clipboard().setText("\n".join(r[key] for r in rows))
        self.notify_status(f"{len(rows)}개 복사 완료")

    def reveal(self, path):
        if not os.path.isfile(path):
            self.notify_status("파일에 접근할 수 없습니다.")
            return
        if sys.platform == "win32":
            ok = C.QProcess.startDetached(
                "explorer.exe", ["/select,", os.path.normpath(path)]
            )[0]
        else:
            ok = G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(os.path.dirname(path)))
        if not ok:
            self.notify_status("탐색기를 열 수 없습니다.")

    def folder_menu(self, pos):
        node = self.folders.itemAt(pos)
        if not node or self.scanning or not node.data(0, Qt.UserRole):
            return
        menu = W.QMenu(self)
        path = node.data(0, Qt.UserRole)
        menu.addAction(
            icon("folder"),
            "탐색기에서 열기",
            lambda: G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(path)),
        )
        if not node.parent():
            menu.addAction(
                icon("refresh"), "이 폴더 다시 스캔", lambda: self.scan([path])
            )
        menu.addSeparator()
        menu.addAction(
            icon("palette", self.colors["folder", path]),
            "폴더 색상 변경",
            lambda: self.pick_color("folder", path),
        )
        rules = SideMenu(menu, icon("categories"), "새 파일 기본 분류")
        current = dict(self.db.execute("SELECT folder,kind FROM rules")).get(path, "")
        for value in ("", *lib.KINDS):
            action = rules.addAction(
                icon("wave", KIND_COLORS.get(value, "#9aabb5")),
                value or "상위 설정 또는 파일명 사용",
            )
            action.setCheckable(True)
            action.setChecked(lib.kind_label(current) == value)
            action.triggered.connect(
                lambda checked=False, k=value: self.set_default(path, k)
            )
        batch = SideMenu(menu, icon("copy"), "기존 파일 일괄 분류")
        for kind in (*lib.KINDS, "미분류"):
            batch.addAction(
                icon("wave", KIND_COLORS.get(kind, "#9aabb5")),
                kind,
                lambda checked=False, k=kind: self.classify(node, k),
            )
        if not node.parent():
            menu.addSeparator()
            menu.addAction(
                icon("x", "#ff9185"), "폴더 등록 해제", lambda: self.remove_root(path)
            )
        menu.exec(self.folders.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def classify(self, node, kind):
        folder = node.data(0, Qt.UserRole)
        if (
            W.QMessageBox.question(
                self,
                "폴더 일괄 분류",
                f"{folder}\n하위 폴더를 포함한 {node.text(1)}개 파일의 기존 분류를 {kind}(으)로 변경할까요?",
                W.QMessageBox.Yes | W.QMessageBox.No,
                W.QMessageBox.No,
            )
            != W.QMessageBox.Yes
        ):
            return
        n = lib.classify_folder(self.db, folder, kind)
        self.notify_status(f"{n:,}개 파일 분류 변경 완료")
        self.refresh(self.page)

    def apply_font(self):
        app = W.QApplication.instance()
        family = display_family(self.settings)
        families = (
            ["Pretendard", "Malgun Gothic", "Segoe UI"]
            if sys.platform == "win32"
            else ["Pretendard", "Noto Sans CJK KR"]
        )
        font = app.font()
        font.setFamilies([family, *(f for f in families if f != family)])
        size = self.settings.value("fontSize", 15, type=int)
        font.setPixelSize(size)
        app.setFont(font)
        app.setStyleSheet(STYLE.replace("font-size:15px}", f"font-size:{size}px}}", 1))

    def update_footer_height(self):
        # Keep the preview in place when single-page results hide navigation.
        self.status.setMinimumHeight(
            max(self.prevpage.sizeHint().height(), self.nextpage.sizeHint().height())
        )

    def set_density(self, compact):
        self.table.verticalHeader().setDefaultSectionSize(
            max(
                34 if compact else self.settings.value("rowHeight", 42, type=int),
                self.table.fontMetrics().height() + 12,
            )
        )

    def backup_library(self):
        if self.scanning:
            W.QMessageBox.information(self, "백업", "스캔이 끝난 뒤 다시 시도하세요.")
            return
        dest, _ = W.QFileDialog.getSaveFileName(
            self,
            "새 백업 파일",
            f"AudioVault-{time.strftime('%Y%m%d-%H%M%S')}.sqlite3",
            "SQLite (*.sqlite3)",
        )
        if not dest:
            return
        self.save_memo()
        try:
            lib.backup(self.db, dest)
        except FileExistsError:
            W.QMessageBox.warning(
                self, "백업 실패", "기존 파일을 보호하려면 새 파일 이름을 사용하세요."
            )
            return
        except (OSError, sqlite3.Error) as exc:
            W.QMessageBox.warning(self, "백업 실패", str(exc))
            return
        W.QMessageBox.information(self, "백업 완료", dest)

    def restore_library(self):
        if self.scanning:
            W.QMessageBox.information(self, "복원", "스캔이 끝난 뒤 다시 시도하세요.")
            return False
        source, _ = W.QFileDialog.getOpenFileName(
            self, "라이브러리 복원", "", "SQLite (*.sqlite3 *.db)"
        )
        if not source or Path(source).resolve() == Path(self.path).resolve():
            return False
        if (
            W.QMessageBox.question(
                self,
                "라이브러리 복원",
                "현재 라이브러리의 폴더, 컬렉션, 분류, 태그, 메모와 재생 기록을 백업 내용으로 교체합니다. 계속할까요?",
                W.QMessageBox.Yes | W.QMessageBox.No,
                W.QMessageBox.No,
            )
            != W.QMessageBox.Yes
        ):
            return False
        self.save_memo()
        try:
            lib.restore(self.db, source)
        except (ValueError, sqlite3.Error, OSError) as exc:
            W.QMessageBox.warning(self, "복원 실패", str(exc))
            return False
        self.table.clearSelection()
        self.sidebar()
        self.reset()
        W.QMessageBox.information(self, "복원 완료", "라이브러리를 복원했습니다.")
        return True

    def preferences(self):
        self.save_memo()
        dialog = Preferences(
            self, self.keys, self.settings.value("restore", True, type=bool)
        )
        if dialog.exec():
            for key, value in {
                "family": dialog.family.currentText(),
                "scale": dialog.scale.currentText(),
                "fontSize": int(dialog.font_size.currentText().split()[0]),
                "rowHeight": int(dialog.row_height.currentText().split()[0]),
                "defaultVolume": dialog.volume.value(),
                "device": dialog.device.currentData(),
                "startAuto": dialog.auto.isChecked(),
                "startRepeat": dialog.repeat.isChecked(),
                "startScan": dialog.start_scan.isChecked(),
            }.items():
                self.settings.setValue(key, value)
            self.apply_font()
            self.update_footer_height()
            device = output_devices().get(dialog.device.currentData())
            if device != self.player.device:
                self.player.device = device
                if self.player.active:
                    self.start(self.wave.position)
            self.settings.setValue("restore", dialog.restore.isChecked())
            self.settings.setValue("compact", dialog.compact.isChecked())
            self.set_density(dialog.compact.isChecked())
            if dialog.volume.value() != dialog.initial_volume or dialog.reset_requested:
                self.volume.setValue(dialog.volume.value())
            if dialog.auto.isChecked() != dialog.initial_auto or dialog.reset_requested:
                self.auto.setChecked(dialog.auto.isChecked())
            if (
                dialog.repeat.isChecked() != dialog.initial_repeat
                or dialog.reset_requested
            ) and dialog.repeat.isChecked() != self.repeat.isChecked():
                self.repeat.click()
            if dialog.rescan.isChecked():
                self.scan(self.roots())
            for name, key in dialog.keys.items():
                self.settings.setValue("keys/" + name.replace("/", "_"), key)
            self.bind_keys()
        dialog.deleteLater()

    def bind_keys(self):
        for shortcut in getattr(self, "shortcuts", []):
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self.shortcuts = []
        self.keys = {}
        functions = [
            self.query.setFocus,
            self.details.hide,
            self.toggle,
            lambda: self.move(-1),
            lambda: self.move(1),
            self.repeat.click,
            self.toggle_selected_favorites,
            lambda: self.classify_files(self.edit_paths, "Music"),
            lambda: self.classify_files(self.edit_paths, "SFX"),
            lambda: self.classify_files(self.edit_paths, "AMB"),
            lambda: self.classify_files(self.edit_paths, "Voice"),
            lambda: self.classify_files(self.edit_paths, "미분류"),
        ]
        for i, ((name, default), fn) in enumerate(
            zip(DEFAULTS.items(), functions, strict=True)
        ):
            if name == "Music 분류":
                default = self.settings.value("keys/BGM 분류", default)
            key = self.settings.value("keys/" + name.replace("/", "_"), default)
            self.keys[name] = key
            target = self if i < 2 else self.table
            scope = Qt.WindowShortcut if i < 2 else Qt.WidgetShortcut
            self.shortcuts.append(
                G.QShortcut(G.QKeySequence(key), target, context=scope, activated=fn)
            )
        self.key.setText(self.keys["검색"])
        self.key.adjustSize()
        self.query.setTextMargins(0, 0, self.key.width() + 8, 0)
        self.key.move(
            self.query.width() - self.key.width() - 10,
            (self.query.height() - self.key.height()) // 2,
        )
        self.play.setToolTip(f"재생 및 일시 정지 ({self.keys['재생 / 일시 정지']})")

    def update_status(self):
        if self.scanning:
            return
        self.notice_timer.stop()
        total = self.nav.item(0).data(Qt.UserRole + 1)
        text = f"전체 {total}개"
        if f"{self.result_count:,}" != total:
            text += f" · 결과 {self.result_count:,}개"
        rows = self.selected()
        if rows:
            size = lib.file_size(sum(r["size"] for r in rows))
            duration = lib.clock(sum(r["duration"] for r in rows))
            text += f" · 선택 {len(rows):,}개 · {size} · 총 {duration}"
        self.status.setText(text)

    def notify_status(self, message):
        if not self.scanning:
            self.status.setText(message)
            self.notice_timer.start()

    def save_state(self):
        s = self.settings
        s.setValue("geometry", self.saveGeometry())
        s.setValue("widths", self.table.preferred)
        s.setValue("workspaceSplit", self.body.saveState())
        s.setValue("browser", self.browser_split.saveState())
        s.setValue("sidebarV2", self.side_split.saveState())
        s.setValue("preview", self.main_split.saveState())
        s.setValue("volume", self.volume.value())
        s.remove("auto")
        s.remove("session")
        if s.value("restore", True, type=bool):
            s.setValue(
                "session",
                {
                    "search": self.query.text(),
                    "collection": self.collections.active() or 0,
                    "folder": self.folders.path(),
                    "tag": self.tags.currentItem().data(Qt.UserRole) or "",
                    "mode": self.nav.currentRow(),
                    "kind": self.tabs.tabText(self.tabs.currentIndex()),
                    "limit": self.limit.currentIndex(),
                    "order": self.order,
                    "desc": self.desc,
                    "page": self.page,
                    "track": self.current["path"] if self.current else "",
                    "details": self.details.isVisible(),
                },
            )
        s.sync()

    def restore_state(self):
        s = self.settings
        if s.contains("geometry"):
            self.restoreGeometry(s.value("geometry"))
        head = self.table.horizontalHeader()
        if s.contains("columns") and not s.contains("widths"):
            head.restoreState(s.value("columns"))
        widths = s.value(
            "widths", [self.table.columnWidth(i) for i in range(len(lib.HEADERS))]
        )
        widths = [int(width) for width in widths]
        # Migrate only the original defaults, preserving user-resized columns.
        if widths[0] in (190, 195, 250, 300) and widths[1:6] == [74, 65, 107, 96, 156]:
            widths[0] = 330
            widths[6] = 130
        legacy = len(widths) == 7
        if legacy:
            widths.append(165)
            if widths[6] == 130:
                widths[6] = 170
        if widths[5] == 156:
            widths[5] = 176
        self.table.enable_fit(widths)
        for key, splitter in [
            ("workspaceSplit", self.body),
            ("browser", self.browser_split),
            ("sidebarV2", self.side_split),
            ("preview", self.main_split),
        ]:
            if s.contains(key):
                splitter.restoreState(s.value(key))
        self.volume.setValue(
            s.value("defaultVolume", s.value("volume", 80, type=int), type=int)
        )
        if name := s.value("device", ""):
            self.player.device = output_devices().get(name)
        self.auto.setChecked(s.value("startAuto", True, type=bool))
        self.repeat.setChecked(s.value("startRepeat", False, type=bool))
        self.set_loop(self.repeat.isChecked())
        self.restoring = (
            s.value("session", {}) if s.value("restore", True, type=bool) else {}
        )
        if state := self.restoring:
            blockers = [
                C.QSignalBlocker(w)
                for w in (
                    self.query,
                    self.nav,
                    self.tabs,
                    self.limit,
                    self.collections,
                    self.folders,
                    self.tags,
                )
            ]
            self.query.setText(state["search"])
            self.key.setVisible(not state["search"])
            self.nav.setCurrentRow(state["mode"])
            # Earlier versions stored the index, with 미분류 at 3.
            kind = state["kind"]
            if isinstance(kind, int):
                kind = ("전체", "Music", "SFX", "미분류")[kind]
            self.tabs.setCurrentIndex(
                next(
                    (
                        i
                        for i in range(self.tabs.count())
                        if self.tabs.tabText(i) == lib.kind_label(kind)
                    ),
                    0,
                )
            )
            self.limit.setCurrentIndex(state["limit"])
            # Older sessions and deleted collections both default to all files.
            nodes = self.collections.nodes
            self.collections.setCurrentItem(
                nodes.get(state.get("collection"), nodes[None])
            )
            if state["folder"] in self.folders.nodes:
                self.folders.setCurrentItem(self.folders.nodes[state["folder"]])
            for i in range(self.tags.count()):
                if self.tags.item(i).data(Qt.UserRole) == state["tag"]:
                    self.tags.setCurrentRow(i)
            self.order, self.desc, self.page = (
                8 if legacy and state["order"] == 7 else state["order"],
                state["desc"],
                state["page"],
            )
            del blockers
            self.update_remove()
        self.refresh(self.page)

    def finish(self, done, value, error):
        if not self.closed:
            done(value, error)

    def submit(self, fn, done):
        self.pool.start(Task(self.signals, fn, done))

    def roots(self):
        return [r[0] for r in self.db.execute("SELECT path FROM roots ORDER BY path")]

    def eventFilter(self, obj, event):
        if obj is self.query and event.type() == C.QEvent.Resize:
            self.key.move(
                obj.width() - self.key.width() - 10,
                (obj.height() - self.key.height()) // 2,
            )
        return super().eventFilter(obj, event)

    def counts(self):
        for i, sql in enumerate(["", " WHERE fav=1", " WHERE played>0"]):
            n = self.db.execute("SELECT count(*) FROM files" + sql).fetchone()[0]
            self.nav.item(i).setData(Qt.UserRole + 1, f"{n:,}")

    def sidebar(self):
        self.counts()
        self.collections.reload()
        self.folders.rebuild(
            self.roots(),
            self.db.execute(
                "SELECT root,folder,count(*) FROM files GROUP BY root,folder "
                "UNION ALL SELECT root,folder,0 FROM subfolders "
                "WHERE root IN (SELECT path FROM roots) ORDER BY 1,2"
            ),
        )
        self.colors = {
            (scope, name): color
            for scope, name, color in self.db.execute(
                "SELECT scope,name,color FROM colors"
            )
            if G.QColor.isValidColorName(color)
        }
        self.table.colors = self.colors
        self.table.viewport().update()
        self.used_colors = set(self.colors.values())
        self.color_index = 0
        self.ensure_colors("folder", self.folders.nodes)
        rules = {p: lib.kind_label(k) for p, k in self.db.execute("SELECT folder,kind FROM rules")}
        for path, node in self.folders.nodes.items():
            if path:
                if path in rules:
                    node.setText(0, f"{node.text(0)}  ·  {rules[path]}")
                    node.setToolTip(0, path + "\n새 파일 기본 분류 · " + rules[path])
        self.update_remove()
        self.tag_list()

    def set_default(self, path, kind):
        lib.set_rule(self.db, path, kind)
        self.sidebar()
        self.notify_status("새 파일 기본 분류 · " + (kind or "자동 감지"))

    def ensure_colors(self, scope, names):
        with self.db:
            for name in names:
                if not name or (scope, name) in self.colors:
                    continue
                while True:
                    i = self.color_index
                    self.color_index += 1
                    color = G.QColor.fromHsv(
                        (i * 137 + 168) % 360,
                        130 + (i // 360) % 90,
                        248 - (i // 32400) % 40,
                    ).name()
                    if color not in self.used_colors:
                        break
                self.colors[scope, name] = color
                self.used_colors.add(color)
                self.db.execute(
                    "INSERT OR REPLACE INTO colors VALUES(?,?,?)", (scope, name, color)
                )

    def pick_color(self, scope, name):
        color = palette_color(self, self.colors[scope, name])
        if color:
            with self.db:
                self.db.execute(
                    "INSERT OR REPLACE INTO colors VALUES(?,?,?)",
                    (scope, name, color),
                )
            self.sidebar()
            self.show_chips()

    def tag_menu(self, pos):
        item = self.tags.itemAt(pos)
        if not item or not (tag := item.data(Qt.UserRole)):
            return
        menu = W.QMenu(self)
        menu.addAction(icon("edit"), "태그 이름 변경", lambda: self.rename_tag(tag))
        menu.addAction(
            icon("palette", self.colors["tag", tag]),
            "태그 색상 변경",
            lambda: self.pick_color("tag", tag),
        )
        menu.exec(self.tags.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def rename_tag(self, tag):
        name, ok = W.QInputDialog.getText(
            self, "태그 이름 변경", "전체 라이브러리에 적용할 이름", text=tag
        )
        if not ok:
            return
        try:
            lib.rename_tag(self.db, tag, name)
        except ValueError as error:
            W.QMessageBox.warning(self, "태그 이름 변경", str(error))
            return
        if self.tags.currentItem().data(Qt.UserRole) == tag:
            self.tags.currentItem().setData(Qt.UserRole, name.strip())
        self.settings.setValue(
            "tagOrder",
            [
                name.strip() if t == tag else t
                for t in self.settings.value("tagOrder", [], type=list)
            ],
        )
        self.save_memo()
        self.edit_paths = ()
        self.sidebar()
        self.refresh(self.page)

    def update_remove(self):
        node = self.folders.currentItem()
        self.unregister.setEnabled(
            bool(self.folders.path() and not node.parent() and not self.scanning)
        )

    def tag_list(self):
        counts = Counter()
        for text, n in self.db.execute(
            "SELECT tags,count(*) FROM files WHERE tags<>'' GROUP BY tags"
        ):
            for tag in text.split(","):
                counts[tag] += n
        old = (
            self.tags.currentItem().data(Qt.UserRole) if self.tags.currentItem() else ""
        )
        self.tags.blockSignals(True)
        self.tags.clear()
        self.tags.addItem(W.QListWidgetItem(icon("tag"), "모든 태그"))
        self.tags.setCurrentRow(0)
        self.suggestions.setStringList(sorted(counts))
        self.ensure_colors("tag", counts)
        self.tags.item(0).setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        rank = {
            tag: i
            for i, tag in enumerate(self.settings.value("tagOrder", [], type=list))
        }
        for val in sorted(counts, key=lambda t: (rank.get(t, len(rank)), t)):
            item = W.QListWidgetItem(icon("tag", self.colors["tag", val]), val)
            item.setData(Qt.UserRole, val)
            item.setData(Qt.UserRole + 1, f"{counts[val]:,}")
            item.setToolTip(val)
            self.tags.addItem(item)
            if val == old:
                self.tags.setCurrentItem(item)
        self.tags.blockSignals(False)
        self.show_tags()

    def show_tags(self):
        empty = self.tags.count() <= 1
        opened = self.tag_toggle.isChecked()
        self.tags.setVisible(opened and not empty)
        self.no_tags.setVisible(opened and empty)
        box = self.tags.parentWidget()
        box.setMaximumHeight(
            box.sizeHint().height() if empty or not opened else 16777215
        )

    def empty_root(self):
        node = self.folders.currentItem()
        return bool(
            node and not node.parent() and self.folders.path() and node.text(1) == "0"
        )

    def empty_action(self):
        if self.empty_root():
            self.scan([self.folders.path()])
            return
        if self.collections.active():
            self.collections.setCurrentItem(self.collections.nodes[None])
        if not self.has_files:
            self.add_folder()
            return
        self.home()

    def home(self):
        self.debounce.stop()
        self.restoring = {}
        self.table.selectionModel().clear()
        blockers = [
            C.QSignalBlocker(widget)
            for widget in (
                self.query,
                self.collections,
                self.nav,
                self.tags,
                self.folders,
                self.tabs,
                self.limit,
            )
        ]
        self.query.clear()
        self.key.show()
        self.collections.setCurrentItem(self.collections.nodes[None])
        self.nav.setCurrentRow(0)
        self.tags.setCurrentRow(0)
        self.folders.setCurrentItem(self.folders.nodes[""])
        self.tabs.setCurrentIndex(0)
        self.limit.setCurrentIndex(0)
        del blockers
        self.update_remove()
        self.nav_changed(0)

    def dragEnterEvent(self, event):
        if (
            not self.scanning
            and event.mimeData().hasUrls()
            and all(
                u.isLocalFile() and os.path.isdir(u.toLocalFile())
                for u in event.mimeData().urls()
            )
        ):
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dropEvent(self, event):
        if self.scanning:
            return
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths and all(os.path.isdir(p) for p in paths):
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.register_folders(paths)

    def add_folder(self):
        folder = W.QFileDialog.getExistingDirectory(self, "오디오 폴더 추가")
        if folder:
            self.register_folders([folder])

    def register_folders(self, paths):
        roots = []
        for folder in paths:
            try:
                roots.append(lib.register(self.db, folder))
            except ValueError as exc:
                W.QMessageBox.warning(self, "폴더 추가", str(exc))
        self.sidebar()
        self.scan(list(dict.fromkeys(roots)))

    def remove(self):
        self.remove_root(self.folders.path())

    def remove_root(self, root):
        if self.scanning or root not in self.roots():
            self.notify_status("스캔 완료 후 해제할 폴더를 선택하세요")
            return
        if (
            W.QMessageBox.question(
                self,
                "등록 해제",
                f"{root}\n목록과 저장한 태그, 메모 및 즐겨찾기를 삭제할까요? 원본 파일은 유지됩니다.",
            )
            != W.QMessageBox.Yes
        ):
            return
        self.clear_track()
        lib.unregister(self.db, root)
        self.sidebar()
        self.reset()

    def stop_scan(self):
        self.scan_cancelled = True
        self.cancel_scan.setEnabled(False)
        self.status.setText("스캔 취소 중…")

    def scan(self, roots):
        if not roots or self.scanning:
            return
        self.scanning = True
        self.scan_cancelled = False
        self.notice_timer.stop()
        self.cancel_scan.setEnabled(True)
        self.cancel_scan.show()
        self.last_scan.hide()
        self.update_remove()
        self.action.setEnabled(False)
        self.prompt.setText("오디오 파일 검색 중…")
        self.hint.setText("하위 폴더의 파일 정보를 확인하고 있습니다.")
        self.add.setEnabled(False)
        self.rescan.setEnabled(False)
        self.status.setText("오디오 파일 검색 중…")

        def stopped():
            return self.closed or self.scan_cancelled

        def work():
            inventories = []
            total = 0
            for root in roots:
                inventory = lib.discover(root, stopped)
                if stopped():
                    return
                total += sum(len(names) for _, names in inventory[0])
                inventories.append((root, inventory))
            db = lib.connect(self.path)
            processed = errors = 0
            try:

                def progress(n):
                    done = processed + n
                    percent = done * 100 // total if total else 100
                    self.signals.progress.emit(
                        f"파일 스캔 중 · {done:,} / {total:,}개 · {percent}%"
                    )

                progress(0)
                for root, inventory in inventories:
                    if stopped():
                        return
                    result = lib.scan(db, root, progress, stopped, inventory=inventory)
                    if result is None:
                        return
                    processed += result[0]
                    errors += result[1]
                    progress(0)
                bad = db.execute(
                    "SELECT count(*) FROM files WHERE problem<>''"
                ).fetchone()[0]
                return processed, errors, bad
            finally:
                db.close()

        def done(result, error):
            self.scanning = False
            self.cancel_scan.hide()
            self.last_scan.show()
            self.action.setEnabled(True)
            self.add.setEnabled(True)
            self.rescan.setEnabled(True)
            self.sidebar()
            self.library_changed.emit()
            self.refresh(self.page)
            if error or result is None:
                self.notify_status(error or "스캔 취소됨")
                return
            total, errors, bad = result
            if not errors:
                stamp = time.strftime("마지막 스캔 %Y-%m-%d %H:%M")
                self.last_scan.setText(stamp)
                self.settings.setValue("lastScan", stamp)
            if errors or bad:
                self.notify_status(
                    f"스캔 완료 · {total:,}개 확인 · 사용 불가 {bad}개 · 경로 오류 {errors}건"
                )
            else:
                self.update_status()

        self.submit(work, done)

    def nav_changed(self, mode):
        self.order = len(lib.HEADERS) if mode == 2 else 0
        self.desc = mode == 2
        self.reset()

    def sort(self, i):
        self.desc = not self.desc if self.order == i else False
        self.order = i
        self.reset()

    def reset(self):
        self.refresh(0)

    def refresh(self, page):
        mode = self.nav.currentRow()
        title = self.navNames[mode]
        folder = self.folders.path()
        if folder:
            name = self.folders.currentItem().text(0)
            title = f"{title} · {name}" if mode else name
        project = self.collections.active()
        self.sort_reset.setEnabled(
            (self.order, self.desc)
            != ((len(lib.HEADERS), True) if mode == 2 else (0, False))
        )
        if project:
            title = self.collections.labels[project] + (
                " · " + title if folder or mode else ""
            )
        self.heading.setToolTip(title if project else folder or title)
        self.heading.setText(
            self.heading.fontMetrics().elidedText(title, Qt.ElideMiddle, 360)
        )
        self.version += 1
        version = self.version
        args = (
            self.query.text(),
            self.tabs.tabText(self.tabs.currentIndex())
            if self.tabs.currentIndex() > 0
            else "",
            self.folders.path() if not self.folders.currentItem().parent() else "",
            self.tags.currentItem().data(Qt.UserRole),
            self.nav.currentRow(),
            self.order,
            self.desc,
            max(0, page),
            [0, 1000, 5000, 30000, 60000][self.limit.currentIndex()],
            self.folders.path() if self.folders.currentItem().parent() else "",
            project,
        )

        def work():
            db = lib.connect(self.path)
            try:
                db.set_progress_handler(
                    lambda: int(self.closed or version != self.version), 5000
                )
                return lib.search(db, *args)
            finally:
                db.close()

        def done(result, error):
            if version != self.version:
                return
            if error:
                self.notify_status(error)
                return
            self.render(*result)

        self.submit(work, done)

    def render(self, rows, count, page):
        t = self.table
        horizontal = t.horizontalScrollBar().value()
        scroll = t.verticalScrollBar().value()
        keep = {row["path"] for row in self.selected()}
        if self.restoring:
            keep = {self.restoring["track"]}
        t.blockSignals(True)
        t.setUpdatesEnabled(False)
        t.setRowCount(0)
        self.rows = rows
        self.page = page
        self.result_count = count
        t.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, text in enumerate(lib.display(row)):
                cell = W.QTableWidgetItem(text)
                if j in (3, 5):
                    cell.setFont(self.time_font)
                if j == 0:
                    cell.setData(Qt.UserRole, row["path"])
                cell.setToolTip(text if j in (6, 7) else row["problem"] or "")
                if row["problem"]:
                    cell.setForeground(G.QColor("#fe9885"))
                if j == 0 and row["fav"]:
                    cell.setIcon(icon("star", "#ffce54"))
                t.setItem(i, j, cell)
            if row["path"] in keep:
                if len(keep) == 1:
                    t.setCurrentCell(i, 0)
                t.setRangeSelected(
                    W.QTableWidgetSelectionRange(i, 0, i, t.columnCount() - 1), True
                )
        head = t.horizontalHeader()
        head.setSortIndicatorShown(self.order < len(lib.HEADERS))
        if self.order < len(lib.HEADERS):
            head.setSortIndicator(
                self.order, Qt.DescendingOrder if self.desc else Qt.AscendingOrder
            )
        t.verticalScrollBar().setValue(scroll if self.selected() else 0)
        t.horizontalScrollBar().setValue(horizontal)
        t.setUpdatesEnabled(True)
        t.blockSignals(False)
        self.has_files = bool(
            count or self.db.execute("SELECT 1 FROM files LIMIT 1").fetchone()
        )
        self.stack.setCurrentWidget(t if count else self.empty)
        if not count and not self.scanning:
            self.prompt.setText(
                "검색 결과가 없습니다"
                if self.has_files
                else "오디오 폴더를 여기에 놓으세요"
            )
            self.hint.setText(
                "검색어나 필터를 변경해 보세요."
                if self.has_files
                else "WAV · MP3 · MP4 · FLAC · OGG · AIFF    원본 파일은 그대로 유지됩니다."
            )
            self.action.setText("필터 초기화" if self.has_files else "폴더 추가")
            self.action.setIcon(
                G.QIcon() if self.has_files else icon("plus", "#0b191c")
            )
            if (
                self.collections.active()
                and self.collections.rows[self.collections.active()]["total"] == 0
            ):
                self.prompt.setText("아직 비어 있는 컬렉션입니다")
                self.hint.setText(
                    "목록에서 파일을 이 컬렉션으로 드래그하거나 우클릭으로 추가하세요."
                )
                self.action.setText(
                    "전체 사운드 보기" if self.has_files else "폴더 추가"
                )
            elif self.empty_root():
                self.prompt.setText("폴더에 오디오 파일이 없습니다")
                self.hint.setText("지원하는 파일을 추가한 뒤 다시 스캔하세요.")
                self.action.setText("이 폴더 다시 스캔")
                self.action.setIcon(icon("refresh", "#0b191c"))
        for widget in (self.prevpage, self.nextpage, self.paging):
            widget.setVisible(count > lib.PAGE)
        self.total.setText(f"{count:,}개")
        self.prevpage.setEnabled(page > 0)
        self.nextpage.setEnabled((page + 1) * lib.PAGE < count)
        self.paging.setText(
            f"{page + 1} / {max(1, (count + lib.PAGE - 1) // lib.PAGE)}"
        )
        if self.selected():
            self.select(refresh=True)
        else:
            self.clear_track()
        if self.restoring:
            if self.selected():
                t.scrollToItem(t.currentItem())
            if not self.restoring["details"]:
                self.details.hide()
            self.restoring = {}
        if not self.notice_timer.isActive():
            self.update_status()

    def selected(self):
        return [
            self.rows[ix.row()] for ix in self.table.selectionModel().selectedRows()
        ]

    def enable_track(self, enabled):
        for control in self.track_controls:
            control.setEnabled(enabled)
            if control.objectName() == "transport":
                control.setIcon(control.bright if enabled else control.dim)

    def clear_track(self):
        self.enable_track(False)
        self.save_memo()
        self.edit_paths = ()
        self.details.hide()
        self.current = None
        self.track += 1
        self.player.close()
        self.wave.duration = self.wave.position = 0
        self.wave.press = self.wave.hover = None
        self.wave.peaks = []
        self.wave.update()
        self.wave.set_zoom(1)
        self.title.set_value("미리듣기")
        self.audio_info.clear()

    def select(self, refresh=False):
        if not refresh:
            self.update_status()
        rows = self.selected()
        if not rows:
            self.clear_track()
            return
        row = rows[0]
        multi = len(rows) > 1
        if not self.current or (
            self.current["path"],
            self.current["modified"],
            self.current["problem"],
        ) != (row["path"], row["modified"], row["problem"]):
            self.clear_track()
            self.current = row
            self.title.set_value(row["name"])
            channels = {1: "모노", 2: "스테레오"}.get(
                row["channels"], f"{row['channels']}채널"
            )
            self.audio_info.setText(
                row["problem"]
                or f"{row['rate']:,} Hz   ·   {row['subtype'].replace('MPEG_LAYER_', 'MPEG Layer ')}   ·   {channels}"
            )
            self.enable_track(not row["problem"])
            self.wave.duration = row["duration"]
            token = self.track

            def done(data, error):
                if token != self.track:
                    return
                if error:
                    self.notify_status("파형 오류 · " + error)
                    return
                self.wave.peaks = data
                self.wave.update()

            if not row["problem"]:
                self.submit(
                    lambda: waveform(
                        row["path"], lambda: self.closed or token != self.track
                    ),
                    done,
                )
                if (
                    self.auto.isChecked()
                    and not multi
                    and not self.restoring
                    and not self.table.ctrl_selection
                    and not W.QApplication.keyboardModifiers() & Qt.ControlModifier
                ):
                    self.start(0)
        self.current = row
        self.details.show()
        self.favorite.setVisible(not multi)
        self.favorite.setIcon(icon("star", "#ffce54" if row["fav"] else "#8596a1"))
        self.favorite.setChecked(bool(row["fav"]))
        action = "즐겨찾기 해제" if row["fav"] else "즐겨찾기 추가"
        self.favorite.setToolTip(action)
        self.favorite.setAccessibleName(action)
        self.kind.clear()
        if multi:
            self.kind.addItem("기존 분류 유지")
        self.kind.addItems(["미분류", *lib.KINDS])
        if not multi:
            self.kind.setCurrentText(lib.kind_label(row["kind"]))
        paths = tuple(sorted(r["path"] for r in rows))
        if paths != self.edit_paths:
            self.save_memo()
            self.memo.setVisible(not multi)
            self.memo_title.setVisible(not multi)
            with C.QSignalBlocker(self.memo):
                stored = (
                    self.db.execute(
                        "SELECT memo FROM files WHERE path=?", (paths[0],)
                    ).fetchone()
                    if not multi
                    else None
                )
                self.memo.setPlainText(stored[0] if stored else "")
            self.detail_scroll.verticalScrollBar().setValue(0)
            self.edit_paths = ()
            placeholders = ",".join("?" for _ in paths)
            self.base_tags = dict(
                self.db.execute(
                    f"SELECT path,tags FROM files WHERE path IN ({placeholders})", paths
                )
            )
            self.edit.clear()
            self.hint_timer.stop()
            self.show_chips()
            self.edit_paths = paths
            self.save_hint.setText(
                "Enter로 선택한 파일에 태그 추가"
                if multi
                else "태그는 Enter로 추가 · 분류와 메모는 자동 저장"
            )
            self.edit.setPlaceholderText("태그 입력 후 Enter")
        values = lib.display(row)
        self.info.set_value(
            f"{len(rows)}개 파일 선택"
            if multi
            else f"{values[0]}  {row['problem']}".rstrip()
        )
        self.show_memberships()
        self.reveal_button.setVisible(not multi)
        self.meta.setVisible(not multi)
        if not multi:
            data = [
                *values[2:6],
                f"{row['rate']:,} Hz",
                row["subtype"].replace("MPEG_LAYER_", "MPEG Layer "),
                {1: "모노", 2: "스테레오"}.get(row["channels"], str(row["channels"])),
                values[6],
            ]
            for widget, value in zip(self.fields, data, strict=True):
                if widget is self.fields[-1]:
                    widget.set_value(value)
                else:
                    widget.setText(value)
                if widget is self.fields[-1]:
                    widget.setToolTip(value)

    def queue_memo(self):
        if len(self.edit_paths) == 1:
            self.memo_dirty = True
            self.memo_timer.start()
            self.save_hint.setText("메모 저장 대기 중…")

    def save_memo(self):
        if not self.memo_dirty:
            return
        self.memo_timer.stop()
        with self.db:
            self.db.execute(
                "UPDATE files SET memo=? WHERE path=?",
                (self.memo.toPlainText(), self.edit_paths[0]),
            )
        self.memo_dirty = False
        self.saved("메모 저장 완료")
        if self.query.text():
            self.refresh(self.page)

    def toggle_selected_favorites(self):
        rows = self.selected()
        if rows:
            self.set_favorites(
                [r["path"] for r in rows], not all(r["fav"] for r in rows)
            )

    def star(self, checked):
        if self.current:
            self.set_favorites([self.current["path"]], checked)

    def set_favorites(self, paths, enabled):
        with self.db:
            self.db.executemany(
                "UPDATE files SET fav=? WHERE path=?",
                [(int(enabled), path) for path in paths],
            )
        self.counts()
        self.refresh(self.page)

    def save_kind(self):
        kind = self.kind.currentText()
        self.classify_files(self.edit_paths, kind)

    def classify_files(self, paths, kind):
        if not paths or kind == "기존 분류 유지":
            return
        with self.db:
            self.db.executemany(
                "UPDATE files SET kind=? WHERE path=?",
                [(lib.kind_code(kind), path) for path in paths],
            )
        if set(paths) == set(self.edit_paths):
            self.saved("분류 저장 완료")
        else:
            self.notify_status(f"{len(paths)}개 파일 · {kind} 분류 저장 완료")
        self.refresh(self.page)

    def saved(self, text):
        self.save_hint.setText(text)
        self.hint_timer.start()

    def show_chips(self):
        tags = list(getattr(self, "base_tags", {}).values())
        common = (
            [
                t
                for t in tags[0].split(",")
                if t and all(t in row.split(",") for row in tags[1:])
            ]
            if tags
            else []
        )
        self.chips.rebuild(common, self.colors)

    def remove_tag(self, tag):
        self.update_tags(remove=tag)

    def commit_tags(self):
        additions = [t.strip() for t in self.edit.text().split(",") if t.strip()]
        if self.edit_paths and additions:
            self.update_tags(additions)
            self.edit.clear()

    def update_tags(self, additions=(), remove=None):
        if not self.edit_paths:
            return
        updated = {}
        for path, existing in self.base_tags.items():
            tags = [t for t in existing.split(",") if t and t != remove]
            updated[path] = ",".join(dict.fromkeys([*tags, *additions]))
        with self.db:
            self.db.executemany(
                "UPDATE files SET tags=? WHERE path=?",
                ((text, path) for path, text in updated.items()),
            )
        self.base_tags = updated
        self.saved("태그 저장 완료")
        self.tag_list()
        self.show_chips()
        self.refresh(self.page)

    def start(self, ms):
        if not self.current:
            return
        path = self.current["path"]
        try:
            self.player.play(path, ms)
            first = not self.db.execute(
                "SELECT played FROM files WHERE path=?", (path,)
            ).fetchone()[0]
            with self.db:
                self.db.execute(
                    "UPDATE files SET played=? WHERE path=?", (time.time_ns(), path)
                )
            if first:
                self.counts()
        except Exception as exc:  # noqa: BLE001 - audio backend errors
            self.notify_status("재생 오류 · " + str(exc))

    def toggle(self):
        if self.player.active:
            self.wave.position = self.player.position
            self.player.close()
        else:
            self.start(
                0 if self.wave.position >= self.wave.duration else self.wave.position
            )

    def set_loop(self, enabled):
        self.player.loop = enabled

    def seek(self, ms):
        self.wave.position = ms
        self.wave.update()
        if self.player.active:
            self.start(ms)
        else:
            self.player.close()

    def move(self, delta):
        i = self.table.currentRow() + delta
        if 0 <= i < len(self.rows):
            self.table.setCurrentCell(i, 0)
            self.table.selectRow(i)
            if not self.auto.isChecked():
                self.start(0)

    def tick(self):
        if self.player.path:
            if self.player.error:
                self.notify_status("재생 오류 · " + self.player.error)
                self.player.close()
            elif self.wave.position != self.player.position:
                self.wave.position = self.player.position
                self.wave.update()
        active = self.player.active
        self.table.mark_playing(self.player.path if active else None)
        current_icon = self.playIcons[int(active)]
        if self.play.icon().cacheKey() != current_icon.cacheKey():
            self.play.setIcon(current_icon)
        self.timerLabel.setText(
            lib.clock(self.wave.position) + "  /  " + lib.clock(self.wave.duration)
        )

    def closeEvent(self, event):
        if self.updates.dialog is not None:
            event.ignore()
            return
        self.save_memo()
        self.save_state()
        self.closed = True
        self.updates.cancelled.set()
        self.player.close()
        self.pool.clear()
        self.pool.waitForDone()
        self.db.close()
        event.accept()


STYLE = """
QWidget {background:#0e151a;color:#e7eff4;font-size:15px}
QFrame {border:none}
QToolButton {color:#b7c9d3;border:none;font-family:"Pretendard";font-weight:600;padding:5px 0}
QToolButton:hover {color:#40f2cb}
#chip {background:#203841;color:#97f9e3;padding:3px 5px;border-radius:10px}
#chip:hover {background:#36575e}
QTabWidget::pane {border:none}
#keyCard {background:#141f26;border:1px solid #2c414c;border-radius:8px}
#keyCard QWidget {background:transparent}
#keyCard #keyHeading {color:#40f2cb;font-family:"Pretendard";font-weight:600}
#keyCard #divider {background:#2b404b}
#keyCard QLineEdit {background:#0d161c;padding:5px 10px;border-color:#425964}
#keyCard QLineEdit:focus {border-color:#40f2cb;background:#102e30}
#keyCard QPushButton {padding:5px 12px;color:#96f3df;border-color:#376860}
#keyCard QPushButton:hover {background:#17433f}
#keyCard QPushButton:disabled {color:#8297a3;border-color:#2b3b45}
QSpinBox {padding:6px;border:1px solid #33414b}

#divider {background:#33414b}
QSplitter::handle:horizontal {width:5px;background:#1e3039}
QSplitter::handle:vertical {height:2px;background:#283a42}
QSplitter::handle:hover {background:#40f2cb}
QSplitter#workspace::handle:horizontal:hover {background:#1e3039}
QSplitter#sidebarSections::handle:vertical:hover {background:#283a42}
QToolTip {background-color:#1b2c34;color:#eefaff;border:1px solid #506871;padding:6px}
QLabel {padding-top:2px;padding-bottom:2px}
QPushButton,QLineEdit,QComboBox {min-height:21px}
#zoom {padding:3px 6px;min-width:34px}

#logo {font:bold 25px 'Segoe UI';padding:4px 0;text-align:left;border:none;background:transparent}
QLineEdit,QComboBox,QPushButton,QTabBar::tab {padding:8px 12px;border:1px solid #33414b;border-radius:5px;background:#151f26}
QComboBox {padding-right:32px;combobox-popup:0}
QComboBox::drop-down {border:none;background:transparent;width:26px}
QComboBox::down-arrow {image:none;width:0;height:0;border:none;background:transparent}
QComboBox:hover {border-color:#627e89}
QComboBox:focus {border-color:#40f2cb}
QComboBox QAbstractItemView {padding:0;margin:0;background:#151f26;border:1px solid #33414b;selection-background-color:#0a5149;outline:none}
QPushButton:hover,QTabBar::tab:hover {background:#24414a}
QLineEdit:focus {border-color:#40f2cb}
#primary {background:#40f2cb;color:#08191b;font-family:"Pretendard";font-weight:400}
#primary:hover {background:#84ffe4}
QPushButton:disabled {color:#63737c}
QListWidget,QTableWidget {outline:0;selection-background-color:#094e46;selection-color:white}
QTableWidget::item,QListWidget::item,QHeaderView::section {padding:6px;border:none;border-bottom:1px solid #25333c}
QListWidget::item {padding:9px}
QHeaderView::section {font-family:"Pretendard";font-weight:500;background:#162128;color:#bdd1db}
QPushButton:checked {background:#094e46;border-bottom:2px solid #40f2cb}
#sidebar {border-right:1px solid #2c3b44}
#details {border-left:1px solid #2c3b44}
#key {color:#ccd9e1;background:#2a3741;padding:2px 7px;border-radius:4px;font-size:12px}
#fileName {font-family:"Pretendard";font-weight:600;color:#67f0d2;font-size:16px;padding:6px 0}
#fieldName,#field {border-bottom:1px solid #28373d;padding:3px 0}
#fieldName {color:#a2b6be}
#section {font-family:"Pretendard";font-weight:600;color:#b7c9d3;padding:5px 0}
#heading {font-family:"Pretendard";font-weight:600;font-size:20px;padding:4px 2px}
#count {color:#a3b8c4}
#track {padding:6px;color:#65f7d8;font-family:"Pretendard";font-weight:600;font-size:17px}
#small {font-family:"Pretendard";font-weight:400;font-size:15px;min-height:26px;padding:5px 11px}
#small:disabled {color:#899ba6}
#favorite:checked {border:1px solid #9c7d38;background:#382f1c;color:#ffdc80}
#favorite:checked:hover {background:#4c3d1f}
#play {min-height:50px;max-height:50px;background:#40f2cb;border:none;border-radius:25px;padding:0}
#play:hover {background:#8effeb}
#play:disabled {background:#405460}
#transport {border:none;padding:9px}
QTreeWidget {outline:0}
QTreeWidget::item,QListWidget::item {height:36px;padding:1px 4px;border:none;border-radius:5px}
#member {text-align:left;padding:4px 8px}
#mini {padding:3px 7px}
QPushButton,QMenu {font-weight:400}
#sidebar QTreeWidget, #tagList {font-weight:400}
QTreeWidget::item,QListWidget#tagList::item {height:32px;border-radius:0}
/* Match the trees' 13px branch indentation plus 4px item padding. */
QListWidget#tagList::item {padding-left:17px}
QTreeWidget::branch:selected {background:#0a5149}
#speaker {padding:0;border:none;background:transparent}
#speaker:hover {background:#24414a}
#speaker:checked {background:transparent;border:none}
QMenu {padding:5px 6px;border:1px solid #33414b;background:#151f26}
QMenu::icon {padding-left:8px;padding-right:4px}
QMenu::item {padding:7px 14px;border-radius:4px}
QMenu::separator {height:1px;background:#33414b;margin:4px 8px}
QMenu::item:disabled {color:#738996}
QMenu::item:selected {background:#0a5149}
QTreeWidget::item:hover,QListWidget::item:hover,QTableWidget::item:hover {background:#182d36}
QTreeWidget::item:selected,QListWidget::item:selected,QTableWidget::item:selected {background:#0a5149;color:white}
QHeaderView::section {padding:10px 6px;min-height:22px}
QTabBar::tab {border:none;border-radius:0;border-bottom:2px solid transparent;background:transparent;padding:9px 17px}
QTabBar::tab:selected {border-bottom:2px solid #40f2cb;color:#40f2cb;background:transparent}
QPlainTextEdit {background:#151f26;border:1px solid #33414b;border-radius:5px;padding:5px}
QPlainTextEdit:focus {border-color:#40f2cb}
#warning {color:#ffad83}
#primary:disabled {background:#30424b;color:#92a5ad}
QScrollBar:vertical {background:#0e151a;width:10px}
QScrollBar:horizontal {background:#0e151a;height:10px}
QScrollBar::handle {background:#405460;border-radius:4px;min-height:24px;min-width:24px}
QScrollBar::handle:hover {background:#67818c}
QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent}
QSlider::groove:horizontal {height:5px;background:#31434c}
QSlider::sub-page:horizontal {background:#40f2cb}
QSlider::handle:horizontal {width:14px;background:#40f2cb;border-radius:7px;margin:-5px 0}
"""


def configure_fonts(app):
    for weight in ("Regular", "Medium", "SemiBold", "Bold"):
        G.QFontDatabase.addApplicationFont(str(ASSETS / f"Pretendard-{weight}.otf"))
    font = G.QFont()
    font.setFamilies(
        ["Pretendard", "Malgun Gothic", "Segoe UI"]
        if sys.platform == "win32"
        else ["Pretendard", "Noto Sans CJK KR"]
    )
    font.setPixelSize(15)
    font.setHintingPreference(G.QFont.PreferNoHinting)
    font.setStyleStrategy(G.QFont.PreferAntialias | G.QFont.NoSubpixelAntialias)
    app.setFont(font)


if __name__ == "__main__":
    if sys.platform == "win32":
        os.environ.setdefault("QT_QPA_PLATFORM", "windows:fontengine=directwrite")
    try:
        data = lib.data_directory(Path(os.environ.get("LOCALAPPDATA", Path.home())))
    except (OSError, sqlite3.Error) as exc:
        app = W.QApplication(sys.argv)
        W.QMessageBox.critical(None, "AudioVault", f"라이브러리 준비 실패. 기존 데이터를 확인하세요.\n{exc}")
        sys.exit(1)
    settings = C.QSettings(str(data / "library.ini"), C.QSettings.IniFormat)
    scale = settings.value("scale", "100%")
    if scale in ("90%", "110%", "125%", "150%"):
        os.environ["QT_SCALE_FACTOR"] = str(int(scale[:-1]) / 100)
    app = W.QApplication(sys.argv)
    app.setWindowIcon(G.QIcon(str(ASSETS / "AudioVault.ico")))
    configure_fonts(app)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = Window(data / "library.sqlite3")
    window.show()
    C.QTimer.singleShot(1500, window.updates.startup)
    sys.exit(app.exec())
