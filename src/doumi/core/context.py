"""작업 한 번에 필요한 설정·진행 보고·취소 신호를 묶어서 넘긴다."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


class Cancelled(Exception):
    """사용자가 작업을 취소했다."""


class UserError(Exception):
    """사용자에게 그대로 보여 줄 수 있는, 쉬운 말로 쓴 오류."""


@dataclass
class Options:
    target_mb: float = 10.0  # 용량 줄이기 목표 ("이 크기 미만으로")
    image_dpi: int = 150  # PDF → 이미지 해상도
    page_fit: str = "a4"  # 이미지 → PDF 용지: "a4"(A4에 맞춤) | "original"(이미지 크기 그대로)
    output_dir: Path | None = None  # None이면 원본 파일 옆에 저장

    @property
    def target_bytes(self) -> int:
        # "미만"이 확실하도록 살짝 여유를 둔다.
        return int(self.target_mb * 1024 * 1024 * 0.985)


class Context:
    def __init__(
        self,
        options: Options | None = None,
        on_progress: Callable[[float, str], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> None:
        self.options = options or Options()
        self._on_progress = on_progress
        self._is_cancelled = is_cancelled

    def progress(self, fraction: float, text: str = "") -> None:
        """fraction은 0~1. 취소 요청이 있으면 여기서 멈춘다."""
        self.check()
        if self._on_progress:
            self._on_progress(max(0.0, min(1.0, fraction)), text)

    def check(self) -> None:
        if self._is_cancelled and self._is_cancelled():
            raise Cancelled()

    def sub(self, start: float, end: float) -> "Context":
        """전체 진행률의 일부 구간만 맡는 하위 컨텍스트."""
        span = end - start
        return Context(
            self.options,
            lambda f, t: self.progress(start + span * f, t),
            self._is_cancelled,
        )
