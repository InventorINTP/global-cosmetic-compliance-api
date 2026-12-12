"""Regenerate openapi.yaml (OpenAPI 3.0.3) from the FastAPI app: python scripts/gen_openapi.py"""
import pathlib
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.main import app  # noqa: E402


def to_30(node):
    if isinstance(node, list):
        return [to_30(n) for n in node]
    if not isinstance(node, dict):
        return node
    node = {k: to_30(v) for k, v in node.items()}
    variants = node.get("anyOf")
    if variants and {"type": "null"} in variants:
        rest = [v for v in variants if v != {"type": "null"}]
        del node["anyOf"]
        if len(rest) == 1:
            if "$ref" in rest[0]:
                node["allOf"] = rest
            else:
                node.update(rest[0])
        else:
            node["anyOf"] = rest
        node["nullable"] = True
    if isinstance(node.get("examples"), list) and "type" in node:
        node["example"] = node.pop("examples")[0]
    if "const" in node:
        node["enum"] = [node.pop("const")]
    return node


def build():
    spec = to_30(app.openapi())
    spec["openapi"] = "3.0.3"
    spec["components"].setdefault("securitySchemes", {})["ApiKeyAuth"] = {
        "type": "apiKey", "in": "header", "name": "X-API-Key"}
    for path, operations in spec["paths"].items():
        for op in operations.values():
            op["parameters"] = [p for p in op.get("parameters", [])
                                if p["name"].lower() not in ("x-api-key", "x-rapidapi-proxy-secret")]
            if not op["parameters"]:
                del op["parameters"]
            if path.startswith("/v1/"):
                op["security"] = [{"ApiKeyAuth": []}]
                op["responses"]["401"] = {"description": "Missing or invalid API key"}
    spec["servers"] = [{"url": "http://localhost:8000", "description": "Replace with your deployment URL"}]
    return spec


if __name__ == "__main__":
    pathlib.Path("openapi.yaml").write_text(yaml.safe_dump(build(), sort_keys=False, allow_unicode=True))
