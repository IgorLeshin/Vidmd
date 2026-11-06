"""Glue between the playlist model, its dock panel, and MainWindow.

MainWindow talks to this object; it never touches ``PlaylistModel`` or
``PlaylistDock`` directly. Folder scanning runs on a worker thread so a large
tree can't freeze the UI (same idiom as ``ThumbnailWorker``).
"""

import os

from PyQt5.QtCore import QObject, QThread, pyqtSignal
from PyQt5.QtWidgets import QFileDialog, QMessageBox

from player import debug_log
from player.i18n import tr
from player.media_scan import is_video_file, probe_video_content, scan_folder
from player import playlist_io
from player.motion_detector import MotionConfig
from player.motion_worker import MotionScanWorker
from player.playlist_model import PlaylistModel, RepeatMode
from player.playlist_panel import PlaylistDock
from player import vmde, vmde_ui, vmde_worker
from player.vmde_worker import MODE_DECRYPT, MODE_ENCRYPT, VmdeWorker

def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


_REPEAT_NAME = {RepeatMode.OFF: 'off', RepeatMode.ALL: 'all', RepeatMode.ONE: 'one'}
_REPEAT_FROM_NAME = {v: k for k, v in _REPEAT_NAME.items()}


def _video_filter() -> str:
    return (
        f'{tr("Video Files")} (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm '
        f'*.ts *.m2ts *.m4v *.3gp *.ogv *.mpg *.mpeg *.vmde);;{tr("All Files")} (*)'
    )


class _ScanWorker(QObject):
    done = pyqtSignal(list)

    def scan(self, root: str):
        try:
            self.done.emit(scan_folder(root))
        except Exception:
            self.done.emit([])


class PlaylistController(QObject):
    play_path = pyqtSignal(str, object)   # -> MainWindow._play_from_playlist (path, start_ms|None)
    current_motion_updated = pyqtSignal(object)  # motion_ms|None, for the currently playing entry
    scanning_changed = pyqtSignal(bool)   # a motion scan started/finished
    _scan_request = pyqtSignal(str)
    _motion_request = pyqtSignal(list, object)   # (paths, MotionConfig) -> worker.analyze
    _crypto_request = pyqtSignal(str, list, object)   # (mode, paths, CryptoJob) -> VmdeWorker.run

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

        # Motion scanner — its own thread + hidden mpv instance
        self._motion_thread = QThread(self)
        self._motion_worker = MotionScanWorker()
        self._motion_worker.moveToThread(self._motion_thread)
        self._motion_request.connect(self._motion_worker.analyze)
        self._motion_worker.file_analyzed.connect(self._on_motion_file)
        self._motion_worker.progress.connect(self._on_motion_progress)
        self._motion_worker.finished.connect(self._on_motion_finished)
        self._motion_worker.error.connect(self._on_motion_error)
        self._motion_thread.start()
        self._motion_active = False

        # Encrypt / decrypt (.vmde) — a third worker thread
        self._crypto_thread = QThread(self)
        self._crypto_worker = VmdeWorker()
        self._crypto_worker.moveToThread(self._crypto_thread)
        self._crypto_request.connect(self._crypto_worker.run)
        self._crypto_worker.file_done.connect(self._on_crypto_file)
        self._crypto_worker.progress.connect(self._on_crypto_progress)
        self._crypto_worker.finished.connect(self._on_crypto_finished)
        self._crypto_thread.start()
        self._crypto_active = False
        self._crypto_mode = ''
        self._crypto_paths = []
        self._crypto_results = {}
        # source <-> result pairs made this session (both directions), so a
        # second Protect / Unprotect doesn't duplicate files whose twin is
        # still in the queue (e.g. originals not deleted yet).
        self._twins = {}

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
        d.external_paths_dropped.connect(self._on_external_dropped)
        d.next_requested.connect(self.advance)
        d.prev_requested.connect(self.go_prev)
        d.repeat_mode_changed.connect(lambda m: self._model.set_repeat(RepeatMode(m)))
        d.shuffle_toggled.connect(self._model.set_shuffle)
        d.analyze_motion_requested.connect(self.analyze_motion)
        d.scan_cancel_requested.connect(self._on_cancel_scan)
        d.protect_requested.connect(self.protect_files)
        d.unprotect_requested.connect(self.unprotect_files)

    # ------------------------------------------------------------------ #
    # MainWindow-facing API
    # ------------------------------------------------------------------ #

    def _on_external_dropped(self, paths) -> None:
        """Handle a drop onto the playlist dock itself.

        A single ``*.vidmd.json`` playlist file is loaded into the queue
        (mirrors ``MainWindow.dropEvent``'s handling of the same drop onto the
        video area); everything else is enqueued as usual.
        """
        if (len(paths) == 1 and not os.path.isdir(paths[0])
                and playlist_io.looks_like_playlist(paths[0])):
            self.load_from_file(paths[0])
            return
        self.enqueue(paths)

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

    # ---- motion-detection utility ---- #

    def analyze_motion(self) -> None:
        """Scan the playlist (or the current selection, if any) for motion and
        highlight the files that have none.
        """
        if self._motion_active or self._crypto_active:
            return                                          # a run is in progress

        selected = set(self.dock.selected_paths())
        wanted = [e.path for e in self._model.entries()
                  if not e.missing and os.path.exists(e.path)
                  and (not selected or e.path in selected)]
        if not wanted:
            QMessageBox.information(
                self.dock, tr('Analyze playlist for motion'),
                tr('The playlist has no analyzable files.'))
            return

        vmde_ui.unlock_many(self.dock, wanted)   # protected files need a PIN first

        cfg = MotionConfig(
            sensitivity=self._settings.motion_sensitivity(),
            sample_value=self._settings.motion_sample_value(),
            sample_unit=self._settings.motion_sample_unit(),
        )

        target = set(wanted)
        for i, e in enumerate(self._model.entries()):
            if e.path in target:
                self._model.mark_motion(i, None)
        self._refresh()

        self._motion_active = True
        self.scanning_changed.emit(True)
        self.dock.set_scanning(True)
        self.dock.show_scan_progress(len(wanted))
        self._motion_request.emit(wanted, cfg)

    def set_motion_mode(self, on: bool) -> None:
        self.dock.set_motion_mode(on)
        self._refresh()

    def _on_cancel_scan(self) -> None:
        """Runs on the GUI thread (this object's own thread), so this is a
        plain synchronous call into the worker — not a cross-thread queued
        signal. That matters: ``analyze()`` runs to completion on the worker
        thread's event loop without yielding, so a signal connected directly
        from the dock (a different thread) to ``worker.cancel`` would sit
        queued and undelivered until the scan finished on its own, making
        Cancel a no-op for the run it was meant to stop.
        """
        if self._crypto_active:
            self._crypto_worker.cancel()
        else:
            self._motion_worker.cancel()

    # ---- protected files (.vmde): encrypt / decrypt ---- #

    def is_busy(self) -> bool:
        """A motion scan or an encrypt / decrypt run is in progress."""
        return self._motion_active or self._crypto_active

    def _crypto_targets(self, want_protected: bool) -> list:
        """Selection if any, else the whole queue: existing files whose
        protected state is ``want_protected`` and that don't already have a
        converted twin (made this session) in the queue."""
        self._fill_protected()
        selected = set(self.dock.selected_paths())
        queued = {_norm(e.path) for e in self._model.entries()}
        return [e.path for e in self._model.entries()
                if not e.missing and os.path.isfile(e.path)
                and bool(e.protected) == want_protected
                and (not selected or e.path in selected)
                and self._twins.get(_norm(e.path)) not in queued]

    def protect_files(self) -> None:
        """Encrypt the playlist (or selection) into ``.vmde`` files placed right
        after their originals. Originals are kept."""
        if self.is_busy():
            return
        paths = self._crypto_targets(want_protected=False)
        if not paths:
            QMessageBox.information(self.dock, tr('Protect files'),
                                    tr('There are no unprotected files to protect.'))
            return
        job = vmde_ui.collection_job(self.dock, self._settings)
        if job is None:
            return
        self._start_crypto(MODE_ENCRYPT, paths, job)

    def unprotect_files(self) -> None:
        """Decrypt protected files back to their original format, placed right
        after the ``.vmde`` entries. The ``.vmde`` files are kept."""
        if self.is_busy():
            return
        paths = self._crypto_targets(want_protected=True)
        if not paths:
            QMessageBox.information(self.dock, tr('Unprotect files'),
                                    tr('There are no protected files to unprotect.'))
            return
        vmde_ui.unlock_many(self.dock, paths)      # files still locked are reported later
        self._start_crypto(MODE_DECRYPT, paths, vmde_worker.CryptoJob())

    def _start_crypto(self, mode, paths, job) -> None:
        self._crypto_active = True
        self._crypto_mode = mode
        self._crypto_paths = list(paths)
        self._crypto_results = {}
        self.scanning_changed.emit(True)
        self.dock.set_scanning(True)
        self.dock.show_scan_progress(1000, '')
        self._crypto_request.emit(mode, list(paths), job)

    def _on_crypto_progress(self, index, count, done, total) -> None:
        if not self._crypto_active:
            return
        verb = tr('Protecting') if self._crypto_mode == MODE_ENCRYPT else tr('Unprotecting')
        name = (os.path.basename(self._crypto_paths[index])
                if index < len(self._crypto_paths) else '')
        shown = min(index + 1, count)
        self.dock.set_scan_progress_text(f'{verb} {shown}/{count}: {name}  %p%')
        self.dock.update_scan_progress(int(1000 * done / max(1, total)), 1000)

    def _on_crypto_file(self, src, dst, outcome, message) -> None:
        self._crypto_results.setdefault(outcome, []).append((src, message))
        if outcome == vmde_worker.OK and dst:
            self._twins[_norm(src)] = _norm(dst)
            self._twins[_norm(dst)] = _norm(src)
            self._model.insert_after(src, dst,
                                     protected=(self._crypto_mode == MODE_ENCRYPT))
            self._refresh()

    def _on_crypto_finished(self) -> None:
        mode = self._crypto_mode
        res = self._crypto_results
        self._crypto_active = False
        self.scanning_changed.emit(False)
        self.dock.hide_scan_progress()
        self.dock.set_scanning(False)
        self._refresh()

        def n(k):
            return len(res.get(k, []))

        enc = mode == MODE_ENCRYPT
        title = tr('Protect files') if enc else tr('Unprotect files')
        lines = [(tr('Protected: {}') if enc else tr('Unprotected: {}')).format(n(vmde_worker.OK))]
        if n(vmde_worker.SKIPPED):
            lines.append(tr('Skipped: {}').format(n(vmde_worker.SKIPPED)))
        if n(vmde_worker.LOCKED):
            lines.append(tr('Wrong or missing PIN: {}').format(n(vmde_worker.LOCKED)))
        if n(vmde_worker.CANCELLED):
            lines.append(tr('Cancelled: {}').format(n(vmde_worker.CANCELLED)))
        if n(vmde_worker.FAILED):
            lines.append(tr('Failed: {}').format(n(vmde_worker.FAILED)))
        details = [f'{os.path.basename(p)}: {m}' for p, m in res.get(vmde_worker.FAILED, [])]
        details += [f'{os.path.basename(p)}: {tr("could not open (wrong PIN)")}'
                    for p, _ in res.get(vmde_worker.LOCKED, [])]
        box = QMessageBox(self.dock)
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Warning if details else QMessageBox.Information)
        box.setText('\n'.join(lines))
        if details:
            box.setDetailedText('\n'.join(details))
        box.exec_()

    def _fill_protected(self) -> None:
        """Classify entries not checked yet (reads 8 bytes per new entry, once)."""
        for i, e in enumerate(self._model.entries()):
            if e.protected is None:
                self._model.mark_protected(i, vmde.is_vmde(e.path))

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

    # ---- save / load the queue to a JSON playlist file ---- #

    def save_to_file(self, path: str) -> None:
        paths = [e.path for e in self._model.entries()]
        text = playlist_io.to_json(
            paths, path,
            repeat=_REPEAT_NAME[self._model.repeat],
            shuffle=self._model.shuffle,
        )
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
        except OSError as e:
            QMessageBox.warning(
                self.dock, tr('Save Playlist'),
                tr('Could not save playlist: {}').format(e))
            return
        self._settings.set_last_directory(os.path.dirname(path))

    def load_from_file(self, path: str) -> None:
        try:
            with open(path, 'r', encoding='utf-8') as f:
                text = f.read()
        except OSError as e:
            QMessageBox.warning(
                self.dock, tr('Open Playlist'),
                tr('Could not open playlist: {}').format(e))
            return
        try:
            loaded = playlist_io.from_json(text, path)
        except ValueError:
            QMessageBox.warning(
                self.dock, tr('Open Playlist'),
                tr('Not a valid Vidmd playlist file'))
            return

        self._model.add_paths(loaded.items)        # append + dedup by path
        self.apply_persisted_state(
            int(_REPEAT_FROM_NAME[loaded.repeat]), loaded.shuffle)
        for i, entry in enumerate(self._model.entries()):
            self._model.mark_missing(i, not os.path.exists(entry.path))
        self._settings.set_last_directory(os.path.dirname(path))
        self._refresh()

    def shutdown(self) -> None:
        self._motion_worker.cancel()
        self._crypto_worker.cancel()
        self._crypto_thread.quit()
        self._crypto_thread.wait(5000)
        self._thread.quit()
        self._thread.wait(3000)
        self._motion_thread.quit()
        self._motion_thread.wait(3000)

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
                self.play_path.emit(entry.path, entry.motion_ms)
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

    # ---- motion scan callbacks (GUI thread) ---- #

    def _on_motion_file(self, path: str, result, motion_ts) -> None:
        motion_ms = int(motion_ts * 1000) if motion_ts is not None else None
        for i, e in enumerate(self._model.entries()):
            if e.path == path:
                self._model.mark_motion(i, result, motion_ms)   # path lookup survives reorder
                if i == self._model.current_index():
                    self.current_motion_updated.emit(motion_ms)

    def _on_motion_progress(self, done: int, total: int) -> None:
        self.dock.update_scan_progress(done, total)
        self._refresh()                                  # repaint highlights per tick

    def _on_motion_error(self, path: str, message: str) -> None:
        debug_log.log('motion scan: %s: %s' % (path, message))

    def _on_motion_finished(self) -> None:
        self._motion_active = False
        self.scanning_changed.emit(False)
        self.dock.hide_scan_progress()
        self.dock.set_scanning(False)
        self._refresh()

    def current_motion_ms(self):
        return self._model.current_motion_ms()

    def _play_index(self, index: int) -> None:
        self._model.set_current(index)
        self._refresh()
        entry = self._model.current_entry()
        if entry:
            self.play_path.emit(entry.path, entry.motion_ms)

    def _play_row(self, row: int) -> None:
        self._play_index(row)

    def _remove(self, rows, delete_from_disk: bool = False) -> None:
        entries = self._model.entries()
        removed_paths = [entries[r].path for r in rows if 0 <= r < len(entries)]
        if delete_from_disk:
            on_disk = [p for p in removed_paths if os.path.isfile(p)]
            if on_disk and not self._confirm_disk_delete(len(on_disk)):
                return
            errors = self._erase_files(on_disk)
            if errors:
                QMessageBox.warning(
                    self.dock, tr('Delete files from disk'),
                    tr('Could not delete some files:\n{}').format('\n'.join(errors)))
        if self._motion_active:
            for p in removed_paths:
                self._motion_worker.skip(p)
        valid = sorted({r for r in rows if 0 <= r < len(entries)})
        self._model.remove(rows)
        self._refresh()
        if valid:
            # Select the row that followed the last removed one (it now sits
            # at last+1-len(valid)); select_row clamps to the new last row.
            self.dock.select_row(valid[-1] + 1 - len(valid))

    def _confirm_disk_delete(self, count: int) -> bool:
        box = QMessageBox(self.dock)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(tr('Delete files from disk'))
        box.setText(tr('Delete the selected files from disk?'))
        box.setInformativeText(
            tr('{} file(s) will be permanently deleted. This cannot be undone.')
            .format(count))
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        return box.exec_() == QMessageBox.Yes

    @staticmethod
    def _erase_files(paths) -> list:
        errors = []
        for p in paths:
            try:
                os.remove(p)
            except OSError as e:
                errors.append(f'{os.path.basename(p)}: {e}')
        return errors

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
        self._fill_protected()
        self.dock.set_entries(self._model.entries(), self._model.current_index())
