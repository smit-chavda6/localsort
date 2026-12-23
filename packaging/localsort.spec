# PyInstaller recipe for the packaged app (run from the repository root):
#   python packaging/make_icon.py && python packaging/fetch_models.py
#   pyinstaller packaging/localsort.spec
# Builds dist/LocalSort/ with two programs sharing one set of files:
#   LocalSort(.exe)       the window (no console)
#   localsort-cli(.exe)   the same app's command line
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).parent
BUILD = ROOT / "packaging" / "build"
WIN = sys.platform == "win32"
sys.path.insert(0, str(ROOT / "packaging"))
from make_licenses import gather  # noqa: E402

gather(BUILD / "licenses")

datas = [
    (str(ROOT / "localsort" / "web"), "localsort/web"),
    (str(ROOT / "localsort" / "data"), "localsort/data"),  # folder words, map, places, best shot
    (str(BUILD / "licenses"), "licenses"),  # everyone's licence texts travel with the app
    (str(BUILD / "models"), "models"),  # the model that sorts: no download needed
]
# OCR models and settings; it also imports its parts from their folder by name.
datas += collect_data_files("rapidocr_onnxruntime", include_py_files=True)
datas += collect_data_files("webview")
binaries = collect_dynamic_libs("onnxruntime")
hiddenimports = (
    collect_submodules("localsort")
    + collect_submodules("webview")
    + ["pillow_heif", "cryptography.hazmat.primitives.kdf.scrypt"]
    # Used by the OCR package, which PyInstaller can't follow (it imports by path).
    + ["pyclipper", "shapely", "shapely.geometry", "yaml", "six"]
)
excludes = ["tkinter", "matplotlib", "pytest", "IPython", "torch", "tensorflow"]
if WIN:
    excludes += ["PyQt6", "PyQt5", "PySide6", "qtpy", "gi"]
else:
    hiddenimports += ["qtpy", "PyQt6.QtWebEngineWidgets", "PyQt6.QtWebEngineCore",
                      "PyQt6.QtWebChannel", "PyQt6.QtNetwork"]
    excludes += ["gi", "PyQt5", "PySide6", "clr", "pythonnet"]

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
if not WIN:
    # The window only needs Qt's web view. Leave out the Qt parts nothing links
    # to (3D, QML controls, multimedia...), QML files, and the translations of
    # Qt's own dialogs (the screen is LocalSort's own). Saves about 300 MB.
    import re

    UNUSED_QT = re.compile(
        r"libQt6(Quick3D|QuickControls2|QuickDialogs2|QuickEffects|QuickLayouts|QuickParticles"
        r"|QuickShapes|QuickTemplates2|QuickTest|QuickTimeline|QuickVectorImage|Multimedia"
        r"|RemoteObjects|Sensors|SpatialAudio|ShaderTools|StateMachine|Test|TextToSpeech"
        r"|WebChannelQuick|WebEngineQuick|WebSockets|Concurrent|QmlCore|PositioningQuick)")

    def keep(entry):
        dest = entry[0].replace("\\", "/")
        name = dest.rsplit("/", 1)[-1]
        if UNUSED_QT.match(name):
            return False
        if "PyQt6/Qt6/qml/" in dest:
            return False
        if "PyQt6/Qt6/translations/" in dest:
            # Chromium's own messages: keep English only.
            return dest.endswith("qtwebengine_locales/en-US.pak")
        return True

    a.binaries = [b for b in a.binaries if keep(b)]
    a.datas = [d for d in a.datas if keep(d)]

pyz = PYZ(a.pure)
icon = str(BUILD / ("localsort.ico" if WIN else "localsort.png"))

window = EXE(pyz, a.scripts, [], exclude_binaries=True, name="LocalSort",
             console=False, icon=icon, upx=False)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="localsort-cli",
          console=True, icon=icon, upx=False)
COLLECT(window, cli, a.binaries, a.datas, name="LocalSort", upx=False)
