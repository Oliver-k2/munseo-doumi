"""설정 창."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from .. import APP_NAME, __version__
from ..core.office import availability
from ..settings import Settings
from . import theme

DPI_CHOICES = [(100, "보통 (100dpi) — 화면용"), (150, "선명 (150dpi) — 권장"), (200, "아주 선명 (200dpi)"), (300, "인쇄용 (300dpi) — 파일이 커요")]
FIT_CHOICES = [("a4", "A4 용지에 맞춤 (가로·세로 자동)"), ("original", "이미지 크기 그대로")]


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle(f"{APP_NAME} 설정")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setFont(theme.font(9.5))
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(14)

        self.target = QDoubleSpinBox(minimum=0.5, maximum=2000, decimals=1, singleStep=1, suffix=" MB 미만")
        self.target.setValue(settings.target_mb)
        self.target.setToolTip("'용량 줄이기'를 누르면 PDF를 이 크기 미만으로 줄여요.")
        form.addRow("용량 줄이기 목표", self.target)

        self.dpi = QComboBox()
        for value, label in DPI_CHOICES:
            self.dpi.addItem(label, value)
        self.dpi.setCurrentIndex(max(0, self.dpi.findData(settings.image_dpi)))
        form.addRow("PDF → 이미지 선명도", self.dpi)

        self.fit = QComboBox()
        for value, label in FIT_CHOICES:
            self.fit.addItem(label, value)
        self.fit.setCurrentIndex(max(0, self.fit.findData(settings.page_fit)))
        form.addRow("이미지 → PDF 용지", self.fit)

        folder_row = QHBoxLayout()
        self.folder = QLineEdit(settings.output_dir)
        self.folder.setPlaceholderText("원본 파일 옆 (기본)")
        self.folder.setClearButtonEnabled(True)
        browse = QPushButton("찾아보기…")
        browse.clicked.connect(self._browse)
        folder_row.addWidget(self.folder, 1)
        folder_row.addWidget(browse)
        form.addRow("저장 위치", folder_row)

        self.on_top = QCheckBox("통이를 항상 다른 창 위에 보이기")
        self.on_top.setChecked(settings.always_on_top)
        form.addRow("", self.on_top)
        layout.addLayout(form)

        apps = availability()
        ready = [name for name, ok in apps.items() if ok and name != "리브레오피스"]
        missing = [name for name, ok in apps.items() if not ok and name != "리브레오피스"]
        text = "문서를 PDF로 바꿀 때 쓰는 프로그램: " + (", ".join(ready) if ready else "없음")
        if missing:
            text += f"\n설치되어 있지 않음: {', '.join(missing)}"
            if apps["리브레오피스"]:
                text += " → 리브레오피스로 대신 바꿔요"
        info = QLabel(text)
        info.setWordWrap(True)
        info.setStyleSheet(f"color: {theme.INK_SOFT.name()}; font-size: 8.5pt;")
        layout.addWidget(info)

        version = QLabel(f"{APP_NAME} {__version__} · 모든 작업은 이 컴퓨터 안에서만 처리돼요(파일을 인터넷으로 보내지 않아요).")
        version.setWordWrap(True)
        version.setStyleSheet(f"color: {theme.INK_SOFT.name()}; font-size: 8.5pt;")
        layout.addWidget(version)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("저장")
        buttons.button(QDialogButtonBox.Cancel).setText("취소")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "결과를 저장할 폴더", self.folder.text())
        if chosen:
            self.folder.setText(chosen)

    def accept(self) -> None:
        self.settings.target_mb = float(self.target.value())
        self.settings.image_dpi = int(self.dpi.currentData())
        self.settings.page_fit = str(self.fit.currentData())
        self.settings.output_dir = self.folder.text().strip()
        self.settings.always_on_top = self.on_top.isChecked()
        self.settings.save()
        super().accept()
