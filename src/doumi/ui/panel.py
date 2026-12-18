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
from .mascot import DONE, IDLE, SAD, paint_mascot

PANEL_WIDTH = 456  # 카드 3장이 한 줄에 들어가는 폭

SUPPORTED_HINT = "이미지(JPG·PNG·HEIC 등), PDF, 한글(HWP·HWPX), 파워포인트, 워드, 엑셀"


class ActionCard(QAbstractButton):
    """할 수 있는 일 하나. 그림 + 제목 + 한 줄 설명."""

    def __init__(self, action: Action, parent=None) -> None:
        super().__init__(parent)
        self.action = action
        self.setFixedSize(124, 112)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"{action.title}, {action.subtitle}")
        self.setToolTip(f"{action.title} — {action.subtitle}")

    def enterEvent(self, event) -> None:
        self.update()

    def leaveEvent(self, event) -> None:
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() or self.isDown()
        box = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        p.setBrush(theme.TINT if hot else QColor("#F7F9FA"))
        border = theme.ACCENT if (hot or self.hasFocus()) else theme.LINE
        p.setPen(QPen(border, 2 if self.hasFocus() else 1.2))
        p.drawRoundedRect(box, 14, 14)

        p.setPen(theme.INK)
        p.setFont(theme.emoji_font(21))
        p.drawText(QRect(0, 10, self.width(), 40), Qt.AlignHCenter | Qt.AlignVCenter, self.action.icon)

        p.setFont(theme.font(9.5, bold=True))
        p.drawText(QRect(4, 54, self.width() - 8, 22), Qt.AlignHCenter | Qt.AlignVCenter, self.action.title)

        sub_font = theme.font(8)
        p.setFont(sub_font)
        p.setPen(theme.INK_SOFT)
        subtitle = QFontMetrics(sub_font).elidedText(self.action.subtitle, Qt.ElideRight, (self.width() - 12) * 2 - 10)
        p.drawText(QRect(6, 76, self.width() - 12, 30), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, subtitle)


class MascotPicture(QWidget):
    """안내 화면에 넣는 작은 통이 그림(확대해도 또렷하도록 직접 그린다)."""

    def __init__(self, mood: str, size: int = 72, parent=None) -> None:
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

    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(theme.STYLE)
        self.setFont(theme.font(9.5))
        self._anchor = QRect()
        self.setFixedWidth(PANEL_WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 18)
        self.card = QFrame(objectName="card")
        shadow = QGraphicsDropShadowEffect(self.card, blurRadius=28, offset=QPoint(0, 5))
        shadow.setColor(QColor(20, 40, 50, 70))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 12, 12, 16)
        card_layout.setSpacing(8)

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
        self.grid.setContentsMargins(0, 4, 4, 0)
        self.grid.setSpacing(8)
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
        self.title.setText(drop.summary())
        names = [p.name for p in drop.files[:2]]
        sub = ", ".join(names) + (f" 외 {len(drop.files) - 2}개" if len(drop.files) > 2 else "")
        total = sum(p.stat().st_size for p in drop.files if p.exists())
        sub += f"  ·  {human_size(total)}"
        if drop.skipped:
            sub += f"\n도울 수 없는 파일 {len(drop.skipped)}개는 뺐어요."
        self.sub.setText(sub + "\n무엇을 할까요?")
        _clear(self.grid)
        columns = 3 if len(actions) > 2 else max(len(actions), 1)
        first = None
        for i, action in enumerate(actions):
            card = ActionCard(action)
            card.clicked.connect(lambda _=False, a=action: self.action_chosen.emit(a))
            self.grid.addWidget(card, i // columns, i % columns)
            first = first or card
        self._show_page(self.page_actions)
        if first:
            first.setFocus()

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
            self.status.setText(QFontMetrics(self.status.font()).elidedText(text, Qt.ElideMiddle, 320))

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
            chip_text = QFontMetrics(theme.font(9.5, True)).elidedText(f"📎 {label}", Qt.ElideMiddle, 300)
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

    def show_welcome(self, on_pick) -> None:
        self.show_message(
            "안녕하세요, 통이예요!",
            "파일이나 폴더를 저에게 끌어다 놓으면, 그 파일로 할 수 있는 일을 알려 드려요.\n\n"
            "· 이미지 여러 장 → PDF 하나로\n· PDF 용량 줄이기 · 이미지로 바꾸기\n· 한글·PPT·워드·엑셀 → PDF",
            DONE,
            "파일 고르기",
            on_pick,
        )

    def show_nothing_supported(self, drop: Drop) -> None:
        self.show_message(
            "도울 수 있는 파일이 없어요",
            f"제가 다룰 수 있는 파일은 이런 것들이에요.\n{SUPPORTED_HINT}",
            SAD,
        )

    # ------------------------------------------------------------ 위치·표시

    def _show_page(self, page: QWidget) -> None:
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
        self._fit_height()
        self.reposition()
        self.show()
        self.raise_()
        self.activateWindow()

    def _fit_height(self) -> None:
        """내용에 맞춰 창 높이를 다시 잡는다(안쪽 레이아웃부터 차례로 새로 계산시킨다)."""
        for widget in (self.stack.currentWidget(), self.stack, self.card, self):
            widget.layout().invalidate()
            widget.layout().activate()
            widget.updateGeometry()
        layout = self.layout()
        if layout.hasHeightForWidth():
            height = layout.totalHeightForWidth(PANEL_WIDTH)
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

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and self.close_button.isEnabled():
            self.dismiss()
        else:
            super().keyPressEvent(event)

    def set_closable(self, closable: bool) -> None:
        self.close_button.setEnabled(closable)
        self.close_button.setVisible(closable)
