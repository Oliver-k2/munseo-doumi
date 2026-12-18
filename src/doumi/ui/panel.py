"""통이 옆에 뜨는 말풍선 창: 할 수 있는 일 → 진행 상황 → 결과를 차례로 보여 준다."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QRect, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDrag, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.actions import Action, Result
from ..core.files import Drop, human_size
from . import theme
from .hint import HintBubble
from .mascot import IDLE, SAD, paint_mascot

ICON_SIZE = 52  # 할 일 아이콘 한 칸
ICON_GAP = 6
MAX_COLUMNS = 6  # 한 줄에 놓는 아이콘 수
INFO_WIDTH = 348  # 진행·결과·안내 화면의 창 폭
TITLE_MAX = 300  # 할 일 화면에서 제목이 차지할 수 있는 최대 폭

SUPPORTED_HINT = "이미지(JPG·PNG·HEIC 등), PDF, 한글(HWP·HWPX), 파워포인트, 워드, 엑셀"


class ActionIcon(QAbstractButton):
    """할 수 있는 일 하나. 그림만 보이고, 설명은 마우스를 올리면 풍선으로 뜬다."""

    hovered = Signal(object)  # 자기 자신
    unhovered = Signal()

    def __init__(self, action: Action, parent=None) -> None:
        super().__init__(parent)
        self.action = action
        self.setFixedSize(ICON_SIZE, ICON_SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"{action.title}, {action.subtitle}")

    def enterEvent(self, event) -> None:
        self.update()
        self.hovered.emit(self)

    def leaveEvent(self, event) -> None:
        self.update()
        self.unhovered.emit()

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        if event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):  # 키보드로 옮겨 다닐 때도 설명을 보여 준다
            self.hovered.emit(self)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.unhovered.emit()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() or self.isDown()
        box = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        p.setBrush(theme.TINT if hot else QColor("#F7F9FA"))
        border = theme.ACCENT if (hot or self.hasFocus()) else theme.LINE
        p.setPen(QPen(border, 2 if self.hasFocus() else 1.2))
        p.drawRoundedRect(box, 13, 13)

        p.setPen(theme.INK)
        p.setFont(theme.emoji_font(19))
        lift = 5 if self.action.badge else 0
        p.drawText(QRect(0, -lift, self.width(), self.height()), Qt.AlignCenter, self.action.icon)

        if self.action.badge:
            badge_font = theme.font(6.5, bold=True)
            p.setFont(badge_font)
            text_w = QFontMetrics(badge_font).horizontalAdvance(self.action.badge)
            pill = QRectF((self.width() - text_w - 10) / 2, self.height() - 19, text_w + 10, 13)
            p.setPen(Qt.NoPen)
            p.setBrush(theme.ACCENT_DARK)
            p.drawRoundedRect(pill, 6.5, 6.5)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(pill, Qt.AlignCenter, self.action.badge)


class MascotPicture(QWidget):
    """안내 화면에 넣는 작은 통이 그림(확대해도 또렷하도록 직접 그린다)."""

    def __init__(self, mood: str, size: int = 56, parent=None) -> None:
        super().__init__(parent)
        self._mood = mood
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        paint_mascot(painter, QRectF(self.rect()), self._mood, t=0.4)


class FileChip(QLabel):
    """결과 파일 이름표. 클릭하면 열리고, 끌어서 메신저·메일·업로드 창에 바로 놓을 수 있다."""

    def __init__(self, paths: list[Path], text: str, parent=None) -> None:
        super().__init__(text, parent)
        self._paths = paths
        self._press: QPoint | None = None
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("클릭하면 열려요 · 끌어서 다른 프로그램에 놓을 수 있어요")
        self.setStyleSheet(
            f"background:{theme.TINT.name()}; border:1px solid {theme.ACCENT.name()}; border-radius:10px;"
            f" padding:8px 10px; font-size:9.5pt; color:{theme.ACCENT_DARK.name()}; font-weight:700;"
        )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._press = event.position().toPoint()

    def mouseMoveEvent(self, event) -> None:
        if self._press is None or (event.position().toPoint() - self._press).manhattanLength() < 8:
            return
        self._press = None
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(p)) for p in self._paths if p.exists()])
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)

    def mouseReleaseEvent(self, event) -> None:
        if self._press is not None and event.button() == Qt.LeftButton:
            self._press = None
            open_path(self._paths[0] if len(self._paths) == 1 else self._paths[0].parent)


def open_path(path: Path) -> None:
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # noqa: S606 — 사용자가 방금 만든 결과 파일을 여는 것
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
    except OSError:
        pass


def reveal_in_folder(path: Path) -> None:
    """탐색기에서 해당 파일을 선택한 상태로 폴더를 연다."""
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{path}"])
        else:
            open_path(path.parent)
    except OSError:
        pass


def _clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()  # 곧바로 숨겨야 이전 내용이 겹쳐 보이지 않는다
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout():
            _clear(item.layout())


class Panel(QWidget):
    action_chosen = Signal(object)  # Action
    cancel_requested = Signal()
    continue_requested = Signal(list)  # 결과 파일로 이어서 작업
    closed = Signal()

    def __init__(self, hint: HintBubble | None = None) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(theme.STYLE)
        self.setFont(theme.font(9.5))
        self._anchor = QRect()
        self.hint = hint or HintBubble()  # 아이콘에 마우스를 올렸을 때 뜨는 설명
        self.setFixedWidth(INFO_WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 16)
        self.card = QFrame(objectName="card")
        shadow = QGraphicsDropShadowEffect(self.card, blurRadius=24, offset=QPoint(0, 4))
        shadow.setColor(QColor(20, 40, 50, 70))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(14, 10, 10, 14)
        card_layout.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.title = QLabel(objectName="title")
        self.title.setWordWrap(True)
        head.addWidget(self.title, 1)
        self.close_button = QPushButton("✕", objectName="closeButton")
        self.close_button.setFixedSize(26, 26)
        self.close_button.setAccessibleName("닫기")
        self.close_button.setToolTip("닫기 (Esc)")
        self.close_button.clicked.connect(self.dismiss)
        head.addWidget(self.close_button, 0, Qt.AlignTop)
        card_layout.addLayout(head)

        self.sub = QLabel(objectName="sub")
        self.sub.setWordWrap(True)
        card_layout.addWidget(self.sub)

        self.stack = QStackedWidget()
        card_layout.addWidget(self.stack)

        # 1) 할 수 있는 일
        self.page_actions = QWidget()
        self.grid = QGridLayout(self.page_actions)
        self.grid.setContentsMargins(0, 2, 4, 0)
        self.grid.setSpacing(ICON_GAP)
        self.grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.stack.addWidget(self.page_actions)

        # 2) 진행 중
        self.page_progress = QWidget()
        progress_layout = QVBoxLayout(self.page_progress)
        progress_layout.setContentsMargins(0, 6, 4, 0)
        progress_layout.setSpacing(10)
        self.bar = QProgressBar(textVisible=False, maximum=1000)
        self.bar.setFixedHeight(10)
        progress_layout.addWidget(self.bar)
        self.status = QLabel(objectName="sub")
        progress_layout.addWidget(self.status)
        self.cancel_button = QPushButton("그만하기")
        self.cancel_button.clicked.connect(self._on_cancel)
        progress_layout.addWidget(self.cancel_button, 0, Qt.AlignRight)
        self.stack.addWidget(self.page_progress)

        # 3) 결과 / 안내 (내용을 그때그때 채운다)
        self.page_info = QWidget()
        self.info_layout = QVBoxLayout(self.page_info)
        self.info_layout.setContentsMargins(0, 4, 4, 0)
        self.info_layout.setSpacing(10)
        self.stack.addWidget(self.page_info)

    # ------------------------------------------------------------ 화면 전환

    def show_actions(self, drop: Drop, actions: list[Action]) -> None:
        """아이콘만 한 줄로 보여 준다. 무슨 일인지는 아이콘에 마우스를 올리면 나온다."""
        total = sum(p.stat().st_size for p in drop.files if p.exists())
        title = f"{drop.summary()} · {human_size(total)}"
        self.title.setText(title)
        names = [p.name for p in drop.files[:8]]
        self.title.setToolTip("\n".join(names) + (f"\n… 외 {len(drop.files) - 8}개" if len(drop.files) > 8 else ""))
        self.sub.setText(f"도울 수 없는 파일 {len(drop.skipped)}개는 뺐어요." if drop.skipped else "")
        _clear(self.grid)
        first = None
        for i, action in enumerate(actions):
            icon = ActionIcon(action)
            icon.clicked.connect(lambda _=False, a=action: self.action_chosen.emit(a))
            icon.hovered.connect(self._show_hint)
            icon.unhovered.connect(self.hint.cancel)
            self.grid.addWidget(icon, i // MAX_COLUMNS, i % MAX_COLUMNS)
            first = first or icon
        columns = max(1, min(len(actions), MAX_COLUMNS))
        icons_width = columns * ICON_SIZE + (columns - 1) * ICON_GAP + self.grid.contentsMargins().right()
        title_width = QFontMetrics(theme.font(11, bold=True)).horizontalAdvance(title) + 12
        head_width = min(title_width, TITLE_MAX) + 8 + self.close_button.width()
        self._show_page(self.page_actions, self._window_width(max(icons_width, head_width)))
        if first:
            first.setFocus()

    def _window_width(self, content: int) -> int:
        """안쪽 내용 폭에 카드·그림자 여백을 더한 창 폭."""
        card = self.card.layout().contentsMargins()
        outer = self.layout().contentsMargins()
        return content + card.left() + card.right() + outer.left() + outer.right()

    def _show_hint(self, icon: ActionIcon) -> None:
        if not self.isVisible() or self.stack.currentWidget() is not self.page_actions:
            return
        # 제목을 가리지 않도록, 아이콘과 같은 세로줄에서 창 바로 위에 띄운다.
        at = icon.mapToGlobal(QPoint(0, 0))
        top = self.card.mapToGlobal(QPoint(0, 0)).y() + 2
        anchor = QRect(at.x(), top, icon.width(), at.y() + icon.height() - top)
        self.hint.show_for(anchor, icon.action.title, icon.action.subtitle)

    def show_progress(self, action: Action) -> None:
        self.title.setText(f"{action.icon}  {action.title}")
        self.sub.setText("잠시만 기다려 주세요.")
        self.bar.setValue(0)
        self.status.setText("준비하는 중")
        self.cancel_button.setEnabled(True)
        self.cancel_button.setText("그만하기")
        self._show_page(self.page_progress)

    def set_progress(self, fraction: float, text: str) -> None:
        self.bar.setValue(int(fraction * 1000))
        if text:
            self.status.setText(QFontMetrics(self.status.font()).elidedText(text, Qt.ElideMiddle, INFO_WIDTH - 70))

    def _on_cancel(self) -> None:
        self.cancel_button.setEnabled(False)
        self.cancel_button.setText("멈추는 중…")
        self.cancel_requested.emit()

    def show_result(self, result: Result) -> None:
        mark = "" if not result.outputs else ("⚠️  " if result.warning else "✅  ")
        self.title.setText(mark + result.message)
        self.sub.setText(result.detail)
        _clear(self.info_layout)
        outputs = result.outputs
        if result.warning:
            warn = QLabel(result.warning, objectName="warn")
            warn.setWordWrap(True)
            self.info_layout.addWidget(warn)
        if outputs:
            if len(outputs) == 1:
                label = outputs[0].name
            else:
                label = f"{outputs[0].name} 외 {len(outputs) - 1}개"
            chip_text = QFontMetrics(theme.font(9.5, True)).elidedText(f"📎 {label}", Qt.ElideMiddle, INFO_WIDTH - 96)
            self.info_layout.addWidget(FileChip(outputs, chip_text))

            buttons = QHBoxLayout()
            buttons.setSpacing(8)
            folder = QPushButton("폴더 열기", objectName="primary")
            folder.clicked.connect(lambda: reveal_in_folder(outputs[0]))
            buttons.addWidget(folder)
            if len(outputs) == 1:
                opener = QPushButton("파일 열기")
                opener.clicked.connect(lambda: open_path(outputs[0]))
                buttons.addWidget(opener)
            more = QPushButton("이어서 하기")
            more.setToolTip("방금 만든 파일로 다른 일을 이어서 해요 (예: 용량 줄이기)")
            more.clicked.connect(lambda: self.continue_requested.emit([str(p) for p in outputs]))
            buttons.addWidget(more)
            buttons.addStretch(1)
            self.info_layout.addLayout(buttons)
            folder.setFocus()
        self._show_page(self.page_info)

    def show_message(self, title: str, text: str, mood: str = IDLE, button: str = "", on_button=None) -> None:
        """안내·오류처럼 글만 보여 줄 때."""
        self.title.setText(title)
        self.sub.setText("")
        _clear(self.info_layout)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(MascotPicture(mood), 0, Qt.AlignTop)
        body = QLabel(text)
        body.setWordWrap(True)
        body.setStyleSheet("font-size: 9.5pt;")
        row.addWidget(body, 1)
        self.info_layout.addLayout(row)
        if button:
            action_button = QPushButton(button, objectName="primary")
            if on_button:
                action_button.clicked.connect(on_button)
            self.info_layout.addWidget(action_button, 0, Qt.AlignRight)
            action_button.setFocus()
        self._show_page(self.page_info)

    def show_error(self, text: str) -> None:
        self.show_message("앗, 못 했어요", text, SAD)

    def show_nothing_supported(self, drop: Drop) -> None:
        self.show_message(
            "도울 수 있는 파일이 없어요",
            f"제가 다룰 수 있는 파일은 이런 것들이에요.\n{SUPPORTED_HINT}",
            SAD,
        )

    # ------------------------------------------------------------ 위치·표시

    def _show_page(self, page: QWidget, width: int = INFO_WIDTH) -> None:
        self.hint.cancel()
        if page is not self.page_actions:
            self.title.setToolTip("")
        self.sub.setVisible(bool(self.sub.text()))
        self.stack.setCurrentWidget(page)
        # 보이지 않는 쪽의 크기가 창 크기에 영향을 주지 않도록 한다.
        for i in range(self.stack.count()):
            widget = self.stack.widget(i)
            policy = widget.sizePolicy()
            ignored = widget is not page
            policy.setVerticalPolicy(policy.Policy.Ignored if ignored else policy.Policy.Preferred)
            policy.setHorizontalPolicy(policy.Policy.Ignored if ignored else policy.Policy.Preferred)
            widget.setSizePolicy(policy)
        self._fit(width)
        self.reposition()
        self.show()
        self.raise_()
        self.activateWindow()

    def _fit(self, width: int) -> None:
        """창 폭을 정하고, 내용에 맞춰 높이를 다시 잡는다(안쪽 레이아웃부터 차례로 새로 계산시킨다)."""
        self.setFixedWidth(width)
        for widget in (self.stack.currentWidget(), self.stack, self.card, self):
            widget.layout().invalidate()
            widget.layout().activate()
            widget.updateGeometry()
        layout = self.layout()
        if layout.hasHeightForWidth():
            height = layout.totalHeightForWidth(width)
        else:
            height = layout.totalSizeHint().height()
        self.setFixedHeight(height)

    def set_anchor(self, rect: QRect) -> None:
        """말풍선이 붙을 기준(통이 창의 화면상 위치)."""
        self._anchor = QRect(rect)
        if self.isVisible():
            self.reposition()

    def reposition(self) -> None:
        if self._anchor.isNull():
            return
        screen = QGuiApplication.screenAt(self._anchor.center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        size = self.size()
        x = self._anchor.center().x() - size.width() // 2
        y = self._anchor.top() - size.height() + 8
        if y < area.top():  # 위에 자리가 없으면 옆이나 아래로
            y = self._anchor.bottom() - 8
            if y + size.height() > area.bottom():
                y = max(area.top(), area.bottom() - size.height())
                x = self._anchor.left() - size.width() + 8
                if x < area.left():
                    x = self._anchor.right() - 8
        x = max(area.left(), min(x, area.right() - size.width()))
        y = max(area.top(), min(y, area.bottom() - size.height()))
        self.move(x, y)

    def dismiss(self) -> None:
        self.hide()
        self.closed.emit()

    def hideEvent(self, event) -> None:
        self.hint.cancel()
        super().hideEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and self.close_button.isEnabled():
            self.dismiss()
        else:
            super().keyPressEvent(event)

    def set_closable(self, closable: bool) -> None:
        self.close_button.setEnabled(closable)
        self.close_button.setVisible(closable)
