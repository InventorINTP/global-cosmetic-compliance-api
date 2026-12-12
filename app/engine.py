"""US (FDA regulations) + EU (CosIng Annex II/III) + KR (MFDS) ingredient screening."""
from __future__ import annotations

import csv
import io
import json
import os
import pathlib
import re

import httpx

from .common import SourceError, TTLCache, envelope, fetch, json_of, make_client, norm, source

DATA = pathlib.Path(__file__).parent / "data"
COSING_EXPORT = "https://api.tech.ec.europa.eu/cosing20/1.0/api/annexes/{annex}/export-csv"
FDA_PAGE = "https://www.fda.gov/cosmetics/laws-regulations/prohibited-restricted-ingredients"
CFR74 = "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-74/subpart-C"
MFDS_NOTICE = "MFDS Notice No. 2026-19 (2026-03-18)"
MFDS_NOTICE_URL = "https://www.mfds.go.kr/brd/m_211/view.do?seq=14956"
KR_NOTICE_FILE = DATA / "mfds_2026_19.json"
MFDS_REF = "https://www.data.go.kr/data/15111772/openapi.do"
CAS = re.compile(r"\b\d{2,7}-\d{2}-\d\b")
cache = TTLCache()


# ---------------------------------------------------------------- EU
def _split_names(cell: str) -> list[str]:
    return [p for p in re.split(r"\s+/\s+|;|,\s+|(?<=[A-Za-z)]{3}),(?=[A-Z]{3})", cell or "") if p.strip()]


def _clean_chemical(name: str) -> str:
    name = re.sub(r"\(INN\)|\(\*+\)", "", name)
    name = re.split(r",?\s+with (?:the )?exception\b", name, flags=re.I)[0]
    return re.sub(r",?\s+(and|&)\s+(its|their)\s+.*$", "", name, flags=re.I).strip()


def parse_annex(text: str, annex: str) -> dict:
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    updated = next((c.split(":", 1)[1].strip() for r in rows[:6] for c in r if c.startswith("Last update")), "unknown")
    start = next((i for i, r in enumerate(rows) if r and r[0] == "Reference Number"), None)
    if start is None:
        raise SourceError("unexpected CosIng export format")
    header, names, cas = rows[start], {}, {}
    for raw in rows[start + 1:]:
        rec = dict(zip(header, raw))
        if not rec.get("Reference Number"):
            continue
        entry = {
            "annex": annex, "ref": rec["Reference Number"],
            "name": rec.get("Chemical name / INN", "").strip(),
            "product_type": rec.get("Product Type, body parts", "").strip(),
            "max_concentration": rec.get("Maximum concentration in ready for use preparation", "").strip(),
            "conditions": rec.get("Wording of conditions of use and warnings", "").strip(),
        }
        candidates = [entry["name"], _clean_chemical(entry["name"])]
        for column in ("Name of Common Ingredients Glossary", "Identified INGREDIENTS or substances e.g."):
            candidates += _split_names(rec.get(column, ""))
        for candidate in candidates:
            if len(norm(candidate)) > 2:
                names.setdefault(norm(candidate), {})[entry["ref"]] = entry
        for number in CAS.findall(rec.get("CAS Number", "")):
            cas.setdefault(number, {})[entry["ref"]] = entry
    if not names:
        raise SourceError("CosIng export contained no entries")
    return {"annex": annex, "updated": updated, "names": names, "cas": cas}


def load_annex(annex: str) -> dict:
    """Bundled official export, or a fresher copy in COSING_DATA_DIR (see refresh_eu)."""
    folder = pathlib.Path(os.getenv("COSING_DATA_DIR") or DATA)
    path = folder / f"annex_{annex}.csv"
    return cache.get(f"eu:{path}", lambda: parse_annex(path.read_text(encoding="utf-8-sig"), annex))


def refresh_eu(target: str, client: httpx.Client | None = None) -> list[str]:
    client = client or make_client()
    texts = {}
    for annex in ("II", "III"):
        texts[annex] = fetch(client, "GET", COSING_EXPORT.format(annex=annex)).text
        parse_annex(texts[annex], annex)  # validate both before writing either
    pathlib.Path(target).mkdir(parents=True, exist_ok=True)
    for annex, text in texts.items():
        (pathlib.Path(target) / f"annex_{annex}.csv").write_text(text, encoding="utf-8")
    cache._data.clear()
    return sorted(texts)


def check_eu(ingredient: str) -> tuple[list[dict], dict]:
    findings, key, numbers = [], norm(ingredient), CAS.findall(ingredient)
    bare = norm(CAS.sub("", ingredient))
    updated = []
    for annex in ("II", "III"):
        data = load_annex(annex)
        updated.append(f"Annex {annex}: {data['updated']}")
        hits = dict(data["names"].get(key, {}))
        hits.update(data["names"].get(bare, {}))
        for number in numbers:
            hits.update(data["cas"].get(number, {}))
        for entry in hits.values():
            findings.append({
                "ingredient": ingredient, "jurisdiction": "EU",
                "severity": "prohibited" if annex == "II" else "restricted",
                "rule": f"Regulation (EC) 1223/2009 Annex {annex}, ref {entry['ref']}",
                "matched_name": entry["name"],
                "conditions": {k: entry[k] for k in ("product_type", "max_concentration", "conditions") if entry[k]},
            })
    return findings, source("EU CosIng annex export (c) European Union", "EU", "checked",
                            "; ".join(updated), COSING_EXPORT.format(annex="II"))


# ---------------------------------------------------------------- US
US_RULES = [
    # names, cas, severity, citation, note, product context needed
    (["bithionol"], ["97-18-7"], "prohibited", "21 CFR 700.11", "", None),
    (["mercury", "thimerosal", "thiomersal", "phenylmercuric acetate", "phenylmercuric borate",
      "mercurous chloride", "ammoniated mercury"], ["7439-97-6", "54-64-8", "62-38-4"], "restricted",
     "21 CFR 700.13", "Only trace levels, or up to 65 ppm Hg as eye-area preservative under stated conditions.", None),
    (["vinyl chloride"], ["75-01-4"], "prohibited", "21 CFR 700.14", "Prohibition applies to aerosol products.", "aerosol"),
    (["metabromsalan", "dibromsalan", "tribromsalan", "tetrachlorosalicylanilide"], [], "prohibited",
     "21 CFR 700.15", "Halogenated salicylanilides.", None),
    (["zirconium", "aluminum zirconium tetrachlorohydrex gly"], [], "restricted", "21 CFR 700.16",
     "Zirconium-containing complexes are prohibited in aerosol products.", "aerosol"),
    (["chloroform"], ["67-66-3"], "prohibited", "21 CFR 700.18", "", None),
    (["methylene chloride", "dichloromethane"], ["75-09-2"], "prohibited", "21 CFR 700.19", "", None),
    (["chlorofluorocarbon", "dichlorodifluoromethane", "trichlorofluoromethane"], ["75-71-8", "75-69-4"],
     "prohibited", "21 CFR 700.23", "Propellant use in domestic aerosol cosmetics.", "aerosol"),
    (["hexachlorophene"], ["70-30-4"], "restricted", "21 CFR 250.250",
     "Max 0.1% under stated conditions; not for mucous membranes.", None),
]
# 21 CFR 74 subpart C (synthetic colour additives for cosmetics)
EXTERNAL = {("d&c", "black", "2"), ("d&c", "black", "3")}
CERTIFIED = {
    "d&c black": "2 3", "fd&c blue": "1", "d&c blue": "4", "d&c brown": "1", "fd&c green": "3",
    "d&c green": "5 6 8", "d&c orange": "4 5 10 11", "fd&c red": "4 40",
    "d&c red": "6 7 17 21 22 27 28 30 31 33 34 36", "d&c violet": "2", "ext d&c violet": "2",
    "fd&c yellow": "5 6", "d&c yellow": "7 8 10 11", "ext d&c yellow": "7",
}
EXTERNAL_ONLY = {"d&c blue 4", "d&c brown 1", "d&c green 6", "d&c green 8", "d&c orange 4", "d&c orange 10",
                 "d&c orange 11", "fd&c red 4", "d&c red 17", "d&c red 31", "d&c red 34", "d&c violet 2",
                 "ext d&c violet 2", "d&c yellow 7", "ext d&c yellow 7", "d&c yellow 8", "d&c yellow 11"}
LIP_LIMIT = {"d&c orange 5": "5.0%", "d&c red 33": "3%", "d&c red 36": "3%"}
EYE_OK = {"d&c black 2", "d&c black 3", "fd&c blue 1", "d&c green 5", "fd&c red 40", "fd&c yellow 5"}
CI_ALIASES = {"ci 19140": "FD&C Yellow No. 5", "ci 15985": "FD&C Yellow No. 6",
              "ci 42090": "FD&C Blue No. 1", "ci 16035": "FD&C Red No. 40"}
COLOR = re.compile(r"\b(ext\.?\s+)?(fd\s*&\s*c|d\s*&\s*c)\s+(black|blue|brown|green|orange|red|violet|yellow)"
                   r"\s*(?:no\.?\s*)?(\d{1,2})\b", re.I)


def check_color(ingredient: str, product_type: str) -> list[dict]:
    text = CI_ALIASES.get(norm(ingredient), ingredient)
    found = []
    for ext, family, hue, number in COLOR.findall(text):
        prefix = ("ext " if ext else "") + re.sub(r"\s", "", family.lower())
        name = f"{prefix} {hue.lower()} {number}"
        base = {"ingredient": ingredient, "jurisdiction": "US", "matched_name": name}
        if number not in CERTIFIED.get(f"{prefix} {hue.lower()}", "").split():
            found.append({**base, "severity": "high", "rule": "21 CFR 74 subpart C",
                          "conditions": {"note": "Not listed for cosmetics in subpart C. Verify status before sale."}})
            continue
        notes = []
        if name in EXTERNAL_ONLY:
            notes.append("Listed for externally applied cosmetics only.")
        if name in LIP_LIMIT and product_type == "lip":
            notes.append(f"Lip products: total colour limit {LIP_LIMIT[name]}.")
        if product_type == "eye_area" and name not in EYE_OK:
            notes.append("No eye-area permission recorded for this colour; verify under 21 CFR 70.5.")
        if product_type == "lip" and name in EXTERNAL_ONLY:
            notes.append("Lip use conflicts with external-only listing.")
        if notes:
            found.append({**base, "severity": "restricted", "rule": "21 CFR 74 subpart C",
                          "conditions": {"note": " ".join(notes)}})
    return found


def check_us(ingredient: str, product_type: str) -> tuple[list[dict], dict]:
    key, findings = f" {norm(ingredient)} ", check_color(ingredient, product_type)
    for names, numbers, severity, citation, note, context in US_RULES:
        matched = next((n for n in names if f" {norm(n)} " == key), None)
        matched = matched or next((n for n in numbers if n in CAS.findall(ingredient)), None)
        if not matched:
            continue
        if context and product_type not in (context, "unspecified"):
            continue
        findings.append({"ingredient": ingredient, "jurisdiction": "US",
                         "severity": "restricted" if context and product_type == "unspecified" else severity,
                         "rule": citation, "matched_name": matched, "conditions": {"note": note} if note else {}})
    return findings, source("FDA rules snapshot (21 CFR 700, 250.250, 74 subpart C)", "US", "checked",
                            "Curated snapshot; CI numbers other than four common dyes are not mapped.", FDA_PAGE)


# ---------------------------------------------------------------- KR
def find_records(node) -> list[dict]:
    """Return the first list of flat dicts, whatever the wrapper is called."""
    if isinstance(node, list):
        if node and all(isinstance(i, dict) for i in node):
            return [i.get("item", i) if list(i) == ["item"] else i for i in node]
        return next((r for r in map(find_records, node) if r), [])
    if isinstance(node, dict):
        if isinstance(node.get("item"), dict):
            return [node["item"]]
        return next((r for r in map(find_records, node.values()) if r), [])
    return []


def total_of(node) -> int | None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key.lower() in ("totalcount", "total_count"):
                return int(value)
            found = total_of(value)
            if found is not None:
                return found
    return None


def download_mfds(client: httpx.Client) -> list[dict]:
    url, key = os.getenv("MFDS_RESTRICT_API_URL"), os.getenv("DATA_GO_KR_SERVICE_KEY")
    records: list[dict] = []
    for page in range(1, 301):
        body = json_of(fetch(client, "GET", url,
                             params={"serviceKey": key, "pageNo": page, "numOfRows": 100, "type": "json"}))
        batch = find_records(body)
        records += batch
        total = total_of(body)
        if not batch or (total is not None and len(records) >= total) or (total is None and len(batch) < 100):
            break
    else:
        raise SourceError("dataset larger than page cap; result would be partial")
    if not records or (total is not None and len(records) < total):
        raise SourceError("empty or partial dataset")
    return records


def index_records(records: list[dict]) -> dict:
    index: dict[str, list] = {}
    for record in records:
        for value in record.values():
            if not isinstance(value, str):
                continue
            keys = [norm(p) for p in _split_names(value)] + CAS.findall(value) + [norm(value)]
            for k in set(keys):
                if len(k) > 2:
                    index.setdefault(k, []).append(record)
    return index


def mfds_index(client: httpx.Client) -> tuple[dict | None, str]:
    path = os.getenv("MFDS_CSV_PATH")
    if path:
        def read():
            with open(path, encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
            if not rows:
                raise SourceError("MFDS CSV is empty")
            return index_records(rows)
        try:
            return cache.get(f"kr:{path}", read), "local CSV"
        except OSError:
            raise SourceError("MFDS_CSV_PATH could not be read") from None
    if os.getenv("MFDS_RESTRICT_API_URL") and os.getenv("DATA_GO_KR_SERVICE_KEY"):
        return cache.get("kr:api", lambda: index_records(download_mfds(client))), "data.go.kr API"
    return None, ""


def check_kr(ingredient: str, index: dict) -> list[dict]:
    hits = {}
    for key in [norm(ingredient), norm(CAS.sub("", ingredient)), *CAS.findall(ingredient)]:
        for record in index.get(key, []):
            hits[id(record)] = record
    return [{"ingredient": ingredient, "jurisdiction": "KR", "severity": "restricted",
             "rule": f"Listed in MFDS restricted-ingredient dataset; confirm against {MFDS_NOTICE}",
             "matched_name": ingredient, "conditions": {"mfds_record": r}} for r in list(hits.values())[:5]]


def _index_notice(doc: dict) -> dict:
    index: dict[str, dict] = {}

    def add(key: str | None, row: dict, annex: str) -> None:
        cleaned = norm(key or "")
        if len(cleaned) > 2:
            index.setdefault(cleaned, {})[row["id"]] = {**row, "annex": annex}

    for annex, field in (("1", "prohibited"), ("2", "restricted")):
        for row in doc.get(field) or []:
            names = [row.get("name_ko"), *(row.get("aliases_ko") or []), row.get("inci_en")]
            names += [a.get("name") for a in row.get("inci_en_aliases") or [] if isinstance(a, dict)]
            for name in names:
                add(name, row, annex)
            for number in row.get("cas") or []:
                add(number, row, annex)
    return {"index": index, "notice": doc.get("notice") or {}, "coverage": doc.get("coverage") or {}}


def kr_notice() -> dict:
    """Bundled extract of Annex 1 and Annex 2 of MFDS Notice 2026-19, checked against the notice PDF."""
    return cache.get("kr:notice", lambda: _index_notice(json.loads(KR_NOTICE_FILE.read_text(encoding="utf-8"))))


def check_kr_notice(ingredient: str) -> list[dict]:
    data = kr_notice()
    hits: dict[str, dict] = {}
    for key in [norm(ingredient), norm(CAS.sub("", ingredient)), *CAS.findall(ingredient)]:
        hits.update(data["index"].get(key, {}))
    out = []
    for row in list(hits.values())[:5]:
        conditions = {k: row[k] for k in ("limit", "note", "section") if row.get(k)}
        out.append({"ingredient": ingredient, "jurisdiction": "KR",
                    "severity": "prohibited" if row["annex"] == "1" else "restricted",
                    "rule": f"{MFDS_NOTICE} Annex {row['annex']}, item {row['id']}",
                    "matched_name": row.get("name_ko"), "conditions": conditions})
    return out


def screen(ingredients: list[str], product_type: str = "unspecified",
           client: httpx.Client | None = None) -> dict:
    items = [i.strip() for i in ingredients if i and i.strip()]
    if not items:
        raise ValueError("no non-blank ingredient supplied")
    client = client or make_client()
    findings: list[dict] = []
    sources: list[dict] = []
    notice = None
    try:
        notice = kr_notice()
        coverage = notice["coverage"]
        kr_builtin = source("MFDS 화장품 안전기준 등에 관한 규정 (고시 제2026-19호) 별표 1·2", "KR", "checked",
                            f"built-in extract: {coverage.get('prohibited_annex1', 0)} prohibited + "
                            f"{coverage.get('restricted_annex2', 0)} restricted entries", MFDS_NOTICE_URL)
    except (OSError, ValueError, KeyError) as exc:
        kr_builtin = source("MFDS 고시 제2026-19호 별표 extract", "KR", "error", type(exc).__name__, MFDS_NOTICE_URL)
    try:
        index, mode = mfds_index(client)
        kr_api = (source("MFDS restricted ingredients (data.go.kr 15111772)", "KR",
                         "checked" if index is not None else "not_configured",
                         mode or "Set MFDS_RESTRICT_API_URL + DATA_GO_KR_SERVICE_KEY, or MFDS_CSV_PATH.", MFDS_REF)
                 if (mode or os.getenv("MFDS_RESTRICT_API_URL") or os.getenv("MFDS_CSV_PATH")) else None)
    except SourceError as exc:
        index, kr_api = None, source("MFDS restricted ingredients (data.go.kr 15111772)", "KR", "error",
                                     str(exc), MFDS_REF)
    us = eu = None
    for item in items:
        us_found, us = check_us(item, product_type)
        findings += us_found
        try:
            eu_found, eu = check_eu(item)
            findings += eu_found
        except (SourceError, OSError) as exc:
            eu = source("EU CosIng annex export", "EU", "error", type(exc).__name__)
        if notice is not None:
            findings += check_kr_notice(item)
        if index is not None:
            findings += check_kr(item, index)
    sources = [s for s in (us, eu, kr_builtin, kr_api) if s]
    return envelope(findings, sources, ingredients_checked=len(items), product_type=product_type,
                    matching="exact name / CAS match; botanical synonyms and group entries may be missed",
                    scope="EU Annex II and III only (Annex IV-VI colourants, preservatives and UV filters are not "
                          "checked). Korea: Annex 1 and Annex 2 of Notice 2026-19 are built in; the data.go.kr "
                          "15111772 dataset is an optional refresh and is only queried when configured.")
