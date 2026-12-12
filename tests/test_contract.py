import json
import pathlib

import yaml
from openapi_spec_validator import validate

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_openapi_file_is_valid_30_and_matches_app():
    from app.main import app
    spec = yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8"))
    validate(spec)
    assert spec["openapi"].startswith("3.0")
    assert set(spec["paths"]) == set(app.openapi()["paths"])


def test_actor_files_parse():
    for name in ("actor.json", "input_schema.json"):
        json.loads((ROOT / ".actor" / name).read_text(encoding="utf-8"))
