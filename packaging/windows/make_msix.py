"""Make the Microsoft Store package from dist/LocalSort (run on Windows).

    python packaging/windows/make_msix.py          dist/LocalSort-Store.msix
    python packaging/windows/make_msix.py --test   the same with a test identity

store.json holds the app's identity from Partner Center ("Product identity").
The package isn't signed: Microsoft signs it when it's published. Without an
identity yet, only --test works.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from xml.sax.saxutils import quoteattr

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent.parent
BUILD = ROOT / "packaging" / "build"
LAYOUT = BUILD / "msix"
TEST = {"identity_name": "LocalSort.Test", "publisher": "CN=LocalSort Test"}

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
         xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
         xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
         IgnorableNamespaces="uap rescap">
  <Identity Name={identity_name} Publisher={publisher} Version={version} ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>{name_text}</DisplayName>
    <PublisherDisplayName>{publisher_text}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>
  <Resources><Resource Language="en-US" /></Resources>
  <Applications>
    <Application Id="LocalSort" Executable="app\\LocalSort.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName={display_name} Description="Sorts your photos into folders on your own computer"
                          BackgroundColor="transparent" Square150x150Logo="Assets\\Square150x150Logo.png"
                          Square44x44Logo="Assets\\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Assets\\Wide310x150Logo.png" />
      </uap:VisualElements>
    </Application>
  </Applications>
  <Capabilities><rescap:Capability Name="runFullTrust" /></Capabilities>
</Package>
"""


def picture(size: tuple[int, int], fill: float) -> Image.Image:
    """The icon in the middle of a clear picture, taking up `fill` of its height."""
    icon = Image.open(BUILD / "localsort.png").convert("RGBA")
    side = max(1, round(min(size) * fill))
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(icon.resize((side, side), Image.LANCZOS), ((size[0] - side) // 2, (size[1] - side) // 2))
    return out


def assets(folder: Path) -> None:
    folder.mkdir(parents=True)
    for name, (w, h), fill in (("Square150x150Logo", (150, 150), 0.66), ("Wide310x150Logo", (310, 150), 0.66),
                               ("Square44x44Logo", (44, 44), 1), ("StoreLogo", (50, 50), 1)):
        for scale in (100, 200):
            size = (w * scale // 100, h * scale // 100)
            picture(size, fill).save(folder / f"{name}.scale-{scale}.png")
    for px in (16, 24, 32, 48, 256):  # taskbar and Start list, without a coloured plate behind
        for kind in ("", "_altform-unplated", "_altform-lightunplated"):
            picture((px, px), 1).save(folder / f"Square44x44Logo.targetsize-{px}{kind}.png")


def store_version(version: str) -> str:
    """Four numbers; the Store keeps the last one for itself (0)."""
    numbers = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if not numbers:
        raise SystemExit(f"The Store needs a version like 1.2.3, not {version}")
    return version + ".0"


def manifest(who: dict, version: str) -> str:
    from xml.sax.saxutils import escape

    return MANIFEST.format(version=quoteattr(store_version(version)), name_text=escape(who["display_name"]),
                           publisher_text=escape(who["publisher_display_name"]),
                           **{k: quoteattr(who[k]) for k in ("identity_name", "publisher", "display_name")})


def tool(name: str) -> str:
    kits = Path(os.environ["ProgramFiles(x86)"]) / "Windows Kits" / "10" / "bin"
    found = sorted(kits.glob(f"10.*/x64/{name}.exe"), key=lambda p: [int(n) for n in p.parts[-3].split(".")])
    if not found:
        raise SystemExit(f"{name}.exe not found: install the Windows SDK")
    return str(found[-1])


def main() -> None:
    test = "--test" in sys.argv
    who = json.loads((ROOT / "packaging" / "windows" / "store.json").read_text(encoding="utf-8"))
    if test:
        who |= TEST
    elif not (who["identity_name"] and who["publisher"]):
        raise SystemExit("Fill in packaging/windows/store.json from Partner Center first (Product identity).")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    shutil.rmtree(LAYOUT, ignore_errors=True)
    assets(LAYOUT / "Assets")
    (LAYOUT / "AppxManifest.xml").write_text(manifest(who, version), encoding="utf-8")
    # Index the pictures before the app is added: nothing else needs an index.
    config = BUILD / "priconfig.xml"
    subprocess.run([tool("makepri"), "createconfig", "/cf", config, "/dq", "en-US", "/o"], check=True)
    subprocess.run([tool("makepri"), "new", "/pr", LAYOUT, "/cf", config, "/of", LAYOUT / "resources.pri",
                    "/mn", LAYOUT / "AppxManifest.xml", "/o"], check=True)
    shutil.copytree(ROOT / "dist" / "LocalSort", LAYOUT / "app")
    out = ROOT / "dist" / ("LocalSort-Test.msix" if test else "LocalSort-Store.msix")
    subprocess.run([tool("makeappx"), "pack", "/d", LAYOUT, "/p", out, "/o"], check=True, stdout=subprocess.DEVNULL)
    # Read it back: what's inside must be exactly what Partner Center expects.
    import zipfile

    with zipfile.ZipFile(out) as z:
        inside = z.read("AppxManifest.xml").decode("utf-8")
        names = set(z.namelist())
    for part in (who["identity_name"], who["publisher"], who["publisher_display_name"], store_version(version)):
        assert part in inside, f"{part} is missing from the package"
    assert {"app/LocalSort.exe", "resources.pri"} <= names, "the package is incomplete"
    shutil.rmtree(LAYOUT, ignore_errors=True)
    print(out, f"{out.stat().st_size / 1e6:.0f} MB", "for", who["identity_name"], version)


if __name__ == "__main__":
    main()
