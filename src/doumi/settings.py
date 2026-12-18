"""사용자 설정을 JSON 파일 하나로 저장한다(%APPDATA%\\문서도우미\\settings.json)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from .core.context import Options


def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "문서도우미"


@dataclass
class Settings:
    target_mb: float = 10.0
    image_dpi: int = 150
    page_fit: str = "a4"
    output_dir: str = ""  # 비어 있으면 원본 파일 옆
    always_on_top: bool = True
    pos_x: int = -1
    pos_y: int = -1
    welcomed: bool = False

    def options(self) -> Options:
        return Options(
            target_mb=self.target_mb,
            image_dpi=self.image_dpi,
            page_fit=self.page_fit,
            output_dir=Path(self.output_dir) if self.output_dir else None,
        )

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or config_dir() / "settings.json"
        settings = cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return settings
        for key, default in asdict(settings).items():
            value = data.get(key, default)
            if isinstance(value, type(default)) or (isinstance(default, float) and isinstance(value, int)):
                setattr(settings, key, type(default)(value))
        settings.target_mb = min(max(settings.target_mb, 0.1), 2000.0)
        settings.image_dpi = min(max(settings.image_dpi, 50), 600)
        if settings.page_fit not in ("a4", "original"):
            settings.page_fit = "a4"
        return settings

    def save(self, path: Path | None = None) -> None:
        path = path or config_dir() / "settings.json"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass  # 설정을 못 써도 프로그램은 계속 쓸 수 있어야 한다
