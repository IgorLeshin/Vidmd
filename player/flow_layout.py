"""A layout that lays widgets out left-to-right and wraps to the next row when
it runs out of horizontal space (Qt's classic FlowLayout example, PyQt5 port,
plus an ``addStretch()`` that right-aligns everything added after it).

Used for the playlist toolbars: each toolbar item is a *group* widget (a pair of
buttons), so the layout only ever wraps whole groups, never a half-group; and
``addStretch()`` pins the trailing group to the right edge.
"""

from PyQt5.QtCore import QMargins, QPoint, QRect, QSize, Qt
from PyQt5.QtWidgets import QLayout, QSizePolicy, QSpacerItem


class FlowLayout(QLayout):
    def __init__(self, parent=None, margin=0, spacing=4):
        super().__init__(parent)
        if parent is not None:
            self.setContentsMargins(QMargins(margin, margin, margin, margin))
        self.setSpacing(spacing)
        self._items = []

    def __del__(self):
        while self._items:
            self._items.pop()

    # -- QLayout plumbing ------------------------------------------------ #

    def addItem(self, item):
        self._items.append(item)

    def addStretch(self):
        """Items after this call are right-aligned on the stretch's row; if they
        wrap onto a later row they flow left like everything else."""
        self.addItem(QSpacerItem(0, 0, QSizePolicy.Expanding, QSizePolicy.Minimum))

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            if item.spacerItem() is not None:
                continue
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(),
                      margins.top() + margins.bottom())
        return size

    # -- core ---------------------------------------------------------- #

    def _do_layout(self, rect, test_only):
        left, top, right, bottom = self.getContentsMargins()
        effective = rect.adjusted(left, top, -right, -bottom)
        spacing = self.spacing()

        x = effective.x()
        y = effective.y()
        line_height = 0
        rows = []                 # each: list of [item, QRect]
        row = []
        stretch_row = None        # index into `rows` of the row holding the stretch
        stretch_col = None        # column in that row from which to right-align

        for item in self._items:
            if item.spacerItem() is not None:
                if stretch_row is None:
                    stretch_row = len(rows)
                    stretch_col = len(row)
                continue

            hint = item.sizeHint()
            next_x = x + hint.width() + spacing
            if next_x - spacing > effective.right() and row:
                rows.append(row)
                row = []
                x = effective.x()
                y += line_height + spacing
                line_height = 0
                next_x = x + hint.width() + spacing

            row.append([item, QRect(QPoint(x, y), hint)])
            x = next_x
            line_height = max(line_height, hint.height())

        if row:
            rows.append(row)

        # Right-align the trailing items only on the row the stretch marker landed
        # on. If they wrapped to a later row that row has just the left items, so
        # nothing is shifted and the wrapped items flow left normally.
        if stretch_row is not None and stretch_row < len(rows):
            placed = rows[stretch_row]
            if stretch_col < len(placed):
                last = placed[-1][1]
                gap = effective.right() - (last.x() + last.width())
                if gap > 0:
                    for k in range(stretch_col, len(placed)):
                        placed[k][1].moveLeft(placed[k][1].x() + gap)

        if not test_only:
            for placed in rows:
                for it, r in placed:
                    it.setGeometry(r)

        return y + line_height - rect.y() + bottom
