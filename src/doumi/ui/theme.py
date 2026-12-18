"""색·글꼴 등 화면 전체에서 같이 쓰는 값."""

from PySide6.QtGui import QColor, QFont

INK = QColor("#22313A")  # 본문 글자
INK_SOFT = QColor("#6B7A84")  # 보조 글자
LINE = QColor("#E3E9EC")
CARD = QColor("#FFFFFF")
TINT = QColor("#EAF8F4")  # 마우스를 올렸을 때
ACCENT = QColor("#2FA98C")  # 통이 몸통 색 계열
ACCENT_DARK = QColor("#1F7F69")
WARN_BG = QColor("#FFF4DB")
WARN_INK = QColor("#7A5200")

FONT_FAMILIES = ["Pretendard", "맑은 고딕", "Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR"]
EMOJI_FAMILIES = ["Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji"]


def font(size: float, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(FONT_FAMILIES)
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


def emoji_font(size: float) -> QFont:
    f = QFont()
    f.setFamilies(EMOJI_FAMILIES)
    f.setPointSizeF(size)
    return f


STYLE = f"""
QWidget {{ color: {INK.name()}; }}
#card {{ background: {CARD.name()}; border-radius: 18px; }}
#title {{ font-size: 11pt; font-weight: 700; }}
#sub {{ color: {INK_SOFT.name()}; font-size: 9pt; }}
#big {{ font-size: 13pt; font-weight: 700; }}
#warn {{ background: {WARN_BG.name()}; color: {WARN_INK.name()}; border-radius: 10px; padding: 8px 10px; font-size: 9pt; }}
#closeButton {{ border: none; border-radius: 12px; font-size: 11pt; color: {INK_SOFT.name()}; background: transparent; }}
#closeButton:hover {{ background: {LINE.name()}; }}
QPushButton {{ border: 1px solid {LINE.name()}; border-radius: 10px; padding: 7px 14px; background: white; font-size: 9.5pt; }}
QPushButton:hover {{ background: {TINT.name()}; border-color: {ACCENT.name()}; }}
QPushButton:focus {{ border: 2px solid {ACCENT.name()}; padding: 6px 13px; }}
QPushButton#primary {{ background: {ACCENT.name()}; color: white; border-color: {ACCENT.name()}; font-weight: 700; }}
QPushButton#primary:hover {{ background: {ACCENT_DARK.name()}; }}
QProgressBar {{ border: none; border-radius: 5px; background: {LINE.name()}; height: 10px; }}
QProgressBar::chunk {{ border-radius: 5px; background: {ACCENT.name()}; }}
"""
