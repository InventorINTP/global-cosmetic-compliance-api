import httpx
import pytest
from fastapi.testclient import TestClient

from app import engine
from app.common import SourceError, make_client
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in ("MFDS_RESTRICT_API_URL", "DATA_GO_KR_SERVICE_KEY", "MFDS_CSV_PATH", "COSING_DATA_DIR",
                 "API_KEY", "RAPIDAPI_PROXY_SECRET"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RETRY_SLEEP", "0")
    engine.cache._data.clear()


def mock(handler):
    return make_client(httpx.MockTransport(handler))


def mfds_env(monkeypatch):
    monkeypatch.setenv("MFDS_RESTRICT_API_URL", "https://apis.data.go.kr/mock")
    monkeypatch.setenv("DATA_GO_KR_SERVICE_KEY", "SECRETKEY")


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_annex_ii_prohibited_from_real_export():
    findings, status = engine.check_eu("Hydroquinone")
    assert any(f["severity"] == "prohibited" and "Annex II" in f["rule"] for f in findings)
    assert status["status"] == "checked"


def test_annex_iii_by_name_has_conditions():
    findings, _ = engine.check_eu("Salicylic Acid")
    assert any("Annex III" in f["rule"] and f["conditions"] for f in findings)


def test_us_prohibited():
    out = engine.screen(["Chloroform"])
    assert any(f["jurisdiction"] == "US" and f["rule"] == "21 CFR 700.18" for f in out["findings"])
    assert out["verdict"] == "flagged"


def test_aerosol_context():
    assert engine.check_us("Vinyl chloride", "rinse_off")[0] == []
    assert engine.check_us("Vinyl chloride", "aerosol")[0][0]["severity"] == "prohibited"


def test_colors():
    assert engine.check_color("D&C Red No. 36", "lip")[0]["conditions"]["note"].startswith("Lip")
    assert engine.check_color("FD&C Red No. 2", "lip")[0]["severity"] == "high"
    assert engine.check_color("CI 42090", "eye_area") == []


def test_clean_formula_is_no_match_only_when_every_source_is_checked():
    out = engine.screen(["Water"])
    assert out["findings"] == [] and out["verdict"] == "no_match"
    kr = [s for s in out["sources"] if s["jurisdiction"] == "KR"]
    assert kr and all(s["status"] == "checked" for s in kr) and "2026-19" in kr[0]["source"]


def test_kr_notice_annex1_and_annex2():
    prohibited = engine.check_kr_notice("Hydroquinone")
    assert prohibited and prohibited[0]["severity"] == "prohibited" and "Annex 1" in prohibited[0]["rule"]
    restricted = engine.check_kr_notice("Phenoxyethanol")
    assert restricted and restricted[0]["severity"] == "restricted" and "1.0%" in restricted[0]["conditions"]["limit"]
    assert engine.check_kr_notice("Water") == []


def test_kr_api_mock_match(monkeypatch):
    mfds_env(monkeypatch)
    body = {"body": {"totalCount": 1, "items": [{"ENG": "Examplol", "CAS": "1111-11-1"}]}}
    out = engine.screen(["Examplol"], client=mock(lambda r: httpx.Response(200, json=body)))
    assert [f["jurisdiction"] for f in out["findings"]] == ["KR"]
    assert out["verdict"] == "review"


def test_kr_error_is_reported_without_key(monkeypatch):
    mfds_env(monkeypatch)
    out = engine.screen(["Water"], client=mock(lambda r: httpx.Response(500)))
    assert "SECRETKEY" not in str(out)
    assert out["sources"][-1]["status"] == "error" and out["sources"][-1]["jurisdiction"] == "KR"
    assert out["verdict"] == "incomplete"


def test_kr_partial_dataset_rejected(monkeypatch):
    mfds_env(monkeypatch)

    def handler(request):
        page = request.url.params["pageNo"]
        items = [{"ENG": "A-one"}] if page == "1" else []
        return httpx.Response(200, json={"body": {"totalCount": 9, "items": items}})

    with pytest.raises(SourceError):
        engine.download_mfds(mock(handler))


def test_kr_csv(monkeypatch, tmp_path):
    path = tmp_path / "kr.csv"
    path.write_text("name,cas\nExamplol,1111-11-1\n", encoding="utf-8")
    monkeypatch.setenv("MFDS_CSV_PATH", str(path))
    assert engine.screen(["1111-11-1"])["findings"][0]["jurisdiction"] == "KR"


def test_refresh_rejects_bad_export(tmp_path):
    with pytest.raises(SourceError):
        engine.refresh_eu(str(tmp_path), mock(lambda r: httpx.Response(200, text="<html>nope</html>")))
    assert list(tmp_path.iterdir()) == []


def test_auth_and_validation(monkeypatch):
    monkeypatch.setenv("API_KEY", "k")
    assert client.post("/v1/screen", json={"ingredients": ["Water"]}).status_code == 401
    ok = client.post("/v1/screen", json={"ingredients": ["Water"]}, headers={"X-API-Key": "k"})
    assert ok.status_code == 200
    assert client.post("/v1/screen", json={"ingredients": []}, headers={"X-API-Key": "k"}).status_code == 422


def test_blank_input_is_rejected_and_cas_is_exact():
    assert client.post("/v1/screen", json={"ingredients": ["  "]}).status_code == 422
    assert engine.check_us("175-01-4", "aerosol")[0] == []
