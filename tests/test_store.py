"""The Microsoft Store package's description of the app (the package itself is
made and tested on Windows by the Installers workflow)."""

import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("make_msix", ROOT / "packaging" / "windows" / "make_msix.py")
NS = {"a": "http://schemas.microsoft.com/appx/manifest/foundation/windows10"}


@pytest.fixture
def msix():
    pytest.importorskip("tomllib")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manifest_carries_the_identity(msix):
    who = json.loads((ROOT / "packaging" / "windows" / "store.json").read_text()) | {
        "identity_name": "12345Some.LocalSort", "publisher": 'CN=ABC, O="A & B"'}
    root = ET.fromstring(msix.manifest(who, "0.17.0"))
    identity = root.find("a:Identity", NS)
    assert identity.attrib["Publisher"] == 'CN=ABC, O="A & B"' and identity.attrib["Version"] == "0.17.0.0"
    assert root.find("a:Properties/a:PublisherDisplayName", NS).text == who["publisher_display_name"]
    assert root.find("a:Applications/a:Application", NS).attrib["Executable"] == "app\\LocalSort.exe"


def test_store_versions_have_four_numbers(msix):
    with pytest.raises(SystemExit):
        msix.store_version("0.18.0rc1")


def test_icons(msix, tmp_path, monkeypatch):
    from PIL import Image

    Image.new("RGBA", (512, 512), (200, 0, 0, 255)).save(tmp_path / "localsort.png")
    monkeypatch.setattr(msix, "BUILD", tmp_path)
    msix.assets(tmp_path / "Assets")
    assert Image.open(tmp_path / "Assets" / "Wide310x150Logo.scale-200.png").size == (620, 300)
    assert Image.open(tmp_path / "Assets" / "Square44x44Logo.targetsize-24_altform-unplated.png").size == (24, 24)
