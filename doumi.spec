# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 설정: dist/문서도우미.exe 한 개로 묶는다.  (실행: build.ps1)
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], ["win32timezone"]
for package in ("pypdfium2_raw", "pillow_heif"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    ["src/doumi/__main__.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "PyInstaller"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="문서도우미",
    icon="assets/icon.ico",
    console=False,
    upx=False,
)
