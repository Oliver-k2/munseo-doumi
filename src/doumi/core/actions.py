"""끌어다 놓은 파일에 따라 "지금 할 수 있는 일" 목록을 만들고 실행한다."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .context import Context, UserError
from .files import IMAGE, OFFICE, PDF, Drop, human_size, kind_of, output_dir_for, unique_path
from .office import OfficeSession


class _Lazy:
    """처음 쓸 때 불러오는 모듈. PDF·이미지 라이브러리가 무거워서, 통이가 그냥 떠 있는 동안에는 올리지 않는다."""

    def __init__(self, load: Callable[[], object]) -> None:
        self._load = load

    def __getattr__(self, attr: str):
        return getattr(self._load(), attr)


def _load_compress():
    from . import compress  # 빌드 도구가 찾을 수 있도록 import 문으로 적는다

    return compress


def _load_pdfops():
    from . import pdfops

    return pdfops


compress = _Lazy(_load_compress)
pdfops = _Lazy(_load_pdfops)


@dataclass
class Result:
    message: str  # 한 줄 결과 ("PDF 하나로 모았어요")
    outputs: list[Path] = field(default_factory=list)
    detail: str = ""  # 덧붙이는 설명 ("사진 12장 · 3.2MB")
    warning: str = ""  # 꼭 알아야 할 주의점


@dataclass(frozen=True)
class Action:
    id: str
    icon: str
    title: str
    subtitle: str
    run: Callable[[Drop, Context], Result]
    badge: str = ""  # 그림만으로 구별하기 어려울 때 아이콘 구석에 붙이는 짧은 글자 ("PNG")


def _out_dir(source: Path, ctx: Context) -> Path:
    return output_dir_for(source, ctx.options.output_dir)


def _bundle_name(drop: Drop) -> tuple[Path, str]:
    """여러 파일을 하나로 묶을 때 쓸 (기준 위치, 파일 이름 줄기). 폴더 하나를 놓았으면 폴더 이름을 쓴다."""
    if len(drop.roots) == 1 and drop.roots[0].is_dir():
        folder = drop.roots[0]
        return folder, folder.name
    first = drop.files[0]
    return first, first.stem if len(drop.files) == 1 else f"{first.stem}_모음"


def _size_note(paths: list[Path]) -> str:
    return human_size(sum(p.stat().st_size for p in paths if p.exists()))


# ---------------------------------------------------------------- 이미지


def run_images_to_one_pdf(drop: Drop, ctx: Context) -> Result:
    images = drop.images
    anchor, stem = _bundle_name(drop)
    dst = unique_path(_out_dir(anchor, ctx) / f"{stem}.pdf")
    pdfops.images_to_pdf(images, dst, ctx)
    return Result("PDF 하나로 모았어요", [dst], f"이미지 {len(images)}장 · {_size_note([dst])}")


def run_images_to_each_pdf(drop: Drop, ctx: Context) -> Result:
    outputs = []
    images = drop.images
    for i, image in enumerate(images):
        dst = unique_path(_out_dir(image, ctx) / f"{image.stem}.pdf")
        pdfops.images_to_pdf([image], dst, ctx.sub(i / len(images), (i + 1) / len(images)))
        outputs.append(dst)
    return Result(f"PDF {len(outputs)}개로 바꿨어요", outputs)


# ---------------------------------------------------------------- PDF


def run_compress(drop: Drop, ctx: Context) -> Result:
    pdfs = drop.pdfs
    goal = f"{ctx.options.target_mb:g}MB"
    outputs: list[Path] = []
    lines: list[str] = []
    rasterized = failed = 0
    for i, src in enumerate(pdfs):
        sub = ctx.sub(i / len(pdfs), (i + 1) / len(pdfs))
        dst = unique_path(_out_dir(src, ctx) / f"{src.stem}_압축.pdf")
        outcome = compress.compress_pdf(src, dst, sub)
        prefix = f"{src.name}: " if len(pdfs) > 1 else ""
        if outcome.method == compress.ALREADY:
            lines.append(f"{prefix}이미 {human_size(outcome.before)}라서 줄일 필요가 없어요")
            continue
        if outcome.path is None:
            failed += 1
            lines.append(f"{prefix}더 줄일 수 없었어요 ({human_size(outcome.before)})")
            continue
        outputs.append(outcome.path)
        rasterized += outcome.rasterized
        failed += not outcome.reached
        lines.append(f"{prefix}{human_size(outcome.before)} → {human_size(outcome.after)}")

    warnings = []
    if failed:
        warnings.append(f"최대한 줄였지만 {goal} 미만으로는 만들지 못한 파일이 있어요.")
    if rasterized:
        warnings.append("많이 줄이느라 쪽 전체를 그림으로 바꿨어요. 글자 선택·검색은 안 돼요.")
    if not outputs:
        return Result(lines[0] if len(lines) == 1 else "줄일 파일이 없었어요", [], "" if len(lines) == 1 else "\n".join(lines), " ".join(warnings))
    message = f"{goal} 미만으로 줄였어요" if not failed else "최대한 줄였어요"
    return Result(message, outputs, "\n".join(lines), " ".join(warnings))


def _run_pdf_to_images(fmt: str):
    def run(drop: Drop, ctx: Context) -> Result:
        pdfs = drop.pdfs
        outputs: list[Path] = []
        for i, src in enumerate(pdfs):
            sub = ctx.sub(i / len(pdfs), (i + 1) / len(pdfs))
            outputs += pdfops.pdf_to_images(src, _out_dir(src, ctx), fmt, sub)
        return Result(f"이미지 {len(outputs)}장으로 바꿨어요", outputs, f"{fmt.upper()} · {ctx.options.image_dpi}dpi")

    return run


def run_merge_pdfs(drop: Drop, ctx: Context) -> Result:
    pdfs = drop.pdfs
    anchor, stem = _bundle_name(drop)
    if anchor.is_file():
        stem = f"{pdfs[0].stem}_합침"
    dst = unique_path(_out_dir(anchor, ctx) / f"{stem}.pdf")
    pdfops.merge_pdfs(pdfs, dst, ctx)
    return Result("PDF 하나로 합쳤어요", [dst], f"PDF {len(pdfs)}개 · {pdfops.page_count(dst)}쪽 · {_size_note([dst])}")


def run_split_pdf(drop: Drop, ctx: Context) -> Result:
    pdfs = drop.pdfs
    outputs: list[Path] = []
    for i, src in enumerate(pdfs):
        sub = ctx.sub(i / len(pdfs), (i + 1) / len(pdfs))
        out_dir = unique_path(_out_dir(src, ctx) / f"{src.stem}_나눔")
        outputs += pdfops.split_pdf(src, out_dir, sub)
    return Result(f"{len(outputs)}쪽으로 나눴어요", outputs, "한 쪽에 파일 하나씩")


def run_pdf_to_text(drop: Drop, ctx: Context) -> Result:
    pdfs = drop.pdfs
    outputs = []
    for i, src in enumerate(pdfs):
        sub = ctx.sub(i / len(pdfs), (i + 1) / len(pdfs))
        dst = unique_path(_out_dir(src, ctx) / f"{src.stem}.txt")
        outputs.append(pdfops.pdf_to_text(src, dst, sub))
    return Result("글자만 뽑았어요", outputs, "메모장으로 열 수 있는 txt 파일")


# ---------------------------------------------------------------- 문서 → PDF


def run_each_to_pdf(drop: Drop, ctx: Context) -> Result:
    """문서·이미지를 각각 PDF로 바꾼다(이미 PDF인 파일은 그대로 둔다)."""
    todo = [p for p in drop.files if kind_of(p) in (OFFICE, IMAGE)]
    outputs: list[Path] = []
    with OfficeSession() as office:
        for i, src in enumerate(todo):
            ctx.progress(i / len(todo), f"PDF로 바꾸는 중 {i + 1}/{len(todo)} · {src.name}")
            dst = unique_path(_out_dir(src, ctx) / f"{src.stem}.pdf")
            if kind_of(src) == OFFICE:
                office.convert(src, dst)
            else:
                pdfops.images_to_pdf([src], dst, Context(ctx.options))
            outputs.append(dst)
    ctx.progress(1.0, "완료")
    message = "PDF로 바꿨어요" if len(outputs) == 1 else f"PDF {len(outputs)}개로 바꿨어요"
    return Result(message, outputs, _size_note(outputs))


def run_all_to_one_pdf(drop: Drop, ctx: Context) -> Result:
    """문서·이미지·PDF를 놓은 순서대로 전부 PDF 하나로 묶는다."""
    files = drop.files
    anchor, stem = _bundle_name(drop)
    dst = unique_path(_out_dir(anchor, ctx) / f"{stem}.pdf")
    with tempfile.TemporaryDirectory(prefix="doumi_") as tmp_name, OfficeSession() as office:
        tmp = Path(tmp_name)
        parts: list[Path] = []
        pending_images: list[Path] = []

        def flush_images() -> None:
            # 연달아 놓인 이미지는 한꺼번에 묶어 한 덩어리로 만든다.
            if pending_images:
                part = tmp / f"part_{len(parts):04d}.pdf"
                pdfops.images_to_pdf(list(pending_images), part, Context(ctx.options))
                parts.append(part)
                pending_images.clear()

        for i, src in enumerate(files):
            ctx.progress(0.85 * i / len(files), f"준비하는 중 {i + 1}/{len(files)} · {src.name}")
            kind = kind_of(src)
            if kind == IMAGE:
                pending_images.append(src)
                continue
            flush_images()
            if kind == PDF:
                parts.append(src)
            else:
                part = tmp / f"part_{len(parts):04d}.pdf"
                office.convert(src, part)
                parts.append(part)
        flush_images()
        pdfops.merge_pdfs(parts, dst, ctx.sub(0.85, 1.0))
    return Result("전부 PDF 하나로 묶었어요", [dst], f"파일 {len(files)}개 · {pdfops.page_count(dst)}쪽 · {_size_note([dst])}")


# ---------------------------------------------------------------- 할 수 있는 일 고르기


def available_actions(drop: Drop, target_mb: float = 10.0) -> list[Action]:
    images, pdfs, offices = drop.images, drop.pdfs, drop.offices
    kinds = drop.kinds
    goal = f"{target_mb:g}MB 미만으로"
    actions: list[Action] = []

    if kinds == {IMAGE}:
        if len(images) == 1:
            actions.append(Action("img_one", "📄", "PDF로 바꾸기", "이미지 → PDF", run_images_to_one_pdf))
        else:
            actions.append(Action("img_one", "📚", "PDF 하나로 모으기", f"이미지 {len(images)}장을 한 파일로", run_images_to_one_pdf))
            actions.append(Action("img_each", "📄", "각각 PDF로", "이미지마다 PDF 하나씩", run_images_to_each_pdf))

    elif kinds == {PDF}:
        actions.append(Action("pdf_compress", "🗜️", "용량 줄이기", goal, run_compress))
        if len(pdfs) > 1:
            actions.append(Action("pdf_merge", "🔗", "하나로 합치기", f"PDF {len(pdfs)}개를 한 파일로", run_merge_pdfs))
        actions.append(Action("pdf_png", "🖼️", "PNG 이미지로", "쪽마다 선명한 그림으로", _run_pdf_to_images("png"), "PNG"))
        actions.append(Action("pdf_jpg", "🖼️", "JPG 이미지로", "쪽마다 가벼운 그림으로", _run_pdf_to_images("jpg"), "JPG"))
        actions.append(Action("pdf_split", "✂️", "쪽마다 나누기", "한 쪽에 파일 하나씩", run_split_pdf))
        actions.append(Action("pdf_text", "📝", "글자만 뽑기", "txt 파일로 저장", run_pdf_to_text))

    elif kinds == {OFFICE}:
        if len(offices) == 1:
            actions.append(Action("doc_each", "📄", "PDF로 바꾸기", f"{offices[0].suffix.lstrip('.').upper()} → PDF", run_each_to_pdf))
        else:
            actions.append(Action("doc_each", "📄", "각각 PDF로", f"문서 {len(offices)}개를 따로따로", run_each_to_pdf))
            actions.append(Action("all_one", "📚", "PDF 하나로 묶기", "순서대로 한 파일로", run_all_to_one_pdf))

    elif kinds:  # 여러 종류가 섞여 있을 때
        actions.append(Action("all_one", "📚", "전부 PDF 하나로", f"파일 {len(drop.files)}개를 한 파일로", run_all_to_one_pdf))
        actions.append(Action("doc_each", "📄", "각각 PDF로", "문서·이미지를 따로따로", run_each_to_pdf))

    return actions


def find_action(drop: Drop, action_id: str, target_mb: float = 10.0) -> Action:
    for action in available_actions(drop, target_mb):
        if action.id == action_id:
            return action
    raise UserError("이 파일로는 할 수 없는 일이에요.")
