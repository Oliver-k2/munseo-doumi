"""변환 작업을 화면이 멈추지 않도록 별도 스레드에서 돌린다."""

from __future__ import annotations

import logging
import time

from PySide6.QtCore import QThread, Signal

from ..core.actions import Action
from ..core.context import Cancelled, Context, Options, UserError
from ..core.files import Drop


class Worker(QThread):
    progressed = Signal(float, str)
    succeeded = Signal(object)  # core.actions.Result
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, action: Action, drop: Drop, options: Options, parent=None) -> None:
        super().__init__(parent)
        self._action = action
        self._drop = drop
        self._options = options
        self._cancel = False
        self._last_emit = 0.0
        self._last_text = ""

    def cancel(self) -> None:
        self._cancel = True

    def _report(self, fraction: float, text: str) -> None:
        now = time.monotonic()
        text = text or self._last_text
        # 신호가 너무 잦으면 화면이 버벅이므로 간격을 둔다(문구가 바뀔 때는 바로 알린다).
        if text != self._last_text or now - self._last_emit > 0.06 or fraction >= 1.0:
            self._last_emit, self._last_text = now, text
            self.progressed.emit(fraction, text)

    def run(self) -> None:
        ctx = Context(self._options, self._report, lambda: self._cancel)
        try:
            result = self._action.run(self._drop, ctx)
        except Cancelled:
            self.cancelled.emit()
        except UserError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # 예상하지 못한 오류도 프로그램을 죽이지 않고 알려 준다
            logging.exception("작업 중 오류: %s", self._action.id)
            self.failed.emit(f"예상하지 못한 문제가 생겼어요.\n({type(exc).__name__}: {exc})")
        else:
            self.succeeded.emit(result)
