"""Playlist UI — a dockable panel with the queue list and its controls.

Owns no state beyond what the widgets show; all decisions live in
``PlaylistController``. Inherits the application palette automatically (theme is
applied at the ``QApplication`` level).
"""

import os

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidget, QListWidgetItem, QAbstractItemView, QPushButton,
    QApplication, QStyle, QProgressBar, QMenu,
)

from player.control_bar import _fmt_ms
from player.flow_layout import FlowLayout
from player.i18n import tr
from player.playlist_model import RepeatMode

# (glyph, checked, tooltip-key) per repeat mode
_REPEAT_STATES = {
    RepeatMode.OFF: ('🔁', False, 'Repeat: off'),
    RepeatMode.ALL: ('🔁', True, 'Repeat: all'),
    RepeatMode.ONE: ('🔂', True, 'Repeat: one'),
}


_BTN_W = 32


def _icon_button(standard_pixmap, tooltip: str) -> QPushButton:
    b = QPushButton()
    b.setIcon(QApplication.style().standardIcon(standard_pixmap))
    b.setToolTip(tooltip)
    return b


def _glyph_button(glyph: str, tooltip: str, checkable: bool = False) -> QPushButton:
    b = QPushButton(glyph)
    b.setToolTip(tooltip)
    b.setCheckable(checkable)
    return b


def _group(*buttons) -> QWidget:
    """Pack buttons into one widget so a FlowLayout wraps them as a unit."""
    g = QWidget()
    lay = QHBoxLayout(g)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(2)
    for b in buttons:
        lay.addWidget(b)
    return g


class _DropList(QListWidget):
    """List with internal drag-reorder plus acceptance of external file drops."""

    reordered = pyqtSignal(list)             # new path order
    external_paths_dropped = pyqtSignal(list)
    play_requested = pyqtSignal(int)
    delete_pressed = pyqtSignal(bool)       # True -> Shift held: also erase files

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setAcceptDrops(True)
        self.setUniformItemSizes(True)
        self.itemDoubleClicked.connect(
            lambda it: self.play_requested.emit(self.row(it)))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Delete and self.selectedItems():
            self.delete_pressed.emit(bool(event.modifiers() & Qt.ShiftModifier))
            return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()]
            event.acceptProposedAction()
            if paths:
                # Deferred until the drag & drop has finished — see
                # MainWindow.dropEvent (dialogs opened mid-drop get no focus).
                QTimer.singleShot(0, lambda: self.external_paths_dropped.emit(paths))
            return
        super().dropEvent(event)
        self.reordered.emit(
            [self.item(i).data(Qt.UserRole) for i in range(self.count())])


class PlaylistDock(QDockWidget):
    add_files_requested = pyqtSignal()
    add_folder_requested = pyqtSignal()
    remove_requested = pyqtSignal(list, bool)   # rows, delete files from disk
    clear_requested = pyqtSignal()
    play_requested = pyqtSignal(int)
    move_requested = pyqtSignal(int, int)
    reordered = pyqtSignal(list)
    external_paths_dropped = pyqtSignal(list)
    next_requested = pyqtSignal()
    prev_requested = pyqtSignal()
    repeat_mode_changed = pyqtSignal(int)
    shuffle_toggled = pyqtSignal(bool)
    analyze_motion_requested = pyqtSignal()
    scan_cancel_requested = pyqtSignal()
    protect_requested = pyqtSignal()        # encrypt playlist / selection -> .vmde
    unprotect_requested = pyqtSignal()      # decrypt .vmde back to the original format

    def __init__(self, parent=None):
        super().__init__(tr('Playlist'), parent)
        self.setObjectName('playlistDock')
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setFeatures(
            QDockWidget.DockWidgetMovable
            | QDockWidget.DockWidgetFloatable
            | QDockWidget.DockWidgetClosable
        )
        self._repeat = RepeatMode.OFF
        self._motion_mode = False
        self._build_ui()

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #

    def _build_ui(self):
        body = QWidget()
        body.setMinimumWidth(0)
        root = QVBoxLayout(body)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        # Wrapping toolbars so the dock's minimum width is one button, not the
        # sum of every button — that is what lets the dock shrink to a sliver.
        S = QStyle
        self._add_files_btn = _icon_button(S.SP_FileIcon, tr('Add files…'))
        self._add_folder_btn = _icon_button(S.SP_DirIcon, tr('Add folder…'))
        self._remove_btn = _icon_button(
            S.SP_TrashIcon,
            tr('Remove selected (hold Shift to delete files from disk)'))
        self._clear_btn = _icon_button(S.SP_DialogResetButton, tr('Clear playlist'))
        self._prev_btn = _icon_button(S.SP_MediaSkipBackward, tr('Previous track'))
        self._next_btn = _icon_button(S.SP_MediaSkipForward, tr('Next track'))
        self._down_btn = _glyph_button('▼', tr('Move down'))
        self._up_btn = _glyph_button('▲', tr('Move up'))
        self._repeat_btn = _glyph_button('🔁', tr('Repeat: off'), checkable=True)
        self._shuffle_btn = _glyph_button('🔀', tr('Shuffle'), checkable=True)
        self._analyze_btn = _glyph_button('🔍', tr('Analyze playlist for motion…'))
        self._protect_btn = _glyph_button('🔒', tr('Protect / unprotect files…'))

        # Match the player's other buttons — icon-only QPushButtons render taller
        # than text ones on Windows, so pin the height to a plain text button.
        btn_h = QPushButton('A').sizeHint().height()
        for b in (self._add_files_btn, self._add_folder_btn,
                  self._remove_btn, self._clear_btn,
                  self._prev_btn, self._next_btn, self._down_btn, self._up_btn,
                  self._repeat_btn, self._shuffle_btn, self._analyze_btn,
                  self._protect_btn):
            b.setFixedSize(_BTN_W, btn_h)

        self._analyze_group = _group(self._analyze_btn)
        self._analyze_group.setVisible(self._motion_mode)

        top_bar = FlowLayout(margin=0, spacing=8)
        top_bar.addWidget(_group(self._add_files_btn, self._add_folder_btn))
        top_bar.addWidget(_group(self._down_btn, self._up_btn))
        top_bar.addStretch()
        top_bar.addWidget(self._analyze_group)
        top_bar.addWidget(_group(self._protect_btn))
        top_bar.addWidget(_group(self._remove_btn, self._clear_btn))
        root.addLayout(top_bar)

        # Inline scan-progress row (hidden unless a motion scan is running) —
        # embedded here instead of a modal QProgressDialog so the main window
        # stays movable/minimizable even in "always on top" mode.
        self._scan_row = QWidget()
        self._scan_row.setVisible(False)
        scan_lay = QHBoxLayout(self._scan_row)
        scan_lay.setContentsMargins(0, 0, 0, 0)
        scan_lay.setSpacing(4)
        self._scan_progress = QProgressBar()
        self._scan_progress.setTextVisible(True)
        self._scan_cancel_btn = _icon_button(S.SP_DialogCancelButton, tr('Cancel'))
        self._scan_cancel_btn.setFixedSize(_BTN_W, btn_h)
        self._scan_cancel_btn.clicked.connect(self.scan_cancel_requested)
        scan_lay.addWidget(self._scan_progress, 1)
        scan_lay.addWidget(self._scan_cancel_btn)
        root.addWidget(self._scan_row)

        self._list = _DropList()
        self._list.setMinimumWidth(0)
        root.addWidget(self._list, 1)

        bottom_bar = FlowLayout(margin=0, spacing=8)
        bottom_bar.addWidget(_group(self._prev_btn, self._next_btn))
        bottom_bar.addStretch()
        bottom_bar.addWidget(_group(self._repeat_btn, self._shuffle_btn))
        root.addLayout(bottom_bar)

        self.setWidget(body)
        self._apply_repeat_state()

        self._add_files_btn.clicked.connect(self.add_files_requested)
        self._add_folder_btn.clicked.connect(self.add_folder_requested)
        self._remove_btn.clicked.connect(self._on_remove)
        self._clear_btn.clicked.connect(self.clear_requested)
        self._prev_btn.clicked.connect(self.prev_requested)
        self._next_btn.clicked.connect(self.next_requested)
        self._up_btn.clicked.connect(lambda: self._nudge(-1))
        self._down_btn.clicked.connect(lambda: self._nudge(1))
        self._repeat_btn.clicked.connect(self._on_repeat_click)
        self._shuffle_btn.toggled.connect(self.shuffle_toggled)
        self._analyze_btn.clicked.connect(self.analyze_motion_requested)
        self._protect_menu = QMenu(self)
        self._protect_menu.addAction(tr('Protect files (encrypt)…'), self.protect_requested.emit)
        self._protect_menu.addAction(tr('Unprotect files (decrypt)…'), self.unprotect_requested.emit)
        self._protect_btn.clicked.connect(
            lambda: self._protect_menu.popup(
                self._protect_btn.mapToGlobal(self._protect_btn.rect().bottomLeft())))
        self._list.play_requested.connect(self.play_requested)
        self._list.delete_pressed.connect(self._emit_remove)
        self._list.reordered.connect(self.reordered)
        self._list.external_paths_dropped.connect(self.external_paths_dropped)

    # ------------------------------------------------------------------ #
    # Controller-facing API
    # ------------------------------------------------------------------ #

    def set_entries(self, entries, current_index):
        # Preserve the user's selection across the rebuild (by path), so the
        # up/down buttons can be clicked repeatedly on the same item.
        selected_paths = {
            self._list.item(i).data(Qt.UserRole)
            for i in range(self._list.count())
            if self._list.item(i).isSelected()
        }
        self._list.blockSignals(True)
        self._list.clear()
        for i, entry in enumerate(entries):
            no_motion = self._motion_mode and entry.motion is False
            has_motion = self._motion_mode and entry.motion is True
            label = os.path.basename(entry.path) or entry.path
            if entry.protected:
                label = f'🔒 {label}'
            tooltip = entry.path
            if entry.missing:
                label = f'{label}  {tr("(missing)")}'
            elif no_motion:
                label = f'{label}  {tr("(no motion)")}'
                tooltip = f'{entry.path}\n{tr("No motion detected")}'
            elif has_motion:
                ts = _fmt_ms(entry.motion_ms) if entry.motion_ms is not None else '?'
                label = f'{label}  {tr("(motion at {})").format(ts)}'
                tooltip = f'{entry.path}\n{tr("Motion detected")}'
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, entry.path)
            item.setToolTip(tooltip)
            if entry.missing:
                item.setForeground(QColor(150, 150, 150))     # grey — wins
            elif no_motion:
                item.setForeground(QColor(200, 140, 0))       # amber — review me
            elif has_motion:
                item.setForeground(QColor(70, 160, 70))       # green — analyzed, has motion
            elif entry.protected:
                item.setForeground(QColor(60, 130, 220))      # blue — protected (.vmde)
            font = item.font()
            font.setBold(i == current_index)
            item.setFont(font)
            self._list.addItem(item)

        restored = [i for i in range(self._list.count())
                    if self._list.item(i).data(Qt.UserRole) in selected_paths]
        if restored:
            self._list.setCurrentRow(restored[0])
            for i in restored:
                self._list.item(i).setSelected(True)
        elif current_index is not None and 0 <= current_index < self._list.count():
            self._list.setCurrentRow(current_index)
        self._list.blockSignals(False)

    def select_row(self, row: int) -> None:
        """Make *row* the only selected (and current) row; clamps to the list."""
        count = self._list.count()
        if count == 0:
            return
        row = max(0, min(row, count - 1))
        self._list.clearSelection()
        self._list.setCurrentRow(row)
        item = self._list.item(row)
        item.setSelected(True)
        self._list.scrollToItem(item)

    def selected_paths(self) -> list:
        """Paths of the currently selected rows (order not guaranteed)."""
        return [i.data(Qt.UserRole) for i in self._list.selectedItems()]

    def set_repeat_mode(self, mode):
        self._repeat = RepeatMode(mode)
        self._apply_repeat_state()

    def set_shuffle(self, on):
        self._shuffle_btn.blockSignals(True)
        self._shuffle_btn.setChecked(bool(on))
        self._shuffle_btn.blockSignals(False)

    def set_motion_mode(self, on: bool) -> None:
        """Show/hide the motion-detection controls and lock/unlock the dock.

        While the mode is on the dock must stay visible (MainWindow forces
        that), so its own close button is disabled here too — otherwise the
        dock's title-bar X (or the one on its floating window) would offer a
        way to hide it that bypasses that guarantee.
        """
        self._motion_mode = bool(on)
        self._analyze_group.setVisible(self._motion_mode)
        features = self.features()
        if self._motion_mode:
            self.setFeatures(features & ~QDockWidget.DockWidgetClosable)
        else:
            self.setFeatures(features | QDockWidget.DockWidgetClosable)

    def show_scan_progress(self, total: int, text: str = None) -> None:
        """Show the inline progress row (motion scan, or encrypt/decrypt
        when ``text`` is given — then the format is set via
        ``set_scan_progress_text``)."""
        self._scan_progress.setRange(0, total)
        self._scan_progress.setValue(0)
        self._scan_progress.setFormat(
            text if text is not None else tr('Analyzing playlist for motion…') + '  %v/%m')
        self._scan_row.setVisible(True)

    def set_scan_progress_text(self, text: str) -> None:
        self._scan_progress.setFormat(text)

    def update_scan_progress(self, done: int, total: int) -> None:
        self._scan_progress.setRange(0, total)
        self._scan_progress.setValue(done)

    def hide_scan_progress(self) -> None:
        self._scan_row.setVisible(False)

    def set_scanning(self, active: bool) -> None:
        """Freeze structural playlist edits while a scan is running, but leave
        the queue itself interactive: the scanner walks its own captured list
        of paths (not the model), so double-clicking a row to play it, or
        selecting rows to remove/delete them, is safe at any point during a
        scan — most usefully for files already analyzed, which no longer need
        to wait for the rest of the queue to finish. Only bulk/reordering
        actions are blocked (they'd either race with newly-added files never
        being covered by the running scan, or collide with the list repaint
        that happens on every progress tick).
        """
        for b in (self._add_files_btn, self._add_folder_btn,
                  self._clear_btn, self._down_btn, self._up_btn, self._analyze_btn,
                  self._protect_btn):
            b.setEnabled(not active)
        self._list.setDragDropMode(
            QAbstractItemView.NoDragDrop if active else QAbstractItemView.InternalMove)

    # ------------------------------------------------------------------ #
    # Internal handlers
    # ------------------------------------------------------------------ #

    def _on_remove(self):
        shift = bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)
        self._emit_remove(shift)

    def _emit_remove(self, delete_from_disk: bool):
        rows = sorted({self._list.row(i) for i in self._list.selectedItems()})
        if rows:
            self.remove_requested.emit(rows, bool(delete_from_disk))

    def _nudge(self, delta):
        row = self._list.currentRow()
        target = row + delta
        if row >= 0 and 0 <= target < self._list.count():
            self.move_requested.emit(row, target)

    def _on_repeat_click(self):
        self._repeat = RepeatMode((int(self._repeat) + 1) % 3)
        self._apply_repeat_state()
        self.repeat_mode_changed.emit(int(self._repeat))

    def _apply_repeat_state(self):
        glyph, checked, tip = _REPEAT_STATES[self._repeat]
        self._repeat_btn.setText(glyph)
        self._repeat_btn.setToolTip(tr(tip))
        self._repeat_btn.setChecked(checked)
