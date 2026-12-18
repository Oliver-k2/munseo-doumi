"""문서도우미 실행부: 통이 창·말풍선·작업 스레드를 엮는다."""

from __future__ import annotations

import json
import logging
import sys

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon

from . import APP_NAME, __version__
from .core.actions import Action, Result, available_actions
from .core.files import Drop, collect
from .settings import Settings, config_dir
from .ui import theme
from .ui.hint import HintBubble
from .ui.mascot import DONE, IDLE, SAD, WORKING, Mascot, mascot_pixmap
from .ui.panel import Panel
from .ui.worker import Worker

SERVER_NAME = "doumi-munseo-helper"

# 통이에게 마우스를 올리면 뜨는 설명: 할 수 있는 일을 번호로 늘어놓는다
HINT_TITLE = "파일을 끌어다 놓으세요"
HINT_TEXT = "\n".join(
    (
        "1. 이미지 여러 장 → PDF 하나로",
        "2. PDF 용량 줄이기",
        "3. PDF → 이미지 · 쪽 나누기 · 글자 뽑기",
        "4. 한글 · PPT · 워드 · 엑셀 → PDF",
    )
)
HINT_FOOT = "클릭: 파일 고르기 · 오른쪽 클릭: 메뉴"


class Controller(QObject):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.worker: Worker | None = None
        self.drop: Drop | None = None

        self.mascot = Mascot()
        self.hint = HintBubble()
        self.panel = Panel(self.hint)

        self.mascot.dropped.connect(self.handle_paths)
        self.mascot.clicked.connect(self.on_mascot_clicked)
        self.mascot.menu_requested.connect(self.show_menu)
        self.mascot.moved.connect(self._on_moved)
        self.mascot.hover_changed.connect(self._on_mascot_hover)
        self.panel.action_chosen.connect(self.start)
        self.panel.cancel_requested.connect(self.cancel)
        self.panel.continue_requested.connect(self.handle_paths)

        self.menu = self._build_menu()
        self.tray = QSystemTrayIcon(QIcon(mascot_pixmap(64)), self)
        self.tray.setToolTip(f"{APP_NAME} — 파일을 통이에게 끌어다 놓으세요")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_tray)
        self.tray.show()

        self._apply_on_top()
        self._place_mascot()
        self.mascot.show()
        self.panel.set_anchor(self.mascot.frameGeometry())

        if not settings.welcomed:  # 처음 켰을 때만, 큰 창 대신 작은 풍선으로 잠깐 인사한다
            settings.welcomed = True
            settings.save()
            QTimer.singleShot(700, self._greet)

    def _greet(self) -> None:
        if self.mascot.isVisible() and not self.panel.isVisible():
            self.hint.show_for(
                self.mascot.frameGeometry(), f"안녕하세요, 통이예요! {HINT_TITLE}", HINT_TEXT, hide_after_ms=8000, foot=HINT_FOOT
            )

    def _on_mascot_hover(self, inside: bool) -> None:
        """통이에게 마우스를 올리면 설명 풍선을 띄운다(할 일 창이 떠 있거나 일하는 중에는 띄우지 않는다)."""
        if inside and not self.panel.isVisible() and not self.busy:
            self.hint.show_for(self.mascot.frameGeometry(), HINT_TITLE, HINT_TEXT, delay_ms=300, foot=HINT_FOOT)
        elif not self.panel.isVisible():
            self.hint.cancel()

    # ------------------------------------------------------------ 메뉴·창

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        menu.setFont(theme.font(9.5))
        for text, slot in (
            ("파일 고르기…", self.pick_files),
            ("폴더 고르기…", self.pick_folder),
            (None, None),
            ("통이 보이기 / 숨기기", self.toggle_mascot),
            ("설정…", self.open_settings),
            (None, None),
            (f"{APP_NAME} 끝내기", self.quit),
        ):
            if text is None:
                menu.addSeparator()
                continue
            action = QAction(text, menu)
            action.triggered.connect(slot)
            menu.addAction(action)
        return menu

    def show_menu(self, pos: QPoint) -> None:
        self.menu.popup(pos)

    def _on_tray(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.mascot.show()
            self.mascot.raise_()

    def toggle_mascot(self) -> None:
        if self.mascot.isVisible():
            self.mascot.hide()
            self.panel.hide()
        else:
            self.mascot.show()
            self.mascot.raise_()

    def _apply_on_top(self) -> None:
        for window in (self.mascot, self.panel):
            visible = window.isVisible()
            window.setWindowFlag(Qt.WindowStaysOnTopHint, self.settings.always_on_top)
            if visible:
                window.show()

    def _place_mascot(self) -> None:
        screens = QGuiApplication.screens()
        saved = QPoint(self.settings.pos_x, self.settings.pos_y)
        size = self.mascot.size()
        on_screen = self.settings.pos_x >= 0 and any(
            s.availableGeometry().intersects(QRect(saved, size)) for s in screens
        )
        if on_screen:
            self.mascot.move(saved)
            return
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.mascot.move(area.right() - size.width() - 40, area.bottom() - size.height() - 30)

    def _on_moved(self) -> None:
        self.panel.set_anchor(self.mascot.frameGeometry())
        self.settings.pos_x, self.settings.pos_y = self.mascot.x(), self.mascot.y()

    def open_settings(self) -> None:
        from .ui.settings_dialog import SettingsDialog  # 설정 창은 열 때 불러온다

        dialog = SettingsDialog(self.settings)
        if dialog.exec():
            self._apply_on_top()

    def quit(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(5000)
        self.settings.save()
        self.tray.hide()
        QApplication.quit()

    # ------------------------------------------------------------ 파일 받기

    def on_mascot_clicked(self) -> None:
        if self.busy:
            self.panel.show()
            self.panel.raise_()
        elif self.panel.isVisible():
            self.panel.dismiss()
        else:
            self.pick_files()

    def pick_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            None,
            "통이에게 맡길 파일 고르기",
            "",
            "도울 수 있는 파일 (*.pdf *.jpg *.jpeg *.png *.bmp *.gif *.tif *.tiff *.webp *.heic *.heif *.jfif "
            "*.hwp *.hwpx *.ppt *.pptx *.pps *.ppsx *.doc *.docx *.rtf *.xls *.xlsx);;모든 파일 (*.*)",
        )
        if paths:
            self.handle_paths(paths)

    def pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(None, "통이에게 맡길 폴더 고르기")
        if folder:
            self.handle_paths([folder])

    @property
    def busy(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    def handle_paths(self, paths: list[str]) -> None:
        self.panel.set_anchor(self.mascot.frameGeometry())
        if self.busy:
            self.mascot.set_state(WORKING)
            self.panel.show()
            self.panel.raise_()
            return
        drop = collect(paths)
        self.drop = drop
        actions = available_actions(drop, self.settings.target_mb)
        if not actions:
            self.mascot.set_state(SAD, revert_after_ms=2500)
            self.panel.show_nothing_supported(drop)
            return
        self.mascot.set_state(IDLE)
        self.panel.show_actions(drop, actions)

    # ------------------------------------------------------------ 작업 실행

    def start(self, action: Action) -> None:
        if self.busy or self.drop is None:
            return
        self.worker = Worker(action, self.drop, self.settings.options(), self)
        self.worker.progressed.connect(self._on_progress)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.finished.connect(self.worker.deleteLater)
        self.panel.set_closable(False)
        self.panel.show_progress(action)
        self.mascot.set_progress(0.0)
        self.mascot.set_state(WORKING)
        self.worker.start()

    def cancel(self) -> None:
        if self.worker:
            self.worker.cancel()

    def _on_progress(self, fraction: float, text: str) -> None:
        self.mascot.set_progress(fraction)
        self.panel.set_progress(fraction, text)

    def _finish(self) -> None:
        self.worker = None
        self.panel.set_closable(True)

    def _on_success(self, result: Result) -> None:
        self._finish()
        self.mascot.set_state(DONE if result.outputs else IDLE, revert_after_ms=2600)
        self.panel.show_result(result)

    def _on_failure(self, message: str) -> None:
        self._finish()
        self.mascot.set_state(SAD, revert_after_ms=3500)
        self.panel.show_error(message)

    def _on_cancelled(self) -> None:
        self._finish()
        self.mascot.set_state(IDLE)
        self.panel.show_message("그만뒀어요", "하던 일을 멈췄어요. 원본 파일은 그대로예요.")


def _send_to_running_instance(paths: list[str]) -> bool:
    """이미 떠 있는 문서도우미가 있으면 파일 목록을 넘기고 True를 돌려준다."""
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(300):
        return False
    socket.write(json.dumps(paths).encode("utf-8"))
    socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    return True


def _setup_logging() -> None:
    """예상하지 못한 오류를 설정 폴더의 log.txt에 남긴다(문제 신고할 때 첨부용)."""
    try:
        config_dir().mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=str(config_dir() / "log.txt"),
            level=logging.WARNING,
            format="%(asctime)s %(levelname)s %(message)s",
            encoding="utf-8",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)
    sys.excepthook = lambda *exc_info: logging.error("처리되지 않은 오류", exc_info=exc_info)


def run_headless(action_id: str, paths: list[str]) -> int:
    """창 없이 한 가지 일만 하고 끝낸다:  문서도우미.exe --do pdf_compress 파일.pdf

    성공하면 0, 실패하면 1을 돌려준다(자세한 이유는 log.txt에 남는다).
    """
    from .core.actions import find_action
    from .core.context import Context, UserError

    settings = Settings.load()
    drop = collect(paths)
    try:
        result = find_action(drop, action_id, settings.target_mb).run(drop, Context(settings.options()))
    except UserError as exc:
        logging.error("--do %s 실패: %s", action_id, exc)
        return 1
    except Exception:
        logging.exception("--do %s 실패", action_id)
        return 1
    if result.warning:
        logging.warning("--do %s: %s", action_id, result.warning)
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    _setup_logging()
    if "--do" in argv[1:]:
        at = argv.index("--do")
        if at + 1 >= len(argv):
            return 2
        return run_headless(argv[at + 1], [a for a in argv[1:at] + argv[at + 2 :] if not a.startswith("--")])
    paths = [a for a in argv[1:] if not a.startswith("--")]

    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    app.setFont(theme.font(9.5))
    app.setWindowIcon(QIcon(mascot_pixmap(256)))

    if _send_to_running_instance(paths):
        return 0

    controller = Controller(Settings.load())

    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer(app)

    def on_connection() -> None:
        socket = server.nextPendingConnection()
        if socket is None:
            return
        socket.waitForReadyRead(500)
        try:
            received = json.loads(bytes(socket.readAll()).decode("utf-8") or "[]")
        except ValueError:
            received = []
        socket.close()
        controller.mascot.show()
        controller.mascot.raise_()
        if isinstance(received, list) and received:
            controller.handle_paths([str(p) for p in received])

    server.newConnection.connect(on_connection)
    server.listen(SERVER_NAME)

    if paths:
        controller.handle_paths(paths)
    return app.exec()
