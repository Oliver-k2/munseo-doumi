from pathlib import Path

import pikepdf
import pytest
from PIL import Image

from doumi.core import actions, compress, pdfops
from doumi.core.context import Cancelled, Context, Options, UserError
from doumi.core.files import collect, natural_key, unique_path


def ids(drop, **kw):
    return [a.id for a in actions.available_actions(drop, **kw)]


# ---------------------------------------------------------------- 파일 분류


def test_natural_sort_and_folder_expansion(tmp_path, photo_factory):
    folder = tmp_path / "스캔"
    (folder / "하위").mkdir(parents=True)
    for name in ("10.png", "2.png", "1.png"):
        photo_factory(folder / name, size=(64, 64))
    photo_factory(folder / "하위" / "3.jpg", size=(64, 64))
    (folder / "메모.xyz").write_text("x")
    (folder / "~$임시.docx").write_text("x")

    drop = collect([folder])
    assert [p.name for p in drop.files] == ["1.png", "2.png", "10.png", "3.jpg"]
    assert [p.name for p in drop.skipped] == ["메모.xyz"]
    assert sorted(["b10", "b9", "a"], key=natural_key) == ["a", "b9", "b10"]


def test_actions_depend_on_what_was_dropped(tmp_path, photo_factory):
    img1 = photo_factory(tmp_path / "a.png", size=(64, 64))
    img2 = photo_factory(tmp_path / "b.jpg", size=(64, 64))
    pdf = tmp_path / "c.pdf"
    pdfops.images_to_pdf([img1], pdf, Context())
    hwp = tmp_path / "d.hwp"
    hwp.write_bytes(b"x")

    assert ids(collect([img1])) == ["img_one"]
    assert ids(collect([img1, img2])) == ["img_one", "img_each"]
    assert ids(collect([pdf])) == ["pdf_compress", "pdf_png", "pdf_jpg", "pdf_split", "pdf_text"]
    assert ids(collect([hwp])) == ["doc_each"]
    assert ids(collect([img1, pdf, hwp])) == ["all_one", "doc_each"]
    assert ids(collect([tmp_path / "없는파일.png"])) == []


def test_unique_path_never_overwrites(tmp_path):
    first = tmp_path / "결과.pdf"
    first.write_text("x")
    second = unique_path(first)
    assert second.name == "결과 (2).pdf"
    second.write_text("x")
    assert unique_path(first).name == "결과 (3).pdf"


# ---------------------------------------------------------------- 이미지 → PDF


def test_images_folder_becomes_one_pdf_in_name_order(tmp_path, photo_factory):
    folder = tmp_path / "증빙자료"
    folder.mkdir()
    photo_factory(folder / "2.jpg", size=(300, 200))  # 가로
    photo_factory(folder / "1.png", size=(200, 300))  # 세로
    rgba = Image.new("RGBA", (120, 120), (255, 0, 0, 0))  # 투명 배경
    rgba.save(folder / "3.png")
    rotated = Image.new("RGB", (400, 200), "blue")  # 휴대폰 사진처럼 회전 정보가 붙은 사진
    exif = Image.Exif()
    exif[0x0112] = 6
    rotated.save(folder / "4.jpg", exif=exif)

    result = actions.find_action(collect([folder]), "img_one").run(collect([folder]), Context())

    out = result.outputs[0]
    assert out == tmp_path / "증빙자료.pdf"  # 폴더 옆에, 폴더 이름으로
    with pikepdf.open(out) as pdf:
        assert len(pdf.pages) == 4
        sizes = [(round(float(p.mediabox[2])), round(float(p.mediabox[3]))) for p in pdf.pages]
    assert sizes[0] == (595, 842)  # 1.png 세로 → A4 세로
    assert sizes[1] == (842, 595)  # 2.jpg 가로 → A4 가로
    assert sizes[3] == (595, 842)  # 회전 정보 반영 → 세로


def test_images_keep_original_size_when_asked(tmp_path, photo_factory):
    img = photo_factory(tmp_path / "a.jpg", size=(720, 360), dpi=(72, 72))
    out = tmp_path / "a.pdf"
    pdfops.images_to_pdf([img], out, Context(Options(page_fit="original")))
    with pikepdf.open(out) as pdf:
        box = pdf.pages[0].mediabox
        assert (round(float(box[2])), round(float(box[3]))) == (720, 360)


def test_broken_image_gives_friendly_error(tmp_path):
    bad = tmp_path / "깨진.png"
    bad.write_bytes(b"not an image")
    with pytest.raises(UserError, match="깨진.png"):
        pdfops.images_to_pdf([bad], tmp_path / "x.pdf", Context())


# ---------------------------------------------------------------- PDF 다루기


@pytest.fixture
def three_page_pdf(tmp_path, photo_factory):
    images = [photo_factory(tmp_path / f"p{i}.jpg", size=(400, 300), seed=i) for i in range(3)]
    out = tmp_path / "문서.pdf"
    pdfops.images_to_pdf(images, out, Context())
    return out


def test_pdf_to_images_and_split_and_merge(tmp_path, three_page_pdf):
    drop = collect([three_page_pdf])

    pngs = actions.find_action(drop, "pdf_png").run(drop, Context(Options(image_dpi=72))).outputs
    assert [p.name for p in pngs] == ["문서_01.png", "문서_02.png", "문서_03.png"]
    assert pngs[0].parent.name == "문서_이미지"
    with Image.open(pngs[0]) as im:
        assert abs(im.width - 842) <= 1 and abs(im.height - 595) <= 1  # A4 가로, 72dpi

    parts = actions.find_action(drop, "pdf_split").run(drop, Context()).outputs
    assert len(parts) == 3 and parts[0].parent.name == "문서_나눔"

    merged_drop = collect(parts[:2])
    merged = actions.find_action(merged_drop, "pdf_merge").run(merged_drop, Context()).outputs[0]
    assert pdfops.page_count(merged) == 2
    assert three_page_pdf.exists() and pdfops.page_count(three_page_pdf) == 3  # 원본은 그대로


def test_single_page_pdf_to_image_sits_next_to_source(tmp_path, photo_factory):
    pdf = tmp_path / "한쪽.pdf"
    pdfops.images_to_pdf([photo_factory(tmp_path / "a.jpg", size=(200, 200))], pdf, Context())
    out = pdfops.pdf_to_images(pdf, tmp_path, "jpg", Context())
    assert out == [tmp_path / "한쪽.jpg"]


def test_text_extraction_reports_scanned_pdf(tmp_path, three_page_pdf):
    with pytest.raises(UserError, match="스캔"):
        pdfops.pdf_to_text(three_page_pdf, tmp_path / "t.txt", Context())


# ---------------------------------------------------------------- 용량 줄이기


@pytest.fixture
def heavy_pdf(tmp_path, photo_factory):
    images = [photo_factory(tmp_path / f"big{i}.jpg", size=(2400, 3200), seed=i, quality=97) for i in range(4)]
    out = tmp_path / "무거운.pdf"
    pdfops.images_to_pdf(images, out, Context())
    return out


def test_compress_gets_under_target_and_keeps_pages(tmp_path, heavy_pdf):
    before = heavy_pdf.stat().st_size
    target_mb = before / 1024 / 1024 / 4  # 원본의 1/4로
    ctx = Context(Options(target_mb=target_mb))
    drop = collect([heavy_pdf])

    result = actions.find_action(drop, "pdf_compress").run(drop, ctx)

    out = result.outputs[0]
    assert out.name == "무거운_압축.pdf"
    assert out.stat().st_size < target_mb * 1024 * 1024
    assert pdfops.page_count(out) == 4
    assert heavy_pdf.stat().st_size == before  # 원본은 건드리지 않는다
    assert not result.warning  # 그림만 다시 압축해서 성공 — 글자는 그대로


def test_compress_picks_best_quality_that_fits(tmp_path, heavy_pdf):
    """목표가 넉넉하면 화질을 덜 깎아야 한다."""
    before = heavy_pdf.stat().st_size
    loose = compress.compress_pdf(heavy_pdf, tmp_path / "loose.pdf", Context(Options(target_mb=before / 1024 / 1024 / 2)))
    tight = compress.compress_pdf(heavy_pdf, tmp_path / "tight.pdf", Context(Options(target_mb=before / 1024 / 1024 / 10)))
    assert loose.reached and tight.reached
    assert tight.after < loose.after


def test_compress_skips_small_file(tmp_path, three_page_pdf):
    drop = collect([three_page_pdf])
    result = actions.find_action(drop, "pdf_compress").run(drop, Context())
    assert result.outputs == []
    assert "줄일 필요가 없어요" in result.message


def test_compress_impossible_target_is_reported(tmp_path, heavy_pdf):
    ctx = Context(Options(target_mb=0.005))
    drop = collect([heavy_pdf])
    result = actions.find_action(drop, "pdf_compress").run(drop, ctx)
    assert "미만으로는 만들지 못한" in result.warning
    assert result.outputs and result.outputs[0].stat().st_size < heavy_pdf.stat().st_size


def test_cancel_stops_work_and_leaves_no_output(tmp_path, heavy_pdf):
    ctx = Context(Options(target_mb=0.5), is_cancelled=lambda: True)
    with pytest.raises(Cancelled):
        compress.compress_pdf(heavy_pdf, tmp_path / "out.pdf", ctx)
    assert not (tmp_path / "out.pdf").exists()


def test_output_dir_option(tmp_path, three_page_pdf):
    dest = tmp_path / "결과모음"
    drop = collect([three_page_pdf])
    out = actions.find_action(drop, "pdf_jpg").run(drop, Context(Options(output_dir=dest))).outputs
    assert all(dest in p.parents for p in out)
