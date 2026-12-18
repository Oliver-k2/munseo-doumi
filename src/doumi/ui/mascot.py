"""바탕화면에 떠 있는 마스코트 '통이'. 서류를 담는 원통 모양이고, 여기에 파일을 끌어다 놓는다."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

IDLE, HOVER, WORKING, DONE, SAD = "idle", "hover", "working", "done", "sad"

BODY_LIGHT = QColor("#8FE3CB")
BODY = QColor("#55C4A8")
BODY_DARK = QColor("#2FA98C")
INSIDE = QColor("#1F7F69")
FACE = QColor("#22313A")
CHEEK = QColor(255, 150, 170, 170)
PAPER_LINE = QColor("#C9D4DA")

W, H = 140.0, 160.0  # 그림을 그리는 기준 좌표계


def paint_mascot(p: QPainter, rect: QRectF, state: str = IDLE, t: float = 0.0, progress: float = 0.0, blink: bool = False) -> None:
    """rect 안에 통이를 그린다. t는 흘러간 시간(초)으로, 움직임에 쓴다."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    scale = min(rect.width() / W, rect.height() / H)
    p.translate(rect.x() + (rect.width() - W * scale) / 2, rect.y() + (rect.height() - H * scale) / 2)
    p.scale(scale, scale)

    bounce = 0.0
    lift = 0.0  # 서류가 위로 솟는 정도
    if state == HOVER:
        bounce = -4 * abs(math.sin(t * 6))
        lift = 12
    elif state == WORKING:
        lift = 3 + 3 * math.sin(t * 9)
    elif state == DONE:
        bounce = -6 * abs(math.sin(t * 5)) * max(0.0, 1 - t / 1.6)
        lift = 6

    # 그림자
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 38))
    shadow_w = 40 + bounce * 0.8
    p.drawEllipse(QPointF(70, 149), shadow_w, 6.5)

    p.translate(0, bounce)

    # 통 안쪽(입구)
    p.setBrush(INSIDE)
    p.drawEllipse(QPointF(70, 64), 42, 12)

    # 서류 두 장
    for angle, dx, shade in ((-9, -9, QColor("#F4F7F8")), (7, 9, QColor("#FFFFFF"))):
        p.save()
        p.translate(70 + dx, 66 - lift)
        p.rotate(angle)
        p.setBrush(shade)
        p.setPen(QPen(QColor("#D5DEE3"), 1))
        p.drawRoundedRect(QRectF(-21, -44, 42, 62), 4, 4)
        p.setPen(QPen(PAPER_LINE, 2, Qt.SolidLine, Qt.RoundCap))
        for i, width in enumerate((24, 28, 18)):
            p.drawLine(QPointF(-14, -34 + i * 8), QPointF(-14 + width, -34 + i * 8))
        p.restore()

    # 몸통(앞면): 입구 아래쪽 호 → 옆선 → 바닥 호
    body = QPainterPath()
    body.moveTo(28, 64)
    body.arcTo(QRectF(28, 52, 84, 24), 180, 180)
    body.lineTo(112, 132)
    body.arcTo(QRectF(28, 120, 84, 24), 0, -180)
    body.closeSubpath()
    grad = QLinearGradient(28, 0, 112, 0)
    grad.setColorAt(0.0, BODY_LIGHT)
    grad.setColorAt(0.55, BODY)
    grad.setColorAt(1.0, BODY_DARK)
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawPath(body)

    # 입구 테두리
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 150), 2.2))
    p.drawArc(QRectF(28, 52, 84, 24), 180 * 16, 180 * 16)

    # 진행 막대(일하는 중)
    if state == WORKING:
        track = QRectF(42, 124, 56, 7)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 90))
        p.drawRoundedRect(track, 3.5, 3.5)
        p.setBrush(QColor("#FFFFFF"))
        filled = QRectF(track.x(), track.y(), max(7.0, track.width() * min(1.0, max(0.0, progress))), track.height())
        p.drawRoundedRect(filled, 3.5, 3.5)

    # 볼
    p.setPen(Qt.NoPen)
    p.setBrush(CHEEK)
    p.drawEllipse(QPointF(46, 106), 6.5, 4.2)
    p.drawEllipse(QPointF(94, 106), 6.5, 4.2)

    # 눈
    eye_pen = QPen(FACE, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    left, right, eye_y = 56.0, 84.0, 96.0
    if state == DONE:
        p.setPen(eye_pen)
        p.setBrush(Qt.NoBrush)
        for x in (left, right):
            p.drawArc(QRectF(x - 5, eye_y - 4, 10, 10), 20 * 16, 140 * 16)
    elif state == WORKING:
        p.setPen(eye_pen)
        p.drawPolyline([QPointF(left - 4, eye_y - 4), QPointF(left + 3, eye_y), QPointF(left - 4, eye_y + 4)])
        p.drawPolyline([QPointF(right + 4, eye_y - 4), QPointF(right - 3, eye_y), QPointF(right + 4, eye_y + 4)])
    elif blink and state == IDLE:
        p.setPen(eye_pen)
        for x in (left, right):
            p.drawLine(QPointF(x - 4, eye_y), QPointF(x + 4, eye_y))
    else:
        radius = 6.0 if state == HOVER else 4.6
        p.setPen(Qt.NoPen)
        p.setBrush(FACE)
        for x in (left, right):
            p.drawEllipse(QPointF(x, eye_y), radius, radius)
        p.setBrush(QColor("#FFFFFF"))
        for x in (left, right):
            p.drawEllipse(QPointF(x + radius * 0.35, eye_y - radius * 0.35), radius * 0.32, radius * 0.32)

    # 입
    p.setPen(QPen(FACE, 2.6, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    if state == HOVER:
        p.setBrush(QColor("#7A2F3A"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(70, 108), 5, 6)
    elif state == DONE:
        p.setBrush(QColor("#7A2F3A"))
        p.setPen(Qt.NoPen)
        smile = QPainterPath()
        smile.moveTo(62, 104)
        smile.quadTo(70, 118, 78, 104)
        smile.closeSubpath()
        p.drawPath(smile)
    elif state == SAD:
        p.drawArc(QRectF(63, 106, 14, 10), 30 * 16, 120 * 16)
    elif state == WORKING:
        p.drawLine(QPointF(66, 108), QPointF(74, 108))
    else:
        p.drawArc(QRectF(63, 99, 14, 10), 210 * 16, 120 * 16)

    # 땀방울(곤란할 때)
    if state == SAD:
        drop = QPainterPath()
        drop.moveTo(101, 80)
        drop.quadTo(106, 89, 101, 91)
        drop.quadTo(96, 89, 101, 80)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#8AD4FF"))
        p.drawPath(drop)

    # 반짝이(다 했을 때)
    if state == DONE:
        fade = max(0.0, 1 - t / 2.2)
        p.setPen(Qt.NoPen)
        for i, (x, y, size) in enumerate(((22, 50, 7), (118, 44, 9), (126, 92, 6), (14, 96, 5))):
            pulse = 0.6 + 0.4 * math.sin(t * 7 + i * 1.7)
            p.setBrush(QColor(255, 205, 60, int(255 * fade)))
            _star(p, x, y - 6 * t, size * pulse)

    p.restore()


def _star(p: QPainter, cx: float, cy: float, r: float) -> None:
    path = QPainterPath()
    for i in range(8):
        angle = math.pi / 4 * i - math.pi / 2
        radius = r if i % 2 == 0 else r * 0.38
        point = QPointF(cx + radius * math.cos(angle), cy + radius * math.sin(angle))
        path.lineTo(point) if i else path.moveTo(point)
    path.closeSubpath()
    p.drawPath(path)


def mascot_pixmap(size: int, state: str = IDLE) -> QPixmap:
    """아이콘·안내 화면에 쓸 통이 그림."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    paint_mascot(painter, QRectF(0, 0, size, size), state, t=0.4)
    painter.end()
    return pixmap


class Mascot(QWidget):
    """떠 있는 통이 창. 끌어다 놓기·클릭·오른쪽 클릭을 알린다."""

    dropped = Signal(list)  # 놓인 파일 경로(str) 목록
    clicked = Signal()
    menu_requested = Signal(QPoint)
    moved = Signal()
    hover_changed = Signal(bool)  # 마우스가 올라왔다(True) / 떠났거나 누르기 시작했다(False)

    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setFixedSize(150, 170)
        self.setCursor(Qt.OpenHandCursor)
        self.setAccessibleName("문서도우미 통이")

        self._state = IDLE
        self._state_since = time.monotonic()
        self._progress = 0.0
        self._blink = False
        self._press_pos: QPoint | None = None
        self._dragging = False

        self._anim = QTimer(self, interval=33, timeout=self._tick)  # 움직이는 상태에서만 돈다
        self._blink_timer = QTimer(self, interval=3800, timeout=self._start_blink)  # 보일 때만 돈다
        self._revert = QTimer(self, singleShot=True, timeout=lambda: self.set_state(IDLE))

    # ------------------------------------------------------------ 상태

    @property
    def state(self) -> str:
        return self._state

    def set_state(self, state: str, revert_after_ms: int = 0) -> None:
        self._state = state
        self._state_since = time.monotonic()
        self._revert.stop()
        if state in (HOVER, WORKING, DONE):
            self._anim.start()
        else:
            self._anim.stop()
        if revert_after_ms:
            self._revert.start(revert_after_ms)
        self.update()

    def set_progress(self, fraction: float) -> None:
        self._progress = fraction
        self.update()

    def _tick(self) -> None:
        self.update()

    def _start_blink(self) -> None:
        if self._state == IDLE:
            self._blink = True
            self.update()
            QTimer.singleShot(140, self._end_blink)

    def _end_blink(self) -> None:
        self._blink = False
        self.update()

    def showEvent(self, event) -> None:
        self._blink_timer.start()
        if self._state in (HOVER, WORKING, DONE):
            self._anim.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._blink_timer.stop()
        self._anim.stop()
        self.hover_changed.emit(False)
        super().hideEvent(event)

    def enterEvent(self, event) -> None:
        self.hover_changed.emit(True)

    def leaveEvent(self, event) -> None:
        self.hover_changed.emit(False)

    # ------------------------------------------------------------ 그리기

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # 완전히 투명한 곳은 마우스·끌어다 놓기가 통과해 버리므로, 거의 안 보이는 바탕을 깐다.
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 1))
        p.drawRoundedRect(self.rect(), 24, 24)
        if self._state == HOVER:
            p.setBrush(QColor(47, 169, 140, 36))
            p.setPen(QPen(QColor(47, 169, 140, 220), 2.4, Qt.DashLine))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(3, 3, -3, -3), 24, 24)
        t = time.monotonic() - self._state_since
        paint_mascot(p, QRectF(5, 5, self.width() - 10, self.height() - 10), self._state, t, self._progress, self._blink)

    # ------------------------------------------------------------ 끌어다 놓기

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.hover_changed.emit(False)
            if self._state != WORKING:
                self.set_state(HOVER)
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        event.setDropAction(Qt.CopyAction)
        event.accept()

    def dragLeaveEvent(self, event) -> None:
        if self._state == HOVER:
            self.set_state(IDLE)

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        event.setDropAction(Qt.CopyAction)
        event.accept()
        if self._state == HOVER:
            self.set_state(IDLE)
        if paths:
            # 놓는 동작이 끝나야 탐색기가 풀려나므로, 파일을 살펴보는 일은 그 뒤로 미룬다.
            QTimer.singleShot(0, lambda: self.dropped.emit(paths))

    # ------------------------------------------------------------ 마우스

    def mousePressEvent(self, event) -> None:
        self.hover_changed.emit(False)
        if event.button() == Qt.LeftButton:
            self._press_pos = event.globalPosition().toPoint()
            self._window_start = self.pos()
            self._dragging = False

    def mouseMoveEvent(self, event) -> None:
        if self._press_pos is None or not (event.buttons() & Qt.LeftButton):
            return
        delta = event.globalPosition().toPoint() - self._press_pos
        if not self._dragging and delta.manhattanLength() > 6:
            self._dragging = True
            self.setCursor(Qt.ClosedHandCursor)
        if self._dragging:
            self.move(self._window_start + delta)
            self.moved.emit()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._press_pos is not None:
            was_dragging = self._dragging
            self._press_pos = None
            self._dragging = False
            self.setCursor(Qt.OpenHandCursor)
            if not was_dragging:
                self.clicked.emit()

    def contextMenuEvent(self, event) -> None:
        self.menu_requested.emit(event.globalPos())

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)
