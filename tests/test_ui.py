"""화면까지 포함한 흐름 시험: 파일을 놓는다 → 할 일을 고른다 → 결과가 나온다."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication, QPushButton

from doumi.app import Controller
from doumi.settings import Settings
from doumi.ui.mascot import DONE, IDLE, SAD
from doumi.ui.panel import ActionCard, FileChip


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
    return [c for c in panel.page_actions.findChildren(ActionCard) if c.parent() is not None]


def test_drop_images_choose_action_and_get_pdf(controller, tmp_path, photo_factory):
    folder = tmp_path / "사진들"
    folder.mkdir()
    for i in range(3):
        photo_factory(folder / f"{i + 1}.jpg", size=(320, 240), seed=i)

    drop_on(controller.mascot, [folder])

    panel = controller.panel
    assert panel.isVisible()
    assert panel.title.text() == "이미지 3개"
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
    assert panel.title.text() == "PDF 1개"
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
    controller.panel.show_welcome(lambda: None)
    assert area.contains(controller.panel.geometry())
