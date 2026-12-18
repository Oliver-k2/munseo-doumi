"""PDF 만들기·합치기·나누기·이미지로 바꾸기·글자 뽑기."""

from __future__ import annotations

import io
from pathlib import Path

import img2pdf
import pikepdf
import pypdfium2 as pdfium
from PIL import Image, ImageOps

from .context import Context, UserError
from .files import unique_path

try:  # 아이폰 사진(HEIC) 지원. 없어도 나머지는 동작한다.
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:  # pragma: no cover
    pass

# 스캔한 큰 이미지를 "폭탄 이미지"로 오해해 거부하지 않도록 한도를 넉넉히 둔다.
Image.MAX_IMAGE_PIXELS = 400_000_000

A4 = (img2pdf.mm_to_pt(210), img2pdf.mm_to_pt(297))


# ---------------------------------------------------------------- 이미지 → PDF


def _can_embed_as_is(img: Image.Image) -> bool:
    """다시 압축하지 않고 원본 그대로 PDF에 넣어도 되는 이미지인지."""
    exif_rotated = img.getexif().get(0x0112, 1) not in (0, 1)
    if exif_rotated or getattr(img, "n_frames", 1) > 1:
        return False
    if img.format == "JPEG":
        return img.mode in ("L", "RGB")
    if img.format == "PNG":
        has_alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
        return not has_alpha and not img.info.get("interlace") and img.mode in ("1", "L", "P", "RGB")
    return False


def _reencode(img: Image.Image) -> bytes:
    """회전 정보를 반영하고 투명 배경을 흰색으로 채워, PDF에 넣기 좋은 형태로 바꾼다."""
    lossy_source = img.format in ("JPEG", "HEIF", "HEIC", "WEBP", "MPO")
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
        rgba = img.convert("RGBA")
        white = Image.new("RGB", rgba.size, "white")
        white.paste(rgba, mask=rgba.getchannel("A"))
        img = white
    elif img.mode not in ("L", "RGB"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    if lossy_source:
        img.save(buf, "JPEG", quality=92, optimize=True)
    else:
        img.save(buf, "PNG")
    return buf.getvalue()


def _load_for_pdf(path: Path, force_reencode: bool = False) -> bytes:
    try:
        with Image.open(path) as img:
            if not force_reencode and _can_embed_as_is(img):
                return path.read_bytes()
            return _reencode(img)
    except UserError:
        raise
    except Exception as exc:
        raise UserError(f"이미지를 열 수 없어요: {path.name}") from exc


def _layout(page_fit: str):
    if page_fit == "a4":
        return img2pdf.get_layout_fun(pagesize=A4, auto_orient=True)
    return img2pdf.default_layout_fun


def images_to_pdf(images: list[Path], dst: Path, ctx: Context) -> Path:
    """이미지 여러 장을 한 장에 한 쪽씩, PDF 하나로 모은다."""
    if not images:
        raise UserError("PDF로 모을 이미지가 없어요.")
    layout = _layout(ctx.options.page_fit)

    def build(force: bool) -> bytes:
        blobs = []
        for i, path in enumerate(images):
            ctx.progress(0.9 * i / len(images), f"이미지 읽는 중 {i + 1}/{len(images)}")
            blobs.append(_load_for_pdf(path, force))
        ctx.progress(0.92, "PDF로 묶는 중")
        return img2pdf.convert(blobs, layout_fun=layout, rotation=img2pdf.Rotation.ifvalid)

    try:
        data = build(force=False)
    except UserError:
        raise
    except Exception:
        # 특이한 형식의 이미지가 섞여 있으면 전부 표준 형태로 바꿔서 한 번 더 시도한다.
        data = build(force=True)
    dst.write_bytes(data)
    ctx.progress(1.0, "완료")
    return dst


# ---------------------------------------------------------------- PDF 열기 공통


def _open_pike(path: Path) -> pikepdf.Pdf:
    try:
        return pikepdf.open(path)
    except pikepdf.PasswordError as exc:
        raise UserError(f"암호가 걸린 PDF라서 열 수 없어요: {path.name}") from exc
    except Exception as exc:
        raise UserError(f"PDF를 열 수 없어요: {path.name}") from exc


def _open_pdfium(path: Path) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(str(path))
    except Exception as exc:
        if "password" in str(exc).lower():
            raise UserError(f"암호가 걸린 PDF라서 열 수 없어요: {path.name}") from exc
        raise UserError(f"PDF를 열 수 없어요: {path.name}") from exc


def page_count(path: Path) -> int:
    with _open_pike(path) as pdf:
        return len(pdf.pages)


# ---------------------------------------------------------------- 합치기 / 나누기


def merge_pdfs(sources: list[Path], dst: Path, ctx: Context) -> Path:
    out = pikepdf.new()
    opened: list[pikepdf.Pdf] = []
    try:
        for i, src in enumerate(sources):
            ctx.progress(0.9 * i / len(sources), f"합치는 중 {i + 1}/{len(sources)}")
            pdf = _open_pike(src)
            opened.append(pdf)
            out.pages.extend(pdf.pages)
        ctx.progress(0.92, "저장하는 중")
        out.save(dst)
    finally:
        for pdf in opened:
            pdf.close()
        out.close()
    ctx.progress(1.0, "완료")
    return dst


def split_pdf(src: Path, out_dir: Path, ctx: Context) -> list[Path]:
    """한 쪽에 파일 하나씩 나눈다."""
    outputs: list[Path] = []
    with _open_pike(src) as pdf:
        total = len(pdf.pages)
        if total < 2:
            raise UserError(f"한 쪽짜리 PDF라서 나눌 게 없어요: {src.name}")
        out_dir.mkdir(parents=True, exist_ok=True)
        digits = max(2, len(str(total)))
        for i, page in enumerate(pdf.pages):
            ctx.progress(i / total, f"나누는 중 {i + 1}/{total}")
            single = pikepdf.new()
            single.pages.append(page)
            target = unique_path(out_dir / f"{src.stem}_{i + 1:0{digits}d}.pdf")
            single.save(target)
            single.close()
            outputs.append(target)
    ctx.progress(1.0, "완료")
    return outputs


# ---------------------------------------------------------------- PDF → 이미지 / 글자


def pdf_to_images(src: Path, out_dir: Path, fmt: str, ctx: Context) -> list[Path]:
    """쪽마다 이미지 한 장으로 저장한다. 한 쪽짜리면 폴더를 만들지 않고 out_dir에 바로 둔다."""
    ext = ".png" if fmt == "png" else ".jpg"
    scale = ctx.options.image_dpi / 72
    outputs: list[Path] = []
    pdf = _open_pdfium(src)
    try:
        total = len(pdf)
        if total == 0:
            raise UserError(f"빈 PDF예요: {src.name}")
        if total > 1:
            out_dir = unique_path(out_dir / f"{src.stem}_이미지")
        out_dir.mkdir(parents=True, exist_ok=True)
        digits = max(2, len(str(total)))
        for i in range(total):
            ctx.progress(i / total, f"이미지로 바꾸는 중 {i + 1}/{total}")
            page = pdf[i]
            image = page.render(scale=scale).to_pil().convert("RGB")
            name = f"{src.stem}{ext}" if total == 1 else f"{src.stem}_{i + 1:0{digits}d}{ext}"
            target = unique_path(out_dir / name)
            if ext == ".png":
                image.save(target, "PNG")
            else:
                image.save(target, "JPEG", quality=90, optimize=True, dpi=(ctx.options.image_dpi,) * 2)
            outputs.append(target)
            page.close()
    finally:
        pdf.close()
    ctx.progress(1.0, "완료")
    return outputs


def pdf_to_text(src: Path, dst: Path, ctx: Context) -> Path:
    pdf = _open_pdfium(src)
    chunks: list[str] = []
    try:
        total = len(pdf)
        for i in range(total):
            ctx.progress(i / max(total, 1), f"글자 읽는 중 {i + 1}/{total}")
            page = pdf[i]
            textpage = page.get_textpage()
            chunks.append(textpage.get_text_bounded().replace("\r\n", "\n").strip())
            textpage.close()
            page.close()
    finally:
        pdf.close()
    if not any(chunks):
        raise UserError(f"글자를 찾지 못했어요. 스캔한(사진으로 된) PDF인 것 같아요: {src.name}")
    dst.write_text("\n\n".join(chunks) + "\n", encoding="utf-8-sig")
    ctx.progress(1.0, "완료")
    return dst
