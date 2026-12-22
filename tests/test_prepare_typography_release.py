import hashlib
import json

import pytest

from scripts.prepare_typography_release import prepare


@pytest.mark.parametrize("include_adobe", [False, True])
def test_prepare_scopes_catalog_and_hashes(tmp_path, include_adobe):
    source = tmp_path / "source"
    source.mkdir()
    (source / "manifest.json").write_text(json.dumps({"seed": 42, "sha256": {}}))
    (source / "adobe_catalog.parquet").write_bytes(b"catalog")
    (source / "schema").mkdir()
    (source / "schema/adobe_catalog.json").write_text("{}")
    (source / "cases.parquet").write_bytes(b"cases")
    output = tmp_path / "release"
    prepare(source, output, "1.0.0-rc.2", include_adobe)
    assert (output / "adobe_catalog.parquet").exists() == include_adobe
    assert (output / "schema/adobe_catalog.json").exists() == include_adobe
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["version"] == "1.0.0-rc.2"
    for name, digest in manifest["sha256"].items():
        assert hashlib.sha256((output / name).read_bytes()).hexdigest() == digest
    with pytest.raises(ValueError):
        prepare(source, output, "1.0.0-rc.2", include_adobe)


def test_prepare_rejects_nested_output(tmp_path):
    with pytest.raises(ValueError):
        prepare(tmp_path, tmp_path / "nested", "test")
