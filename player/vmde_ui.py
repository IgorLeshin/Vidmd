"""Qt side of protected (.vmde) files: the PIN prompt.

mpv opens ``vidmd://`` streams on its own threads, where no dialog can be
shown, so the key must already be in ``vmde.keyring`` before ``loadfile``.
Call ``ensure_unlocked()`` on the GUI thread before handing a path to mpv.
"""

import ctypes
import hmac
import os
import sys

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFormLayout,
                             QInputDialog, QLabel, QLineEdit, QMessageBox,
                             QVBoxLayout)

from player import vmde
from player.i18n import tr
from player.vmde_worker import CryptoJob


def _force_foreground(widget) -> None:
    """Make ``widget``'s window the active one, even when another process
    (e.g. Explorer right after a drag & drop) owns the foreground — Windows
    otherwise refuses ``SetForegroundWindow`` from a background app and the
    dialog shows up without keyboard focus. Attaching our input queue to the
    foreground thread for the call is the standard workaround."""
    widget.raise_()
    widget.activateWindow()
    if sys.platform != 'win32':
        return
    try:
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.GetWindowThreadProcessId.restype = ctypes.c_ulong
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
        hwnd = int(widget.winId())
        fg = user32.GetForegroundWindow()
        if not fg or fg == hwnd:
            return
        fg_tid = user32.GetWindowThreadProcessId(fg, None)
        my_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        attached = fg_tid != my_tid and user32.AttachThreadInput(fg_tid, my_tid, True)
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(fg_tid, my_tid, False)
    except Exception:
        pass


def _focus_when_shown(dialog, field_getter) -> None:
    """Once ``dialog`` is on screen: bring it to the front and put the caret
    in the field returned by ``field_getter()``."""
    def go():
        _force_foreground(dialog)
        field = field_getter()
        if field is not None:
            field.setFocus(Qt.ActiveWindowFocusReason)
            field.selectAll()
    QTimer.singleShot(0, go)


def _ask_pin(parent, title: str, label: str):
    """Password-style ``QInputDialog.getText`` that grabs keyboard focus.
    Returns ``(text, ok)``."""
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setInputMode(QInputDialog.TextInput)
    dlg.setTextEchoMode(QLineEdit.Password)
    _focus_when_shown(dlg, lambda: dlg.findChild(QLineEdit))
    ok = dlg.exec_() == QDialog.Accepted
    return dlg.textValue(), ok


def _busy(fn, *args):
    """Run a (possibly PBKDF2-slow) call with a wait cursor."""
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        return fn(*args)
    finally:
        QApplication.restoreOverrideCursor()


def ensure_unlocked(parent, path: str) -> bool:
    """True if ``path`` is playable: not protected, or unlocked by a known /
    newly entered PIN. False if the user cancelled or the file is corrupt."""
    if not vmde.is_vmde(path):
        return True
    try:
        header = vmde.read_header(path)
    except (OSError, vmde.VmdeError) as e:
        QMessageBox.warning(parent, tr('Protected file'),
                            tr('Cannot open protected file {}:\n{}').format(
                                os.path.basename(path), e))
        return False
    if vmde.keyring.has_pins() and _busy(vmde.keyring.key_for, header) is not None:
        return True

    prompt = tr('Enter the PIN for the protected file\n{}').format(os.path.basename(path))
    error = ''
    while True:
        pin, ok = _ask_pin(parent, tr('Protected file'),
                           (error + '\n\n' if error else '') + prompt)
        if not ok:
            return False
        pin = pin.strip()
        if pin and _busy(vmde.keyring.try_pin, pin, header) is not None:
            return True
        error = tr('Wrong PIN.')


def unlock_many(parent, paths) -> None:
    """Prompt for every still-locked protected file in ``paths`` — files that
    share a salt unlock together after one PIN. Stops on the first cancel;
    files left locked simply fail to open later."""
    for p in paths:
        if vmde.is_vmde(p) and not ensure_unlocked(parent, p):
            return


# --------------------------------------------------------------------------- #
# Collection PIN for encryption
# --------------------------------------------------------------------------- #

class _NewPinDialog(QDialog):
    """First encryption on this machine: choose the collection PIN (twice)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Protect files'))
        lay = QVBoxLayout(self)
        info = QLabel(tr('Choose the PIN for your protected files. The same PIN '
                         'is used for every file.\n\nRemember it: protected files '
                         'cannot be recovered without the PIN.'))
        info.setWordWrap(True)
        lay.addWidget(info)
        form = QFormLayout()
        self._pin = QLineEdit()
        self._pin.setEchoMode(QLineEdit.Password)
        self._pin2 = QLineEdit()
        self._pin2.setEchoMode(QLineEdit.Password)
        form.addRow(tr('PIN:'), self._pin)
        form.addRow(tr('Repeat PIN:'), self._pin2)
        lay.addLayout(form)
        self._err = QLabel('')
        self._err.setStyleSheet('color: #d04040;')
        lay.addWidget(self._err)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._check)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        _focus_when_shown(self, lambda: self._pin)

    def _check(self):
        a, b = self._pin.text().strip(), self._pin2.text().strip()
        if not a:
            self._err.setText(tr('The PIN must not be empty.'))
        elif a != b:
            self._err.setText(tr('The PINs do not match.'))
        else:
            self.accept()

    def pin(self) -> str:
        return self._pin.text().strip()


def collection_job(parent, settings):
    """Key material for encrypting with the collection PIN, or ``None`` if the
    user cancelled.

    The collection salt and the PIN's key check live in ``AppSettings``
    (created on the first encryption). A PIN already entered this session is
    reused without asking; a PIN that doesn't match the collection is refused.
    """
    salt = settings.vmde_salt()
    if salt is None:
        salt = os.urandom(16)
        settings.set_vmde_salt(salt)
        settings.set_vmde_key_check(b'')       # a new salt invalidates any old check
    check = settings.vmde_key_check()
    it = vmde.DEFAULT_ITERATIONS

    def matches(pin):
        key = _busy(vmde.derive_key, pin, salt, it)
        return key if hmac.compare_digest(vmde.key_check_value(key), check) else None

    if check is None:                                   # first time: choose a PIN
        dlg = _NewPinDialog(parent)
        if dlg.exec_() != QDialog.Accepted:
            return None
        pin = dlg.pin()
        key = _busy(vmde.derive_key, pin, salt, it)
        settings.set_vmde_key_check(vmde.key_check_value(key))
        vmde.keyring.add_pin(pin)
        return CryptoJob(pin, salt, key, it)

    # Known collection: try the session's PINs first (no prompt).
    fake = vmde.VmdeHeader(it, salt, b'\0' * 16, check, 0, '')
    for pin in vmde.keyring.pins():
        key = _busy(vmde.keyring.try_pin, pin, fake)
        if key is not None:
            return CryptoJob(pin, salt, key, it)

    error = ''
    while True:
        pin, ok = _ask_pin(
            parent, tr('Protect files'),
            (error + '\n\n' if error else '') + tr('Enter the PIN of your protected files:'))
        if not ok:
            return None
        pin = pin.strip()
        key = matches(pin) if pin else None
        if key is not None:
            vmde.keyring.add_pin(pin)
            return CryptoJob(pin, salt, key, it)
        error = tr('This PIN does not match the PIN of your protected files.')
