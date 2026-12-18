"""화면까지 포함한 흐름 시험: 파일을 놓는다 → 할 일을 고른다 → 결과가 나온다."""

import os
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication, QPushButton

from doumi.app import Controller
from doumi.settings import Settings
from doumi.ui.mascot import DONE, IDLE, SAD
from doumi.ui.panel import ActionIcon, FileChip


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def controller(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    ctl = Controller(Settings(welcomed=True))
    yield ctl
    if ctl.worker:
        ctl.worker.wait(10_000)
    ctl.tray.hide()
    ctl.mascot.close()
    ctl.panel.close()


def drop_on(mascot, paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    event = QDropEvent(QPointF(60, 80), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
    mascot.dropEvent(event)
    QApplication.processEvents()  # 놓은 뒤의 처리는 한 박자 뒤에 일어난다


def wait_until(predicate, timeout_ms=20_000):
    loop = QEventLoop()
    poll = QTimer(interval=20)
    poll.timeout.connect(lambda: predicate() and loop.quit())
    poll.start()
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    poll.stop()
    assert predicate(), "시간 안에 끝나지 않았어요"


def cards(panel):
    return [c for c in panel.page_actions.findChildren(ActionIcon) if c.parent() is not None]


def test_drop_images_choose_action_and_get_pdf(controller, tmp_path, photo_factory):
    folder = tmp_path / "사진들"
    folder.mkdir()
    for i in range(3):
        photo_factory(folder / f"{i + 1}.jpg", size=(320, 240), seed=i)

    drop_on(controller.mascot, [folder])

    panel = controller.panel
    assert panel.isVisible()
    assert panel.title.text().startswith("이미지 3개")
    assert [c.action.title for c in cards(panel)] == ["PDF 하나로 모으기", "각각 PDF로"]

    cards(panel)[0].click()
    assert panel.stack.currentWidget() is panel.page_progress
    assert not panel.close_button.isVisible()  # 일하는 동안에는 닫기 대신 '그만하기'

    wait_until(lambda: controller.worker is None)

    assert (tmp_path / "사진들.pdf").exists()
    assert "PDF 하나로 모았어요" in panel.title.text()
    assert controller.mascot.state == DONE
    assert panel.findChildren(FileChip)
    assert [b.text() for b in panel.page_info.findChildren(QPushButton)] == ["폴더 열기", "파일 열기", "이어서 하기"]

    # '이어서 하기' → 방금 만든 PDF로 할 수 있는 일이 뜬다
    panel.page_info.findChildren(QPushButton)[2].click()
    assert panel.title.text().startswith("PDF 1개")
    assert cards(panel)[0].action.title == "용량 줄이기"


def test_unsupported_file_is_explained(controller, tmp_path):
    other = tmp_path / "프로그램.exe"
    other.write_bytes(b"x")
    drop_on(controller.mascot, [other])
    assert controller.panel.title.text() == "도울 수 있는 파일이 없어요"
    assert controller.mascot.state == SAD
    assert controller.worker is None


def test_failure_is_reported_and_mascot_recovers(controller, tmp_path):
    broken = tmp_path / "깨진.pdf"
    broken.write_bytes(b"this is not a pdf" * 1000)
    drop_on(controller.mascot, [broken])
    png_card = next(c for c in cards(controller.panel) if c.action.id == "pdf_png")
    png_card.click()
    wait_until(lambda: controller.worker is None)
    assert controller.panel.title.text() == "앗, 못 했어요"
    assert controller.mascot.state == SAD
    assert controller.panel.close_button.isVisible()


def test_cancel_returns_to_idle(controller, tmp_path, photo_factory):
    folder = tmp_path / "많은사진"
    folder.mkdir()
    for i in range(40):
        photo_factory(folder / f"{i}.png", size=(900, 700), seed=i)
    drop_on(controller.mascot, [folder])
    cards(controller.panel)[0].click()
    controller.panel.cancel_button.click()
    wait_until(lambda: controller.worker is None)
    assert controller.panel.title.text() == "그만뒀어요"
    assert controller.mascot.state == IDLE
    assert not (tmp_path / "많은사진.pdf").exists()


def test_panel_stays_on_screen(controller, qapp):
    area = qapp.primaryScreen().availableGeometry()
    controller.mascot.move(QPoint(area.left() + 2, area.top() + 2))  # 화면 왼쪽 위 구석
    controller._on_moved()
    controller.panel.show_message("안내", "화면 구석에서도 창이 화면 밖으로 나가지 않아야 해요.")
    assert area.contains(controller.panel.geometry())


def test_actions_show_icons_only_and_explain_on_hover(controller, tmp_path, photo_factory):
    folder = tmp_path / "사진들"
    folder.mkdir()
    for i in range(3):
        photo_factory(folder / f"{i + 1}.jpg", size=(320, 240), seed=i)
    drop_on(controller.mascot, [folder])

    panel, hint = controller.panel, controller.hint
    icons = cards(panel)
    assert all(icon.width() <= 56 and icon.height() <= 56 for icon in icons)
    assert panel.width() < 300 and panel.height() < 170  # 예전 창(456×330쯤)보다 훨씬 작다
    assert not hint.isVisible()  # 설명은 처음에는 보이지 않는다

    icons[1].enterEvent(None)
    assert hint.isVisible()
    assert (hint.title.text(), hint.text.text()) == (icons[1].action.title, icons[1].action.subtitle)
    assert hint.geometry().bottom() < icons[1].mapToGlobal(QPoint(0, 0)).y()  # 아이콘을 가리지 않고 그 위에 뜬다

    icons[1].leaveEvent(None)
    assert not hint.isVisible()

    icons[0].enterEvent(None)
    icons[0].click()  # 일을 시작하면 설명은 사라진다
    assert not hint.isVisible()
    wait_until(lambda: controller.worker is None)


def test_pdf_image_icons_are_told_apart_by_badge(controller, tmp_path, photo_factory):
    from doumi.core import pdfops
    from doumi.core.context import Context

    pdf = tmp_path / "문서.pdf"
    pdfops.images_to_pdf([photo_factory(tmp_path / "a.jpg", size=(200, 200))], pdf, Context())
    drop_on(controller.mascot, [pdf])
    badges = {c.action.id: c.action.badge for c in cards(controller.panel)}
    assert badges["pdf_png"] == "PNG" and badges["pdf_jpg"] == "JPG"
    assert controller.panel.width() < 400


def test_mascot_explains_itself_on_hover(controller):
    hint = controller.hint
    assert not controller.panel.isVisible() and not hint.isVisible()  # 켜면 통이만 보인다

    controller.mascot.enterEvent(None)
    wait_until(hint.isVisible, 3_000)
    assert "끌어다 놓으세요" in hint.title.text()
    lines = hint.text.text().splitlines()  # 할 수 있는 일을 번호 목록으로 보여 준다
    assert len(lines) >= 3 and all(line.startswith(f"{i}. ") for i, line in enumerate(lines, 1))
    assert "클릭" in hint.foot.text() and hint.foot.isVisible()
    assert hint.geometry().bottom() < controller.mascot.geometry().top() + 4

    controller.mascot.leaveEvent(None)
    assert not hint.isVisible()

    controller.mascot.enterEvent(None)
    controller.mascot.leaveEvent(None)  # 스쳐 지나가면 뜨지 않는다
    loop = QEventLoop()
    QTimer.singleShot(500, loop.quit)
    loop.exec()
    assert not hint.isVisible()


def test_first_run_greets_with_small_bubble_not_a_window(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    ctl = Controller(Settings(welcomed=False))
    try:
        wait_until(ctl.hint.isVisible, 3_000)
        assert not ctl.panel.isVisible()
        assert "통이" in ctl.hint.title.text()
        assert ctl.hint.width() < 456 and ctl.hint.height() < 170  # 예전 안내 창(456×250쯤)보다 작다
        assert ctl.settings.welcomed
    finally:
        ctl.tray.hide()
        ctl.hint.cancel()
        ctl.mascot.close()
        ctl.panel.close()


def test_heavy_libraries_load_only_when_needed():
    """통이가 그냥 떠 있을 때는 PDF·이미지 라이브러리를 올리지 않는다(메모리·시작 시간)."""
    code = (
        "import sys; import doumi.app; "
        "heavy = [m for m in ('pikepdf', 'pypdfium2', 'PIL', 'img2pdf', 'pillow_heif', 'win32com') if m in sys.modules]; "
        "print(heavy); sys.exit(1 if heavy else 0)"
    )
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert done.returncode == 0, done.stdout + done.stderr
