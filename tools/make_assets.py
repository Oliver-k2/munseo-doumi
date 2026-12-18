"""아이콘(assets/icon.ico)과 README용 화면 그림(docs/*.png)을 코드로 다시 만든다.

    python tools/make_assets.py

화면에 창을 띄우지 않고 그림만 저장한다.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image  # noqa: E402
from PySide6.QtCore import QPoint, QRect, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from doumi.app import HINT_FOOT, HINT_TEXT, HINT_TITLE  # noqa: E402
from doumi.core.actions import Result, available_actions  # noqa: E402
from doumi.core.files import collect  # noqa: E402
from doumi.ui import theme  # noqa: E402
from doumi.ui.mascot import DONE, HOVER, IDLE, SAD, WORKING, mascot_pixmap, paint_mascot  # noqa: E402
from doumi.ui.hint import HintBubble  # noqa: E402
from doumi.ui.panel import ActionIcon, Panel  # noqa: E402
from doumi.ui.settings_dialog import SettingsDialog  # noqa: E402
from doumi.settings import Settings  # noqa: E402

SCALE = 2  # 선명하게 보이도록 2배로 그린다


def grab(widget, path: Path) -> None:
    widget.setAttribute(Qt.WA_DontShowOnScreen)
    widget.show()
    QApplication.processEvents()
    image = QImage(widget.size() * SCALE, QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(SCALE)
    image.fill(QColor("#EEF3F5"))
    painter = QPainter(image)
    widget.render(painter, QPoint(0, 0))
    painter.end()
    image.save(str(path))
    widget.hide()
    print("저장:", path.relative_to(ROOT))


def compose(path: Path, layers: list, width: int, height: int) -> None:
    """여러 창을 한 장에 겹쳐 그린다. layers는 (위젯 또는 그리는 함수, x, y)."""
    image = QImage(width * SCALE, height * SCALE, QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(SCALE)
    image.fill(QColor("#EEF3F5"))
    painter = QPainter(image)
    for item, x, y in layers:
        if callable(item):
            painter.save()
            painter.translate(x, y)
            item(painter)
            painter.restore()
            continue
        item.setAttribute(Qt.WA_DontShowOnScreen)
        item.show()
        QApplication.processEvents()
        item.render(painter, QPoint(x, y))
        item.hide()
    painter.end()
    image.save(str(path))
    print("저장:", path.relative_to(ROOT))


def bubble(title: str, text: str, foot: str = "") -> HintBubble:
    hint = HintBubble()
    hint.setAttribute(Qt.WA_DontShowOnScreen)
    hint.show_for(QRect(0, 400, 10, 10), title, text, foot=foot)
    hint.hide()
    return hint


def draw_mascot(painter: QPainter) -> None:
    paint_mascot(painter, QRectF(5, 5, 140, 160), IDLE, t=0.4)


def main() -> None:
    app = QApplication(sys.argv)
    app.setFont(theme.font(9.5))
    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "docs").mkdir(exist_ok=True)

    # --- 아이콘
    png = ROOT / "assets" / "icon.png"
    mascot_pixmap(512).save(str(png))
    Image.open(png).save(ROOT / "assets" / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("저장: assets/icon.png, assets/icon.ico")

    # --- 통이 표정 모음
    states = [(IDLE, "기다리는 중"), (HOVER, "파일을 받을 때"), (WORKING, "일하는 중"), (DONE, "다 했을 때"), (SAD, "못 했을 때")]
    cell_w, cell_h = 170, 210
    sheet = QImage(cell_w * len(states) * SCALE, cell_h * SCALE, QImage.Format_ARGB32_Premultiplied)
    sheet.setDevicePixelRatio(SCALE)
    sheet.fill(QColor("#EEF3F5"))
    p = QPainter(sheet)
    p.setFont(theme.font(10, bold=True))
    for i, (state, label) in enumerate(states):
        paint_mascot(p, QRectF(i * cell_w + 15, 10, 140, 160), state, t=0.35, progress=0.6)
        p.setPen(theme.INK)
        p.drawText(QRectF(i * cell_w, 176, cell_w, 24), Qt.AlignCenter, label)
    p.end()
    sheet.save(str(ROOT / "docs" / "mascot.png"))
    print("저장: docs/mascot.png")

    # --- 말풍선 화면들 (가짜 파일로 채운다)
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        scans = tmp / "출장 증빙"
        scans.mkdir()
        for i in range(1, 13):
            Image.new("RGB", (60, 80), "white").save(scans / f"영수증_{i:02d}.jpg")
        pdf = tmp / "2026학년도 교육계획서.pdf"
        pdf.write_bytes(b"%PDF-1.4\n" + b"0" * (23 * 1024 * 1024))
        hwp = tmp / "가정통신문.hwp"
        hwp.write_bytes(b"0" * 48_000)
        pptx = tmp / "연수자료.pptx"
        pptx.write_bytes(b"0" * 3_200_000)

        # 켜면 통이만 보이고, 마우스를 올리면 설명이 뜬다
        hint = bubble(HINT_TITLE, HINT_TEXT, HINT_FOOT)
        width = max(hint.width(), 150) + 40
        compose(
            ROOT / "docs" / "mascot_hover.png",
            [(hint, (width - hint.width()) // 2, 14), (draw_mascot, (width - 150) // 2, 14 + hint.height() + 4)],
            width,
            14 + hint.height() + 4 + 170 + 10,
        )

        # 파일을 놓으면 아이콘만 뜨고, 아이콘에 마우스를 올리면 설명이 뜬다 (hover = 설명을 띄울 아이콘 번호)
        panel = Panel()
        for name, paths, hover in (("panel_images", [scans], 0), ("panel_pdf", [pdf], 1), ("panel_mixed", [hwp, pptx, scans], 0)):
            drop = collect(paths)
            panel.show_actions(drop, available_actions(drop))
            panel.setAttribute(Qt.WA_DontShowOnScreen)
            panel.show()
            QApplication.processEvents()
            icons = [c for c in panel.page_actions.findChildren(ActionIcon) if c.parent() is not None]
            icon = icons[hover]
            at = icon.mapTo(panel, QPoint(0, 0))
            hint = bubble(icon.action.title, icon.action.subtitle)
            card_y = panel.card.mapTo(panel, QPoint(0, 0)).y()
            top = max(hint.height() + 4 - card_y + 8, 6)  # 풍선이 창 바로 위에 오도록 창을 내려 그린다
            width = max(panel.width(), hint.width() + 20)
            left = (width - panel.width()) // 2
            hint_x = min(max(left + at.x() + icon.width() // 2 - hint.width() // 2, 6), width - hint.width() - 6)
            compose(
                ROOT / "docs" / f"{name}.png",
                [(panel, left, top), (hint, hint_x, top + card_y - 4 - hint.height())],
                width,
                top + panel.height() + 4,
            )

        drop = collect([pdf])
        action = available_actions(drop)[0]
        panel.show_progress(action)
        panel.set_progress(0.45, "그림 화질을 조절하는 중 (2번째 시도)")
        grab(panel, ROOT / "docs" / "panel_progress.png")

        out = tmp / "2026학년도 교육계획서_압축.pdf"
        out.write_bytes(b"0")
        panel.show_result(Result("10MB 미만으로 줄였어요", [out], "23.0MB → 8.7MB"))
        grab(panel, ROOT / "docs" / "panel_result.png")

        panel.show_result(Result("최대한 줄였어요", [out], "310.0MB → 14.2MB", "최대한 줄였지만 10MB 미만으로는 만들지 못한 파일이 있어요. 많이 줄이느라 쪽 전체를 그림으로 바꿨어요. 글자 선택·검색은 안 돼요."))
        grab(panel, ROOT / "docs" / "panel_result_warning.png")

        panel.show_error("PDF로 바꾸지 못했어요: 가정통신문.hwp\n파일이 다른 곳에서 열려 있거나, 암호가 걸려 있거나, 손상되었을 수 있어요.")
        grab(panel, ROOT / "docs" / "panel_error.png")

    dialog = SettingsDialog(Settings())
    grab(dialog, ROOT / "docs" / "settings.png")


if __name__ == "__main__":
    main()
