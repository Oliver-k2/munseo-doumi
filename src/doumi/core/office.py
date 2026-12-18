"""한글(hwp/hwpx)·파워포인트·워드·엑셀 문서를 PDF로 바꾼다.

PC에 설치된 한컴오피스 / MS 오피스를 뒤에서 조용히 실행해 "PDF로 저장"을 시키는 방식이다.
MS 오피스가 없으면 리브레오피스(설치되어 있을 때)를 대신 쓴다.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .context import UserError
from .files import EXCEL_EXT, HWP_EXT, PPT_EXT, WORD_EXT

IS_WINDOWS = sys.platform == "win32"


def _com_registered(prog_id: str) -> bool:
    if not IS_WINDOWS:
        return False
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id))
        return True
    except OSError:
        return False


def find_libreoffice() -> str | None:
    found = shutil.which("soffice")
    if found:
        return found
    for base in (r"C:\Program Files\LibreOffice", r"C:\Program Files (x86)\LibreOffice"):
        exe = Path(base) / "program" / "soffice.exe"
        if exe.exists():
            return str(exe)
    return None


def _hwp_security_modules() -> list[str]:
    """한글 자동화 보안 모듈이 등록되어 있으면 그 이름을 돌려준다(있으면 파일 접근 확인 창이 뜨지 않는다)."""
    import winreg

    names: list[str] = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HNC\HwpAutomation\Modules") as key:
            i = 0
            while True:
                try:
                    names.append(winreg.EnumValue(key, i)[0])
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return names


class OfficeSession:
    """여러 문서를 연달아 바꿀 때 프로그램을 한 번만 띄워 재사용한다. with 문으로 쓴다."""

    def __init__(self) -> None:
        self._hwp = None
        self._ppt = None
        self._ppt_owned = False
        self._word = None
        self._excel = None
        self._com_ready = False

    def __enter__(self) -> "OfficeSession":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------ 공통

    def _init_com(self) -> None:
        if not self._com_ready:
            import pythoncom

            pythoncom.CoInitialize()
            self._com_ready = True

    def convert(self, src: Path, dst: Path) -> Path:
        ext = src.suffix.lower()
        src, dst = src.resolve(), dst.resolve()
        if dst.exists():
            dst.unlink()
        try:
            if ext in HWP_EXT:
                self._hwp_to_pdf(src, dst)
            elif ext in PPT_EXT:
                self._ms_or_libre(src, dst, "PowerPoint.Application", self._ppt_to_pdf, "파워포인트")
            elif ext in WORD_EXT:
                self._ms_or_libre(src, dst, "Word.Application", self._word_to_pdf, "워드")
            elif ext in EXCEL_EXT:
                self._ms_or_libre(src, dst, "Excel.Application", self._excel_to_pdf, "엑셀")
            else:
                raise UserError(f"PDF로 바꿀 수 없는 형식이에요: {src.name}")
        except UserError:
            raise
        except Exception as exc:
            raise UserError(
                f"PDF로 바꾸지 못했어요: {src.name}\n"
                "파일이 다른 곳에서 열려 있거나, 암호가 걸려 있거나, 손상되었을 수 있어요."
            ) from exc
        if not dst.exists() or dst.stat().st_size == 0:
            raise UserError(f"PDF로 바꾸지 못했어요: {src.name}")
        return dst

    def _ms_or_libre(self, src: Path, dst: Path, prog_id: str, via_com, app_label: str) -> None:
        if _com_registered(prog_id):
            self._init_com()
            via_com(src, dst)
            return
        soffice = find_libreoffice()
        if soffice:
            _libreoffice_to_pdf(soffice, src, dst)
            return
        raise UserError(
            f"{src.name}을(를) 바꾸려면 MS 오피스({app_label})나 리브레오피스가 설치되어 있어야 해요."
        )

    # ------------------------------------------------------------ 한글

    def _hwp_to_pdf(self, src: Path, dst: Path) -> None:
        if not _com_registered("HWPFrame.HwpObject"):
            raise UserError(f"{src.name}을(를) 바꾸려면 한컴오피스 한글이 설치되어 있어야 해요.")
        self._init_com()
        if self._hwp is None:
            import win32com.client

            self._hwp = win32com.client.DispatchEx("HWPFrame.HwpObject")
            for name in _hwp_security_modules():
                try:
                    if self._hwp.RegisterModule("FilePathCheckDLL", name):
                        break
                except Exception:
                    continue
        hwp = self._hwp
        if not hwp.Open(str(src), "", "forceopen:true;versionwarning:false"):
            raise UserError(f"한글에서 파일을 열지 못했어요: {src.name}")
        try:
            saved = hwp.SaveAs(str(dst), "PDF", "")
            if not saved or not dst.exists():
                # 일부 버전은 SaveAs 대신 전용 동작으로만 PDF를 만든다.
                action = hwp.CreateAction("FileSaveAsPdf")
                pset = action.CreateSet()
                action.GetDefault(pset)
                pset.SetItem("FileName", str(dst))
                pset.SetItem("Format", "PDF")
                action.Execute(pset)
        finally:
            hwp.Clear(1)  # 저장하지 않고 닫기

    # ------------------------------------------------------------ MS 오피스

    def _ppt_to_pdf(self, src: Path, dst: Path) -> None:
        if self._ppt is None:
            import win32com.client

            self._ppt = win32com.client.DispatchEx("PowerPoint.Application")
            # 파워포인트는 창이 하나뿐이라, 사용자가 이미 쓰고 있었다면 끝나고 종료하지 않는다.
            self._ppt_owned = self._ppt.Presentations.Count == 0
        deck = self._ppt.Presentations.Open(str(src), True, False, False)  # 읽기 전용, 창 없이
        try:
            deck.SaveAs(str(dst), 32)  # 32 = ppSaveAsPDF
        finally:
            deck.Close()

    def _word_to_pdf(self, src: Path, dst: Path) -> None:
        if self._word is None:
            import win32com.client

            self._word = win32com.client.DispatchEx("Word.Application")
            self._word.Visible = False
            self._word.DisplayAlerts = 0
        doc = self._word.Documents.Open(str(src), False, True, False)  # 변환 확인 X, 읽기 전용, 최근 목록 X
        try:
            doc.ExportAsFixedFormat(str(dst), 17)  # 17 = wdExportFormatPDF
        finally:
            doc.Close(False)

    def _excel_to_pdf(self, src: Path, dst: Path) -> None:
        if self._excel is None:
            import win32com.client

            self._excel = win32com.client.DispatchEx("Excel.Application")
            self._excel.Visible = False
            self._excel.DisplayAlerts = False
        book = self._excel.Workbooks.Open(str(src), 0, True)  # 링크 갱신 X, 읽기 전용
        try:
            book.ExportAsFixedFormat(0, str(dst))  # 0 = xlTypePDF
        finally:
            book.Close(False)

    # ------------------------------------------------------------ 정리

    def close(self) -> None:
        for app in (self._hwp, self._word, self._excel):
            if app is not None:
                try:
                    app.Quit()
                except Exception:
                    pass
        if self._ppt is not None and self._ppt_owned:
            try:
                if self._ppt.Presentations.Count == 0:
                    self._ppt.Quit()
            except Exception:
                pass
        self._hwp = self._ppt = self._word = self._excel = None
        if self._com_ready:
            import pythoncom

            pythoncom.CoUninitialize()
            self._com_ready = False


def _libreoffice_to_pdf(soffice: str, src: Path, dst: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="doumi_lo_") as tmp:
        flags = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
            check=True,
            timeout=300,
            creationflags=flags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        made = Path(tmp) / f"{src.stem}.pdf"
        if not made.exists():
            raise UserError(f"리브레오피스가 PDF를 만들지 못했어요: {src.name}")
        shutil.move(str(made), str(dst))


def availability() -> dict[str, bool]:
    """어떤 문서 프로그램을 쓸 수 있는지. 설정 화면에서 안내용으로 쓴다."""
    return {
        "한컴오피스 한글": _com_registered("HWPFrame.HwpObject"),
        "파워포인트": _com_registered("PowerPoint.Application"),
        "워드": _com_registered("Word.Application"),
        "엑셀": _com_registered("Excel.Application"),
        "리브레오피스": find_libreoffice() is not None,
    }
