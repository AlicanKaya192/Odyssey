"""Sığmayanı alt satıra indiren yerleşim (hap düğmeleri için).

`QGridLayout` sütun sayısını sabit tutuyor: uzun adlı düğmeler daralıp yazısı
kesiliyordu ("Natural Language Processing"). Burada her öğe doğal
genişliğinde, satır dolunca alttaki satıra geçiyor; yükseklik genişliğe göre
hesaplandığı için üst yerleşim yeterli yeri ayırıyor.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QLayoutItem, QWidget


class FlowLayout(QLayout):
    def __init__(self, parent: QWidget | None = None, spacing: int = 8) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        boy = QSize()
        for item in self._items:
            boy = boy.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return boy + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _place(self, rect: QRect, move: bool) -> int:
        m = self.contentsMargins()
        alan = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, satir = alan.x(), alan.y(), 0
        for item in self._items:
            if item.isEmpty():
                continue
            boy = item.sizeHint()
            if x > alan.x() and x + boy.width() > alan.right() + 1:
                x = alan.x()
                y += satir + self._gap
                satir = 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), boy))
            x += boy.width() + self._gap
            satir = max(satir, boy.height())
        return y + satir - rect.y() + m.bottom()
