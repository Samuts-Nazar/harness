# PyInstaller: `pyinstaller packaging/harness.spec` from the project folder makes dist/Harness/
from PyInstaller.utils.hooks import collect_submodules

project = SPECPATH + "/.."
a = Analysis(
    [SPECPATH + "/run_app.py"], pathex=[project],
    datas=[(project + "/app/static", "app/static"), (project + "/worlds", "worlds")],
    hiddenimports=[m for p in ("app", "harness") for m in collect_submodules(p) if ".tests" not in m],
    excludes=["pytest", "tkinter", "PIL"])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Harness", console=False, upx=False,
          icon=SPECPATH + "/app.ico")
COLLECT(exe, a.binaries, a.datas, name="Harness", upx=False)
