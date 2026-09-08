"""Glue between the playlist model, its dock panel, and MainWindow.

MainWindow talks to this object; it never touches ``PlaylistModel`` or
``PlaylistDock`` directly. Folder scanning runs on a worker thread so a large
tree can't freeze the UI (same idiom as ``ThumbnailWorker``).
"""

import os

from PyQt5.QtCore import QObject, QThread, pyqtSignal
from PyQt5.QtWidgets import QFileDialog

from player.i18n import tr
from player.media_scan import is_video_file, probe_video_content, scan_folder
from player.playlist_model import PlaylistModel, RepeatMode
from player.playlist_panel import PlaylistDock


def _video_filter() -> str:
    return (
        f'{tr("Video Files")} (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm '
        f'*.ts *.m2ts *.m4v *.3gp *.ogv *.mpg *.mpeg);;{tr("All Files")} (*)'
    )


class _ScanWorker(QObject):
    done = pyqtSignal(list)

    def scan(self, root: str):
        try:
            self.done.emit(scan_folder(root))
        except Exception:
            self.done.emit([])


class PlaylistController(QObject):
    play_path = pyqtSignal(str)     # -> MainWindow._play_from_playlist
    _scan_request = pyqtSignal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._model = PlaylistModel()
        self.dock = PlaylistDock(parent)
        self._play_first_pending = False

        self._thread = QThread(self)
        self._worker = _ScanWorker()
        self._worker.moveToThread(self._thread)
        self._scan_request.connect(self._worker.scan)
        self._worker.done.connect(self._on_scan_done)
        self._thread.start()

        self._wire()
        self._refresh()

    # ------------------------------------------------------------------ #
    # Wiring
    # ------------------------------------------------------------------ #

    def _wire(self):
        d = self.dock
        d.add_files_requested.connect(self._add_files)
        d.add_folder_requested.connect(self._add_folder)
        d.remove_requested.connect(self._remove)
        d.clear_requested.connect(self._clear)
        d.play_requested.connect(self._play_row)
        d.move_requested.connect(self._move)
        d.reordered.connect(self._reordered)
        d.external_paths_dropped.connect(lambda paths: self.enqueue(paths))
        d.next_requested.connect(self.advance)
        d.prev_requested.connect(self.go_prev)
        d.repeat_mode_changed.connect(lambda m: self._model.set_repeat(RepeatMode(m)))
        d.shuffle_toggled.connect(self._model.set_shuffle)

    # ------------------------------------------------------------------ #
    # MainWindow-facing API
    # ------------------------------------------------------------------ #

    def enqueue(self, paths, play_first: bool = False) -> None:
        """Add dropped/chosen paths. Folders are scanned recursively (async).

        When ``play_first`` is set, playback starts on the first item added by
        this call (used for a folder / multi-file drop on the video area).
        """
        dirs = [p for p in paths if os.path.isdir(p)]
        files = [p for p in paths if not os.path.isdir(p)]
        videos = [p for p in files
                  if is_video_file(p) or probe_video_content(p)]

        self._play_first_pending = bool(play_first)
        if videos:
            self._add_and_maybe_play(videos)
        for folder in dirs:
            self._scan_request.emit(folder)

    def has_active_next(self) -> bool:
        return self._model.next_index() is not None

    def advance(self) -> None:
        self._advance_dir(+1)

    def go_prev(self) -> None:
        self._advance_dir(-1)

    def clear_current_highlight(self) -> None:
        """Called when a file is opened outside the playlist."""
        self._model.set_current(None)
        self._refresh()

    # -- persistence of the repeat / shuffle toggles (not the queue) -- #

    def repeat_mode(self) -> int:
        return int(self._model.repeat)

    def shuffle(self) -> bool:
        return self._model.shuffle

    def apply_persisted_state(self, repeat: int, shuffle: bool) -> None:
        self._model.set_repeat(RepeatMode(repeat))
        self._model.set_shuffle(bool(shuffle))
        self.dock.set_repeat_mode(RepeatMode(repeat))
        self.dock.set_shuffle(bool(shuffle))

    def shutdown(self) -> None:
        self._thread.quit()
        self._thread.wait(3000)

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #

    def _advance_dir(self, direction: int) -> None:
        guard = len(self._model) + 1
        while guard > 0:
            guard -= 1
            nxt = (self._model.next_index() if direction > 0
                   else self._model.prev_index())
            if nxt is None:
                self._refresh()
                return
            self._model.set_current(nxt)
            entry = self._model.current_entry()
            if entry and os.path.exists(entry.path):
                self._model.mark_missing(nxt, False)
                self._refresh()
                self.play_path.emit(entry.path)
                return
            self._model.mark_missing(nxt, True)
        self._refresh()

    def _add_and_maybe_play(self, paths) -> None:
        before = len(self._model)
        added = self._model.add_paths(paths)
        self._refresh()
        if added and self._play_first_pending:
            self._play_first_pending = False
            self._play_index(before)

    def _on_scan_done(self, paths) -> None:
        if paths:
            self._add_and_maybe_play(paths)

    def _play_index(self, index: int) -> None:
        self._model.set_current(index)
        self._refresh()
        entry = self._model.current_entry()
        if entry:
            self.play_path.emit(entry.path)

    def _play_row(self, row: int) -> None:
        self._play_index(row)

    def _remove(self, rows) -> None:
        self._model.remove(rows)
        self._refresh()

    def _clear(self) -> None:
        self._model.clear()
        self._refresh()

    def _move(self, src: int, dst: int) -> None:
        self._model.move(src, dst)
        self._refresh()

    def _reordered(self, ordered_paths) -> None:
        self._model.reorder(ordered_paths)
        self._refresh()

    def _add_files(self) -> None:
        start = self._settings.last_directory()
        paths, _ = QFileDialog.getOpenFileNames(
            self.dock, tr('Add files to playlist'), start, _video_filter())
        if paths:
            self._settings.set_last_directory(os.path.dirname(paths[0]))
            self.enqueue(paths)

    def _add_folder(self) -> None:
        start = self._settings.last_directory()
        folder = QFileDialog.getExistingDirectory(
            self.dock, tr('Add folder to playlist'), start)
        if folder:
            self._settings.set_last_directory(folder)
            self.enqueue([folder])

    def _refresh(self) -> None:
        self.dock.set_entries(self._model.entries(), self._model.current_index())
