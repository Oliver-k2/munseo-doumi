"""PDF 용량을 목표 크기 미만으로 줄인다.

순서:
  1. 화질은 그대로 두고 구조만 정리해 다시 저장 (손실 없음)
  2. PDF 안의 그림만 해상도·화질을 낮춰 다시 압축 (글자는 그대로 선택 가능)
  3. 그래도 안 되면 쪽 전체를 그림으로 바꿔 저장 (글자 선택 불가 — 마지막 수단)
목표를 만족하는 것 중 화질이 가장 좋은 결과를 고른다.
"""

from __future__ import annotations

import io
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import img2pdf
import pikepdf
import pypdfium2 as pdfium
from PIL import Image

from .context import Context, UserError

# (최대 해상도 dpi, JPEG 화질) — 앞쪽일수록 화질이 좋다.
IMAGE_LEVELS = [(220, 82), (170, 76), (140, 70), (115, 62), (95, 54), (75, 46), (60, 38)]
RASTER_LEVELS = [(110, 60), (90, 50), (75, 42), (60, 35), (50, 30)]

ALREADY, LOSSLESS, IMAGES, RASTER, BEST_EFFORT = "already", "lossless", "images", "raster", "best_effort"


@dataclass
class Outcome:
    method: str
    before: int
    after: int
    path: Path | None = None
    rasterized: bool = False  # True면 글자를 더 이상 선택할 수 없다

    @property
    def reached(self) -> bool:
        return self.method != BEST_EFFORT


# ---------------------------------------------------------------- 그림 다시 압축


def _resources_of(page: pikepdf.Page):
    node = page.obj
    for _ in range(50):  # /Resources가 부모 노드에 있을 수 있다
        if "/Resources" in node:
            return node["/Resources"]
        if "/Parent" not in node:
            return None
        node = node["/Parent"]
    return None


def _iter_images(resources, visited: set):
    """쪽(그리고 그 안에 포함된 양식 개체)에서 쓰는 그림 개체를 모두 찾는다."""
    if resources is None or "/XObject" not in resources:
        return
    for _, obj in resources["/XObject"].items():
        try:
            subtype = obj.get("/Subtype")
            if subtype == "/Image":
                yield obj
            elif subtype == "/Form" and obj.objgen not in visited:
                visited.add(obj.objgen)
                yield from _iter_images(obj.get("/Resources"), visited)
        except Exception:
            continue


def _shrink_image(obj, max_side_px: float, quality: int) -> bool:
    """그림 하나를 더 작은 JPEG로 바꾼다. 안전하게 바꿀 수 없는 그림은 건드리지 않는다."""
    if obj.get("/ImageMask", False) or "/Decode" in obj:
        return False
    if isinstance(obj.get("/Mask"), pikepdf.Array):  # 색상 키 투명 처리 — JPEG로 바꾸면 깨진다
        return False
    smask = obj.get("/SMask")
    if smask is not None and "/Matte" in smask:
        return False
    if int(obj.get("/BitsPerComponent", 8)) != 8:  # 흑백 1비트 스캔 등은 이미 충분히 작다
        return False
    width, height = int(obj.Width), int(obj.Height)
    raw_len = len(obj.read_raw_bytes())
    if width * height < 96 * 96 or raw_len < 12_000:
        return False

    image = pikepdf.PdfImage(obj).as_pil_image()
    if image.mode == "CMYK" or image.mode == "1":
        return False
    if image.mode == "P":
        image = image.convert("RGB")
    if image.mode not in ("L", "RGB"):
        image = image.convert("RGB")

    scale = min(1.0, max_side_px / max(width, height))
    if scale < 0.95:
        new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
        image = image.resize(new_size, Image.LANCZOS)

    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=quality, optimize=True)
    data = buf.getvalue()
    if len(data) >= raw_len * 0.95:
        return False

    obj.write(data, filter=pikepdf.Name.DCTDecode)
    obj.Width, obj.Height = image.size
    obj.BitsPerComponent = 8
    obj.ColorSpace = pikepdf.Name.DeviceGray if image.mode == "L" else pikepdf.Name.DeviceRGB
    return True


def _save(pdf: pikepdf.Pdf, out: Path) -> None:
    pdf.remove_unreferenced_resources()
    pdf.save(out, object_stream_mode=pikepdf.ObjectStreamMode.generate, compress_streams=True)


def _pass_lossless(src: Path, out: Path) -> int:
    with pikepdf.open(src) as pdf:
        _save(pdf, out)
    return out.stat().st_size


def _pass_images(src: Path, out: Path, max_dpi: int, quality: int, ctx: Context) -> int:
    with pikepdf.open(src) as pdf:
        # 같은 그림이 여러 쪽에 쓰일 수 있으므로, 그림마다 "가장 크게 쓰인 쪽"을 기준으로 삼는다.
        targets: dict[tuple, tuple] = {}
        for page in pdf.pages:
            box = page.mediabox
            long_side_pt = max(abs(float(box[2]) - float(box[0])), abs(float(box[3]) - float(box[1])))
            for obj in _iter_images(_resources_of(page), set()):
                prev = targets.get(obj.objgen)
                if prev is None or long_side_pt > prev[1]:
                    targets[obj.objgen] = (obj, long_side_pt)
        total = max(len(targets), 1)
        for i, (obj, long_side_pt) in enumerate(targets.values()):
            if i % 5 == 0:
                ctx.progress(0.95 * i / total, "")
            try:
                _shrink_image(obj, max_dpi * long_side_pt / 72, quality)
            except Exception:
                continue  # 해석할 수 없는 그림은 원본 그대로 둔다
        ctx.check()
        _save(pdf, out)
    return out.stat().st_size


def _pass_raster(src: Path, out: Path, dpi: int, quality: int, ctx: Context) -> int:
    doc = pdfium.PdfDocument(str(src))
    pages: list[bytes] = []
    try:
        total = len(doc)
        for i in range(total):
            ctx.progress(0.95 * i / total, "")
            page = doc[i]
            image = page.render(scale=dpi / 72).to_pil().convert("RGB")
            buf = io.BytesIO()
            image.save(buf, "JPEG", quality=quality, optimize=True, dpi=(dpi, dpi))
            pages.append(buf.getvalue())
            page.close()
    finally:
        doc.close()
    out.write_bytes(img2pdf.convert(pages))
    return out.stat().st_size


# ---------------------------------------------------------------- 단계 고르기


def _best_level(levels, run, target: int, ctx: Context, label: str, start: float, end: float):
    """목표를 만족하는 단계 중 화질이 가장 좋은 것을 이분 탐색으로 찾는다.

    돌려주는 값: (만족한 결과 경로 또는 None, 지금까지 가장 작았던 (크기, 경로))
    """
    lo, hi = 0, len(levels) - 1
    found: Path | None = None
    smallest: tuple[int, Path] | None = None
    tries = max(1, len(levels).bit_length())
    attempt = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        a = start + (end - start) * attempt / tries
        b = start + (end - start) * (attempt + 1) / tries
        ctx.progress(a, f"{label} ({attempt + 1}번째 시도)")
        path, size = run(mid, ctx.sub(a, b))
        attempt += 1
        if smallest is None or size < smallest[0]:
            smallest = (size, path)
        if size <= target:
            found = path
            hi = mid - 1  # 더 좋은 화질로도 되는지 확인
        else:
            lo = mid + 1
    return found, smallest


def compress_pdf(src: Path, dst: Path, ctx: Context, allow_raster: bool = True) -> Outcome:
    target = ctx.options.target_bytes
    before = src.stat().st_size
    if before <= target:
        return Outcome(ALREADY, before, before)

    try:
        with pikepdf.open(src):
            pass
    except pikepdf.PasswordError as exc:
        raise UserError(f"암호가 걸린 PDF라서 열 수 없어요: {src.name}") from exc
    except Exception as exc:
        raise UserError(f"PDF를 열 수 없어요: {src.name}") from exc

    with tempfile.TemporaryDirectory(prefix="doumi_") as tmp_name:
        tmp = Path(tmp_name)

        def finish(path: Path, method: str, rasterized: bool = False) -> Outcome:
            shutil.move(str(path), str(dst))
            ctx.progress(1.0, "완료")
            return Outcome(method, before, dst.stat().st_size, dst, rasterized)

        ctx.progress(0.02, "구조를 정리하는 중")
        lossless = tmp / "lossless.pdf"
        candidates: list[tuple[int, Path, bool]] = [(_pass_lossless(src, lossless), lossless, False)]
        if candidates[0][0] <= target:
            return finish(lossless, LOSSLESS)

        def run_images(index: int, sub: Context):
            dpi, quality = IMAGE_LEVELS[index]
            path = tmp / f"img_{index}.pdf"
            return path, _pass_images(src, path, dpi, quality, sub)

        found, smallest = _best_level(IMAGE_LEVELS, run_images, target, ctx, "그림 화질을 조절하는 중", 0.08, 0.6)
        if found:
            return finish(found, IMAGES)
        if smallest:
            candidates.append((smallest[0], smallest[1], False))

        if allow_raster:

            def run_raster(index: int, sub: Context):
                dpi, quality = RASTER_LEVELS[index]
                path = tmp / f"raster_{index}.pdf"
                return path, _pass_raster(src, path, dpi, quality, sub)

            found, smallest = _best_level(RASTER_LEVELS, run_raster, target, ctx, "쪽 전체를 그림으로 줄이는 중", 0.6, 0.97)
            if found:
                return finish(found, RASTER, rasterized=True)
            if smallest:
                candidates.append((smallest[0], smallest[1], True))

        # 목표에는 못 미쳤지만, 가장 작게 줄인 결과라도 건넨다.
        size, path, rasterized = min(candidates, key=lambda c: c[0])
        if size >= before:
            return Outcome(BEST_EFFORT, before, before)
        outcome = finish(path, BEST_EFFORT, rasterized)
        return outcome
