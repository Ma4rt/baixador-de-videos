# -*- mode: python ; coding: utf-8 -*-
# Build:  .venv\Scripts\pyinstaller baixador.spec --noconfirm   (ou scripts\build.ps1, que também gera o .zip)
import shutil
import sys
from pathlib import Path

import imageio_ffmpeg
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

raiz = Path(SPECPATH)
bin_dir = raiz / "build" / "bin"
bin_dir.mkdir(parents=True, exist_ok=True)
# Nomes fixos: o yt-dlp procura "ffmpeg.exe"; o Deno vem do pacote "deno" do PyPI
shutil.copy2(imageio_ffmpeg.get_ffmpeg_exe(), bin_dir / "ffmpeg.exe")
deno = shutil.which("deno", path=str(Path(sys.prefix) / "Scripts"))
shutil.copy2(deno, bin_dir / "deno.exe")

datas = [
    (str(raiz / "baixador" / "ui"), "baixador/ui"),
    (str(bin_dir / "ffmpeg.exe"), "bin"),
    (str(bin_dir / "deno.exe"), "bin"),
    (str(raiz / "LICENSE"), "."),
    (str(raiz / "THIRD_PARTY.md"), "."),
]
datas += collect_data_files("yt_dlp_ejs")

a = Analysis(
    [str(raiz / "run.py")],
    pathex=[str(raiz)],
    datas=datas,
    hiddenimports=collect_submodules("yt_dlp_ejs"),
    excludes=["imageio_ffmpeg", "tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6", "gi", "cefpython3", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Baixador",
    console=False,
    icon=str(raiz / "assets" / "baixador.ico"),
    version=str(raiz / "assets" / "versao.txt"),
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Baixador", upx=False)

# Ao lado do Baixador.exe (não em _internal): o .NET lê a configuração do processo de <exe>.config.
shutil.copy2(raiz / "assets" / "Baixador.exe.config", Path(DISTPATH) / "Baixador" / "Baixador.exe.config")
