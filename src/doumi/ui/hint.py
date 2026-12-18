"""마우스를 올렸을 때만 잠깐 뜨는 작은 설명 풍선."""

from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme

GAP = 6  # 기준이 되는 것과 풍선 사이 간격


class HintBubble(QWidget):
    """제목 한 줄 + 설명 몇 줄(+ 흐린 덧붙임 한 줄). 마우스 입력은 받지 않고 그대로 통과시킨다."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.ToolTip
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 9)
        layout.setSpacing(3)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setFont(theme.font(9.5, bold=True))
        self.title.setStyleSheet("color: white;")
        layout.addWidget(self.title)
        self.text = QLabel()
        self.text.setTextFormat(Qt.PlainText)
        self.text.setFont(theme.font(9))
        self.text.setStyleSheet("color: #E4EFEC;")
        layout.addWidget(self.text)
        self.foot = QLabel()
        self.foot.setTextFormat(Qt.PlainText)
        self.foot.setFont(theme.font(8))
        self.foot.setStyleSheet("color: #9DB5AE;")
        self.foot.setContentsMargins(0, 3, 0, 0)
        layout.addWidget(self.foot)

        self._anchor = QRect()
        self._delay = QTimer(self, singleShot=True, timeout=self._show_now)
        self._auto_hide = QTimer(self, singleShot=True, timeout=self.hide)

    def show_for(
        self, anchor: QRect, title: str, text: str = "", delay_ms: int = 0, hide_after_ms: int = 0, foot: str = ""
    ) -> None:
        """anchor(화면 좌표) 바로 위에 띄운다. 위에 자리가 없으면 아래에 띄운다."""
        self._anchor = QRect(anchor)
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self.foot.setText(foot)
        self.foot.setVisible(bool(foot))
        self._auto_hide.stop()
        if hide_after_ms:
            self._auto_hide.start(delay_ms + hide_after_ms)
        if delay_ms:
            self._delay.start(delay_ms)
        else:
            self._delay.stop()
            self._show_now()

    def cancel(self) -> None:
        self._delay.stop()
        self._auto_hide.stop()
        self.hide()

    def _show_now(self) -> None:
        self.layout().activate()
        self.resize(self.layout().sizeHint())
        screen = QGuiApplication.screenAt(self._anchor.center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = self._anchor.center().x() - self.width() // 2
        y = self._anchor.top() - self.height() - GAP
        if y < area.top():
            y = self._anchor.bottom() + GAP
        x = max(area.left() + 4, min(x, area.right() - self.width() - 4))
        self.move(x, y)
        self.show()
        self.raise_()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(34, 49, 58, 242))
        p.drawRoundedRect(QRectF(self.rect()), 10, 10)
