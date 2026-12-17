# Global Cosmetic Compliance API

*by ClearLabel Labs / InventorINTP*

[![RapidAPI — free tier 100 requests/month](https://img.shields.io/badge/RapidAPI-Try%20free%20%C2%B7%20100%20req%2Fmo-0072FF?logo=rapid&logoColor=white)](https://rapidapi.com/inventorintp/api/global-cosmetic-compliance-api)

**▶ Try it on RapidAPI — free tier 100 requests/month, hosted and key-managed by RapidAPI:** <https://rapidapi.com/inventorintp/api/global-cosmetic-compliance-api>

### 30-second quickstart (RapidAPI — no deploy)

Subscribe to the free BASIC plan on [RapidAPI](https://rapidapi.com/inventorintp/api/global-cosmetic-compliance-api), copy your `x-rapidapi-key`, then run:

```bash
curl -s -X POST "https://global-cosmetic-compliance-api.p.rapidapi.com/v1/screen" \
  -H "content-type: application/json" \
  -H "x-rapidapi-host: global-cosmetic-compliance-api.p.rapidapi.com" \
  -H "x-rapidapi-key: YOUR_RAPIDAPI_KEY" \
  -d '{"ingredients":["Water","Butylphenyl Methylpropional","Chloroform","Phenoxyethanol"],"product_type":"leave_on"}'
```

```python
import requests

response = requests.post(
    "https://global-cosmetic-compliance-api.p.rapidapi.com/v1/screen",
    headers={
        "content-type": "application/json",
        "x-rapidapi-host": "global-cosmetic-compliance-api.p.rapidapi.com",
        "x-rapidapi-key": "YOUR_RAPIDAPI_KEY",
    },
    json={
        "ingredients": ["Water", "Butylphenyl Methylpropional", "Chloroform", "Phenoxyethanol"],
        "product_type": "leave_on",
    },
    timeout=60,
)
print(response.json()["verdict"])
# → "flagged"
```

**Plans**

| Plan | Price | Requests / month |
|---|---|---|
| BASIC | $0 | 100 |
| PRO | $19 | 2,000 |
| ULTRA | $79 | 15,000 |

Quotas are enforced per month with no overage fee: a request beyond the quota is refused until the next period. The free-tier backend runs on a Render instance that may sleep when idle, so the first call after a quiet period can take ~15–30 s; later calls are fast.


## One ingredient list, three regulators

A formula that sells in one market can be restricted in the next. The US, EU and Korea keep separate lists in separate formats and two languages. This API takes one INCI list and returns, per ingredient, what each jurisdiction's source says, with the rule number your regulatory team can open and check.

**Built for** cross-border beauty brands, K-beauty importers and distributors, contract manufacturers, and marketplace listing teams.

- One call for US rules, EU Annex II / III and Korea's Notice 2026-19 Annex 1 / 2
- Every finding carries its citation; every source reports whether it was actually checked
- Both annex tables are bundled and versioned, so a screened formula works with no key at all

> **Disclaimer.** This API provides automated screening / reference lookup only and does NOT constitute legal, regulatory, medical, or compliance advice. Absence of a match ('not found' / 'pass') does not guarantee legal compliance or absence of restrictions. Users are solely responsible for independent verification against official sources and qualified legal counsel.


## Run locally (self-host)

```bash
pip install -r requirements-dev.txt
pytest
uvicorn app.main:app --port 8000      # docs at /docs
```

| Item | Value |
|---|---|
| Health | `GET /health` |
| Main endpoint | `POST /v1/screen` |
| Spec | `openapi.yaml` (OpenAPI 3.0.3; regenerate with `python scripts/gen_openapi.py`) |
| Auth | Set `API_KEY` (header `X-API-Key`) or `RAPIDAPI_PROXY_SECRET`. **If neither is set the API is open.** |
| Config | See `.env.example` (export the variables; the file is not auto-loaded) |

data.go.kr issues an *Encoding* and a *Decoding* key: use the **Decoding** key.


**Apify:** `apify push` from this folder, then `python examples/call_actor.py <user>/<actor>`.
The Actor needs no key: both annex tables ship inside the image.

## Example

Captured from a live run on 2026-12-12. EU findings come from the bundled CosIng export (Commission last update 13/11/2026); Korea findings come from the bundled Notice 2026-19 extract.

Request:

```
POST /v1/screen
{
  "ingredients": [
    "Water",
    "Butylphenyl Methylpropional",
    "Chloroform",
    "Phenoxyethanol"
  ],
  "product_type": "leave_on"
}
```

Response:

```json
{
  "verdict": "flagged",
  "findings": [
    {
      "ingredient": "Butylphenyl Methylpropional",
      "jurisdiction": "EU",
      "severity": "prohibited",
      "rule": "Regulation (EC) 1223/2009 Annex II, ref 1666",
      "matched_name": "2-(4-tert-butylbenzyl) propionaldehyde",
      "conditions": {}
    },
    {
      "ingredient": "Butylphenyl Methylpropional",
      "jurisdiction": "KR",
      "severity": "restricted",
      "rule": "MFDS Notice No. 2026-19 (2026-03-18) Annex 2, item R0199",
      "matched_name": "부틸페닐메칠프로피오날",
      "conditions": {
        "limit": "0.14%",
        "section": "기타"
      }
    },
    {
      "ingredient": "Chloroform",
      "jurisdiction": "US",
      "severity": "prohibited",
      "rule": "21 CFR 700.18",
      "matched_name": "chloroform",
      "conditions": {}
    },
    {
      "ingredient": "Chloroform",
      "jurisdiction": "EU",
      "severity": "prohibited",
      "rule": "Regulation (EC) 1223/2009 Annex II, ref 366",
      "matched_name": "Chloroform",
      "conditions": {}
    },
    {
      "ingredient": "Chloroform",
      "jurisdiction": "KR",
      "severity": "prohibited",
      "rule": "MFDS Notice No. 2026-19 (2026-03-18) Annex 1, item P0763",
      "matched_name": "클로로포름",
      "conditions": {}
    },
    {
      "ingredient": "Phenoxyethanol",
      "jurisdiction": "KR",
      "severity": "restricted",
      "rule": "MFDS Notice No. 2026-19 (2026-03-18) Annex 2, item R0050",
      "matched_name": "페녹시에탄올",
      "conditions": {
        "limit": "1.0%",
        "section": "보존제 성분"
      }
    }
  ],
  "sources": [
    {
      "source": "FDA rules snapshot (21 CFR 700, 250.250, 74 subpart C)",
      "jurisdiction": "US",
      "status": "checked",
      "detail": "Curated snapshot; CI numbers other than four common dyes are not mapped.",
      "reference": "https://www.fda.gov/cosmetics/laws-regulations/prohibited-restricted-ingredients"
    },
    {
      "source": "EU CosIng annex export (c) European Union",
      "jurisdiction": "EU",
      "status": "checked",
      "detail": "Annex II: 13/11/2026; Annex III: 13/11/2026",
      "reference": "https://api.tech.ec.europa.eu/cosing20/1.0/api/annexes/II/export-csv"
    },
    {
      "source": "MFDS 화장품 안전기준 등에 관한 규정 (고시 제2026-19호) 별표 1·2",
      "jurisdiction": "KR",
      "status": "checked",
      "detail": "built-in extract: 1077 prohibited + 248 restricted entries",
      "reference": "https://www.mfds.go.kr/brd/m_211/view.do?seq=14956"
    }
  ],
  "ingredients_checked": 4,
  "product_type": "leave_on",
  "matching": "exact name / CAS match; botanical synonyms and group entries may be missed",
  "scope": "EU Annex II and III only (Annex IV-VI colourants, preservatives and UV filters are not checked). Korea: Annex 1 and Annex 2 of Notice 2026-19 are built in; the data.go.kr 15111772 dataset is an optional refresh and is only queried when configured.",
  "disclaimer": "This API provides automated screening / reference lookup only and does NOT constitute legal, regulatory, medical, or compliance advice. Absence of a match ('not found' / 'pass') does not guarantee legal compliance or absence of restrictions. Users are solely responsible for independent verification against official sources and qualified legal counsel.",
  "provider": "ClearLabel Labs / InventorINTP"
}
```
## Data sources and verification status (2026-12-12)

| Source | Origin | Status |
|---|---|---|
| EU Annex II / III | Official CosIng CSV export, `https://api.tech.ec.europa.eu/cosing20/1.0/api/annexes/{II|III}/export-csv` (c) European Union, reuse with attribution | **Live.** Both exports downloaded on 2026-12-12 (Commission last update 13/11/2026) and compared with the bundled files: Annex II 1,758 entries / Annex III 381 entries in both, byte-identical apart from the header date. The bundle was refreshed from the live export. |
| Korea | 「화장품 안전기준 등에 관한 규정」 고시 제2026-19호 (in force 2026-03-18), [MFDS](https://www.mfds.go.kr/brd/m_211/view.do?seq=14956) | **Bundled.** 1,077 Annex 1 (prohibited) + 248 Annex 2 (restricted) entries, extracted from the notice and compared with the published PDF (CAS sets equal) on 2026-12-11 — see `coverage.edition_check` and `verification/live-2026-12-12.md`. Spot checks: Hydroquinone → Annex 1 P1012, Chloroform → P0763, Phenoxyethanol 1.0% → R0050. |
| Korea, optional refresh | data.go.kr [15111772](https://www.data.go.kr/data/15111772/openapi.do) 화장품 사용제한 원료정보, operation `getCsmtcsUseRstrcInfoService` | **Not usable yet.** The account's key returns HTTP 403 `SERVICE_KEY_IS_NOT_REGISTERED_ERROR` — a separate 활용신청 (auto-approved at the development stage) is required. Only queried when `MFDS_RESTRICT_API_URL` + `DATA_GO_KR_SERVICE_KEY` are set. |
| US | Hand-curated from 21 CFR 700.11-700.23, 250.250 and 74 subpart C ([FDA](https://www.fda.gov/cosmetics/laws-regulations/prohibited-restricted-ingredients)) | Snapshot; 21 CFR 73 and 700.27 are not implemented. |

### Cross-check: Notice 2026-19 against EU Annex II / III

- **Annex 1 (1,077 entries) vs EU Annex II:** 1,019 entries carry a CAS number; 861 of those (84%) also appear in
  Annex II. The rest are Korea-specific prohibitions (e.g. Nitromethane 75-52-5, 1-Naphthol 90-15-3,
  2,7-Naphthalenediol 582-17-2), so the EU list cannot stand in for the Korean one.
- **Annex 2 (248 entries) vs EU Annex III:** 239 carry a CAS number; 134 (56%) appear in Annex III. The gap is
  structural: Korean Annex 2 also covers preservatives and UV filters, which the EU splits into Annexes V and VI
  (e.g. Glutaral, DMDZ Hydantoin, Diazolidinyl Urea are EU Annex V) — those annexes are not bundled here.
- Neither list is a subset of the other. That is the product's premise, and the response keeps the two
  jurisdictions separate rather than merging them.

## Known limitations

- EU Annex IV, V and VI are not checked (e.g. Homosalate, listed in Annex VI, returns no EU finding).
- Exact-name and CAS matching only. Group entries, botanical synonyms and concentration limits need human review.
- Korean Annex 2 rows are grouped by product type (보존제 성분 / 기타); several rows can apply to one
  ingredient, and each carries its own limit and note — read them together.
- Korean transliterations vary (히드로퀴논 vs 하이드로퀴논); pass the INCI English name or a CAS number when you can.
- Refresh EU data: `python -c "from app import engine; engine.refresh_eu('data_cache')"` then set `COSING_DATA_DIR=data_cache`.

## Disclaimer

This API provides automated screening / reference lookup only and does NOT constitute legal, regulatory, medical, or compliance advice. Absence of a match ('not found' / 'pass') does not guarantee legal compliance or absence of restrictions. Users are solely responsible for independent verification against official sources and qualified legal counsel.

Every response repeats this text in its `disclaimer` field.

---

## More regulatory APIs from ClearLabel Labs

| API | What it screens | RapidAPI |
|---|---|---|
| **Regulatory Data API** | Korea MFDS cosmetics + food recalls / inspection failures / enforcement, openFDA aesthetic devices, SEC EDGAR — REST + MCP | [Try free](https://rapidapi.com/inventorintp/api/regulatory-data-api) |
| **Global Cosmetic Compliance API** | Cosmetic ingredients across US, EU CosIng and Korea MFDS Notice 2026-19 | [Try free](https://rapidapi.com/inventorintp/api/global-cosmetic-compliance-api) |
| **Global Supplement Compliance API** | Supplement ingredients and disease claims (US FDA / EU / Korea) | [Try free](https://rapidapi.com/inventorintp/api/global-supplement-compliance-api) |
| **FDA MedSpa Device Warning API** | 510(k) clearances, MAUDE adverse events, recalls, warning letters | [Try free](https://rapidapi.com/inventorintp/api/fda-medspa-device-warning-api) |
| **US Healthcare HIPAA FTC Guard** | HIPAA PHI and FTC 16 CFR 465 pre-publication check for review replies and promotions | [Try free](https://rapidapi.com/inventorintp/api/us-healthcare-hipaa-ftc-guard) |
| **Global Sanctions KYB Bridge** | OFAC SDN, EU list, GLEIF LEI, Korea NTS/FSC registry | [Try free](https://rapidapi.com/inventorintp/api/global-sanctions-kyb-bridge) |
| **Korea Supplement Verify API** | 46,807 MFDS health-functional-food products | [Try free](https://rapidapi.com/inventorintp/api/korea-supplement-verify-api1) |
| **Korea Business Verify API** | NTS business registration status, single + batch (100) | [Try free](https://rapidapi.com/inventorintp/api/korea-business-verify-api) |

All are free to try (100 requests / month) and live on RapidAPI.
