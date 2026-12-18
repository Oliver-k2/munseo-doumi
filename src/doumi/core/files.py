"""끌어다 놓은 파일을 종류별로 나누고, 결과 파일 이름을 정한다."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

IMAGE_EXT = {".jpg", ".jpeg", ".jfif", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif"}
PDF_EXT = {".pdf"}
HWP_EXT = {".hwp", ".hwpx"}
PPT_EXT = {".ppt", ".pptx", ".pps", ".ppsx"}
WORD_EXT = {".doc", ".docx", ".rtf"}
EXCEL_EXT = {".xls", ".xlsx"}
OFFICE_EXT = HWP_EXT | PPT_EXT | WORD_EXT | EXCEL_EXT

IMAGE, PDF, OFFICE = "image", "pdf", "office"


def kind_of(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        return IMAGE
    if ext in PDF_EXT:
        return PDF
    if ext in OFFICE_EXT:
        return OFFICE
    return None


def natural_key(path: Path | str):
    """'2.png'가 '10.png'보다 앞에 오도록 숫자를 숫자로 비교한다."""
    name = path.name if isinstance(path, Path) else str(path)
    return [(0, int(tok), "") if tok.isdigit() else (1, 0, tok.casefold()) for tok in re.split(r"(\d+)", name) if tok]


@dataclass
class Drop:
    """한 번에 끌어다 놓은 것들."""

    files: list[Path] = field(default_factory=list)  # 도울 수 있는 파일 (이름순, 폴더는 하위까지 펼침)
    skipped: list[Path] = field(default_factory=list)  # 지원하지 않는 파일
    roots: list[Path] = field(default_factory=list)  # 사용자가 실제로 놓은 항목(파일·폴더)

    def of(self, kind: str) -> list[Path]:
        return [p for p in self.files if kind_of(p) == kind]

    @property
    def images(self) -> list[Path]:
        return self.of(IMAGE)

    @property
    def pdfs(self) -> list[Path]:
        return self.of(PDF)

    @property
    def offices(self) -> list[Path]:
        return self.of(OFFICE)

    @property
    def kinds(self) -> set[str]:
        return {k for k in map(kind_of, self.files) if k}

    def summary(self) -> str:
        parts = []
        for label, items in (("이미지", self.images), ("PDF", self.pdfs), ("문서", self.offices)):
            if items:
                parts.append(f"{label} {len(items)}개")
        return " · ".join(parts) if parts else "도울 수 있는 파일이 없어요"


def _is_hidden(path: Path) -> bool:
    # 오피스 임시 파일(~$문서.docx)이나 숨김 파일은 건너뛴다.
    return path.name.startswith(("~$", "."))


def collect(paths: list[Path | str]) -> Drop:
    """파일·폴더 목록을 펼쳐서 Drop으로 만든다. 폴더는 하위 폴더까지 이름순으로 훑는다."""
    drop = Drop()
    seen: set[Path] = set()

    def add(p: Path) -> None:
        key = p.resolve()
        if key in seen or _is_hidden(p):
            return
        seen.add(key)
        (drop.files if kind_of(p) else drop.skipped).append(p)

    def walk(folder: Path) -> None:
        try:
            entries = sorted(folder.iterdir(), key=natural_key)
        except OSError:
            return
        for entry in (e for e in entries if e.is_file()):
            add(entry)
        for entry in (e for e in entries if e.is_dir() and not _is_hidden(e)):
            walk(entry)

    # 탐색기에서 여러 개를 끌면 넘어오는 순서가 들쭉날쭉하므로, 이름순으로 맞춰 예측 가능하게 한다.
    for p in sorted((Path(raw) for raw in paths), key=natural_key):
        if not p.exists():
            continue
        drop.roots.append(p)
        if p.is_dir():
            walk(p)
        else:
            add(p)
    return drop


def unique_path(path: Path) -> Path:
    """이미 있는 파일을 덮어쓰지 않도록 '이름 (2).pdf' 식으로 비켜 준다."""
    if not path.exists():
        return path
    n = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def output_dir_for(source: Path, fixed_dir: Path | None) -> Path:
    """결과를 둘 폴더. 따로 정해 두지 않았으면 원본 옆에 둔다."""
    if fixed_dir:
        fixed_dir.mkdir(parents=True, exist_ok=True)
        return fixed_dir
    return source.parent


def human_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes}B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.0f}KB"
    return f"{num_bytes / (1024 * 1024):.1f}MB"
