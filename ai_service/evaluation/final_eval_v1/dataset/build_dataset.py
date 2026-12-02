"""Final evaluation dataset builder (final_eval_v1, 2026-12-01).

Two deterministic steps:

  slice   raw files (outside the repository) -> dataset/slices/*  (small derived tables, licence permits)
  render  dataset/slices/*                    -> documents.jsonl, chunks.jsonl, sources.csv, manifest.json

  python -I ai_service/evaluation/final_eval_v1/dataset/build_dataset.py slice  --raw "<evidence>/raw"
  python -I ai_service/evaluation/final_eval_v1/dataset/build_dataset.py render

`render` needs only what is in the repository, so the corpus is reproducible without the raw downloads.
Every number in a rendered document is copied from a slice row; nothing is estimated or filled in.
Evaluation-only: nothing here is imported by the runtime.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLICES = HERE / "slices"
DATASET_VERSION = "final-eval-v1.0"
RETRIEVED_AT = "2026-12-01"
CHUNK_CONFIG = {"wikipedia_max_words_per_article": 900, "target_chunk_words": 170, "max_chunk_words": 230,
                "packing": "greedy, paragraph-aligned; a paragraph longer than max is split at sentence ends",
                "dropped_sections": ["See also", "References", "External links", "Notes", "Further reading",
                                     "Bibliography", "Gallery", "Airlines and destinations", "Citations",
                                     "Sources"],
                "data_documents": "one rendered table per document, split only where noted in the renderer"}

CC_BY = "CC BY 4.0"
CC_BY_SA = "CC BY-SA 4.0"
DGM_ATTR = ("Source: {owner}, '{title}', data.gov.my, CC BY 4.0. Changes: filtered/aggregated and rendered as text "
            "by GoWell MY final_eval_v1; no values altered.")
WB_ATTR = ("Source: World Bank, World Development Indicators, series {code}, CC BY 4.0. Changes: Malaysia rows "
           "2018-2023 rendered as text; no values altered.")
WIKI_ATTR = ("Source: Wikipedia contributors, '{title}', English Wikipedia, revision {rev} ({ts}), CC BY-SA 4.0. "
             "Changes: plain-text extract truncated to the first {n} words of retained sections and chunked.")

STATES = ["Johor", "Kedah", "Kelantan", "Melaka", "Negeri Sembilan", "Pahang", "Perak", "Perlis", "Pulau Pinang",
          "Sabah", "Sarawak", "Selangor", "Terengganu", "W.P. Kuala Lumpur", "W.P. Labuan", "W.P. Putrajaya"]
BED_TYPES = {"hospital_moh": "MOH hospitals", "special_medical_institution": "MOH special medical institutions",
             "hospital_non_moh": "non-MOH government hospitals"}
STAFF_TYPES = {"doctor": "doctors", "nurse": "nurses", "nurse_community": "community nurses", "dentist": "dentists"}
# ISO 3166-1 alpha-3 names for the codes that appear in the rendered tables (standard names, not from the source).
ISO3 = {"SGP": "Singapore", "CHN": "China", "IDN": "Indonesia", "THA": "Thailand", "IND": "India", "BRN": "Brunei",
        "PHL": "Philippines", "KOR": "South Korea", "JPN": "Japan", "VNM": "Viet Nam", "AUS": "Australia",
        "USA": "United States", "GBR": "United Kingdom", "BGD": "Bangladesh", "TWN": "Taiwan", "SAU": "Saudi Arabia",
        "PAK": "Pakistan", "MMR": "Myanmar", "NPL": "Nepal", "HKG": "Hong Kong", "IRN": "Iran", "TUR": "Turkey",
        "FRA": "France", "DEU": "Germany", "RUS": "Russia", "KHM": "Cambodia", "LAO": "Laos", "LKA": "Sri Lanka"}
RAIL = {"rail_lrt_ampang": "LRT Ampang Line", "rail_lrt_kj": "LRT Kelana Jaya Line", "rail_monorail": "Monorail Line",
        "rail_mrt_kajang": "MRT Kajang Line", "rail_mrt_pjy": "MRT Putrajaya Line",
        "rail_lrt_shah_alam": "LRT Shah Alam Line", "rail_ets": "KTMB ETS", "rail_intercity": "KTM Intercity",
        "rail_komuter": "KTM Komuter", "rail_komuter_utara": "KTM Komuter Utara", "rail_tebrau": "KTM Shuttle Tebrau",
        "bus_rkl": "Rapid Bus (KL)", "bus_rpn": "Rapid Bus (Penang)", "bus_rkn": "Rapid Bus (Kuantan)"}
WB_SERIES = {"SH.MED.BEDS.ZS": "Hospital beds (per 1,000 people)", "SH.MED.PHYS.ZS": "Physicians (per 1,000 people)",
             "SH.MED.NUMW.P3": "Nurses and midwives (per 1,000 people)",
             "SH.XPD.CHEX.GD.ZS": "Current health expenditure (% of GDP)"}
WIKI = ["Kuala_Lumpur_International_Airport", "KLIA_Ekspres", "KLIA_Transit", "Penang_International_Airport",
        "Kota_Kinabalu_International_Airport", "Healthcare_in_Malaysia", "Medical_tourism_in_Malaysia",
        "Kuala_Lumpur_Hospital", "Ministry_of_Health_(Malaysia)", "Penang_General_Hospital",
        "Malaysia_Healthcare_Travel_Council"]
DGM = {"hospital_beds": ("Ministry of Health Malaysia", "https://storage.data.gov.my/healthcare/hospital_beds.csv"),
       "healthcare_staff": ("Ministry of Health Malaysia", "https://storage.data.gov.my/healthcare/healthcare_staff.csv"),
       "arrivals_soe": ("Immigration Department of Malaysia", "https://storage.data.gov.my/demography/arrivals_soe.csv"),
       "ridership_headline": ("Prasarana / Ministry of Transport", "https://storage.data.gov.my/transportation/ridership_headline.csv")}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def n(value) -> str:
    return f"{int(value):,}"


def write_csv(path: Path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read_csv(path: Path):
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------------------
# slice: raw -> small derived tables (kept in the repository)
# ---------------------------------------------------------------------------

def do_slice(raw: Path) -> None:
    SLICES.mkdir(exist_ok=True)
    raw_hashes = {}
    d = raw / "datagovmy"
    for name in DGM:
        raw_hashes[f"datagovmy/{name}.csv"] = sha256_file(d / f"{name}.csv")
        raw_hashes[f"datagovmy_meta/{name}.json"] = sha256_file(raw / "datagovmy_meta" / f"{name}.json")
        raw_hashes[f"datagovmy_pages/{name}.html"] = sha256_file(raw / "datagovmy_pages" / f"{name}.html")

    beds = [r for r in read_csv(d / "hospital_beds.csv")
            if r["district"] == "All" or r["district"] == "All Districts" or r["date"] == "2024-01-01"]
    write_csv(SLICES / "hospital_beds_slice.csv", beds, ["date", "state", "district", "type", "beds"])

    staff = read_csv(d / "healthcare_staff.csv")
    write_csv(SLICES / "healthcare_staff_slice.csv", staff, ["state", "type", "date", "staff"])

    soe_year, ctry_year, soe_month = defaultdict(int), defaultdict(int), defaultdict(int)
    months_2025, latest = set(), max(r["date"] for r in read_csv(d / "arrivals_soe.csv"))
    for r in read_csv(d / "arrivals_soe.csv"):
        a = int(r["arrivals"] or 0)
        if r["date"].startswith("2025-"):
            months_2025.add(r["date"])
            soe_year[r["soe"]] += a
            ctry_year[r["country"]] += a
        if r["date"] == latest:
            soe_month[r["soe"]] += a
    assert len(months_2025) == 12, months_2025
    rows = ([{"table": "arrivals_2025_by_state_of_entry", "period": "2025", "key": k, "arrivals": v}
             for k, v in sorted(soe_year.items(), key=lambda x: (-x[1], x[0]))]
            + [{"table": "arrivals_2025_by_nationality", "period": "2025", "key": k, "arrivals": v}
               for k, v in sorted(ctry_year.items(), key=lambda x: (-x[1], x[0]))[:15]]
            + [{"table": "arrivals_latest_month_by_state_of_entry", "period": latest[:7], "key": k, "arrivals": v}
               for k, v in sorted(soe_month.items(), key=lambda x: (-x[1], x[0]))])
    write_csv(SLICES / "arrivals_soe_aggregates.csv", rows, ["table", "period", "key", "arrivals"])

    rid = read_csv(d / "ridership_headline.csv")
    year = [r for r in rid if r["date"].startswith("2025-")]
    assert len(year) == 365, len(year)
    agg = []
    for col, label in RAIL.items():
        vals = [int(r[col]) for r in year if r[col] not in ("", None)]
        agg.append({"table": "ridership_2025", "service": col, "days_reported": len(vals),
                    "total_trips": sum(vals), "mean_daily_trips": round(sum(vals) / len(vals)) if vals else ""})
    last = rid[-1]
    for col in RAIL:
        agg.append({"table": f"ridership_{last['date']}", "service": col, "days_reported": 1,
                    "total_trips": last[col], "mean_daily_trips": last[col]})
    write_csv(SLICES / "ridership_aggregates.csv", agg,
              ["table", "service", "days_reported", "total_trips", "mean_daily_trips"])

    wb_rows = []
    for code in WB_SERIES:
        raw_hashes[f"worldbank/{code}.json"] = sha256_file(raw / "worldbank" / f"{code}.json")
        raw_hashes[f"worldbank/meta_{code}.json"] = sha256_file(raw / "worldbank" / f"meta_{code}.json")
        data = json.loads((raw / "worldbank" / f"{code}.json").read_text(encoding="utf-8"))
        meta = json.loads((raw / "worldbank" / f"meta_{code}.json").read_text(encoding="utf-8"))
        mt = {m["id"]: m["value"] for m in meta["source"][0]["concept"][0]["variable"][0]["metatype"]}
        for r in data[1]:
            if r["value"] is not None and 2018 <= int(r["date"]) <= 2023:
                wb_rows.append({"series": code, "year": r["date"], "value": r["value"],
                                "last_updated": data[0]["lastupdated"], "licence": mt.get("License_Type"),
                                "source_note": mt.get("Source", "")})
    write_csv(SLICES / "worldbank_malaysia.csv", sorted(wb_rows, key=lambda r: (r["series"], r["year"])),
              ["series", "year", "value", "last_updated", "licence", "source_note"])

    meta_out = {}
    for name in DGM:
        m = json.loads((raw / "datagovmy_meta" / f"{name}.json").read_text(encoding="utf-8"))
        meta_out[name] = {k: m.get(k) for k in ("title_en", "description_en", "methodology_en", "caveat_en",
                                                "data_as_of", "last_updated", "next_update", "frequency",
                                                "dataset_begin", "dataset_end", "link_csv")}
        meta_out[name]["fields"] = [{"name": f["name"], "title_en": f.get("title_en"),
                                     "description_en": f.get("description_en")} for f in m["fields"]]
    (SLICES / "datagovmy_metadata.json").write_text(json.dumps(meta_out, indent=1, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")

    wiki = {}
    for t in WIKI:
        path = raw / "wikipedia" / f"{t}.json"
        raw_hashes[f"wikipedia/{t}.json"] = sha256_file(path)
        page = list(json.loads(path.read_text(encoding="utf-8"))["query"]["pages"].values())[0]
        wiki[t] = {"title": page["title"], "revid": page["revisions"][0]["revid"],
                   "timestamp": page["revisions"][0]["timestamp"], "url": page.get("fullurl"),
                   "text": truncate_wiki(page["extract"])}
    (SLICES / "wikipedia_extracts.json").write_text(json.dumps(wiki, indent=1, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    (SLICES / "raw_hashes.json").write_text(json.dumps(raw_hashes, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"sliced -> {SLICES}")


def truncate_wiki(text: str) -> str:
    """Keep the lead and retained sections in order, up to the word budget, as paragraphs separated by blank lines."""
    keep, words, section = [], 0, None
    budget = CHUNK_CONFIG["wikipedia_max_words_per_article"]
    for line in text.replace("\r", "").split("\n"):
        line = line.strip()
        if not line:
            continue
        m = re.fullmatch(r"(=+)\s*(.*?)\s*\1", line)
        if m:
            section = m.group(2)
            continue
        if section in CHUNK_CONFIG["dropped_sections"]:
            continue
        para = (f"[{section}] " if section else "") + line
        w = len(para.split())
        if words + w > budget:
            remaining = budget - words
            if remaining > 25:
                keep.append(" ".join(para.split()[:remaining]))
            break
        keep.append(para)
        words += w
    return "\n\n".join(keep)


# ---------------------------------------------------------------------------
# render: slices -> documents and chunks
# ---------------------------------------------------------------------------

def pack(paragraphs, target=CHUNK_CONFIG["target_chunk_words"], cap=CHUNK_CONFIG["max_chunk_words"]):
    pieces = []
    for p in paragraphs:
        if len(p.split()) <= cap:
            pieces.append(p)
            continue
        cur = []
        for s in re.split(r"(?<=[.!?])\s+", p):
            if cur and len(" ".join(cur + [s]).split()) > cap:
                pieces.append(" ".join(cur))
                cur = []
            cur.append(s)
        if cur:
            pieces.append(" ".join(cur))
    chunks, cur = [], []
    for p in pieces:
        if cur and len(" ".join(cur + [p]).split()) > target:
            chunks.append("\n".join(cur))
            cur = []
        cur.append(p)
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def do_render() -> None:
    docs = []

    def add(doc_id, title, publisher, url, licence, attribution, source_type, status, published_at, paragraphs,
            notes, split=True, data_owner=None):
        docs.append({"document_id": doc_id, "title": title, "publisher": publisher, "data_owner": data_owner,
                     "source_url": url, "retrieved_at": RETRIEVED_AT, "published_at": published_at,
                     "license": licence, "attribution_requirement": attribution,
                     "allowed_use": ("redistribution, derivative evaluation datasets and RAG ingestion permitted with "
                                     "attribution" + (" and share-alike for derivatives" if licence == CC_BY_SA else "")
                                     + " (licence terms; screening, not a legal opinion)"),
                     "source_type": source_type, "verification_status": status, "notes": notes,
                     "paragraphs": paragraphs, "split": split})

    meta = json.loads((SLICES / "datagovmy_metadata.json").read_text(encoding="utf-8"))

    def dgm_meta_doc(name, doc_id):
        m = meta[name]
        owner, url = DGM[name]
        fields = "; ".join(f"{f['name']} ({f['title_en']}): {f['description_en']}" for f in m["fields"])
        caveat = (m.get("caveat_en") or "").strip()
        paras = [f"Dataset: {m['title_en']} (data.gov.my, data owner {owner}). {m['description_en']} "
                 f"Frequency {m['frequency']}; coverage {m['dataset_begin']} to {m['dataset_end']}; data as of "
                 f"{m['data_as_of']}; page last updated {m['last_updated']}; next update {m['next_update']}.",
                 f"Methodology: {m['methodology_en']}"]
        if caveat and caveat not in ("—", "-", "�") and len(caveat) > 3:
            paras.append(f"Caveat: {caveat}")
        paras.append(f"Field definitions: {fields}")
        add(doc_id, f"{m['title_en']} - dataset description", "data.gov.my", f"https://data.gov.my/data-catalogue/{name}",
            CC_BY, DGM_ATTR.format(owner=owner, title=m["title_en"]), "official_open_data_metadata", "VERIFIED",
            m["last_updated"], paras, "Description, methodology and field text from the catalogue metadata "
            "(datagovmy-meta, MIT) describing a CC BY 4.0 dataset; licence sentence read on the catalogue page.",
            data_owner=owner)

    # --- hospital beds -------------------------------------------------------
    dgm_meta_doc("hospital_beds", "DGM-BEDS-META")
    beds = read_csv(SLICES / "hospital_beds_slice.csv")
    owner = DGM["hospital_beds"][0]
    title = meta["hospital_beds"]["title_en"]
    nat = {(r["date"][:4], r["type"]): int(r["beds"]) for r in beds if r["state"] == "Malaysia"}
    years = sorted({y for y, _ in nat})
    paras = []
    for y in years:
        parts = ", ".join(f"{BED_TYPES[t]} {n(nat[(y, t)])}" for t in BED_TYPES if (y, t) in nat)
        paras.append(f"Malaysia public sector hospital beds as at 31 December {y}: total {n(nat[(y, 'all')])} beds "
                     f"({parts}).")
    add("DGM-BEDS-NATIONAL", "Public sector hospital beds in Malaysia, national totals 2015-2024", "data.gov.my",
        DGM["hospital_beds"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title), "official_open_data_table",
        "VERIFIED", "2026-10-11", ["\n".join(paras[:5]), "\n".join(paras[5:])],
        "National rows of the CC BY dataset rendered as text.", split=False, data_owner=owner)
    for state in STATES:
        rows24 = [r for r in beds if r["state"] == state and r["date"] == "2024-01-01"]
        tot = {r["type"]: int(r["beds"]) for r in rows24 if r["district"] in ("All", "All Districts")}
        dists = sorted(((r["district"], int(r["beds"])) for r in rows24
                        if r["type"] == "all" and r["district"] not in ("All", "All Districts")), key=lambda x: x[0])
        prev = {r["type"]: int(r["beds"]) for r in beds if r["state"] == state and r["date"] == "2023-01-01"
                and r["district"] in ("All", "All Districts")}
        parts = ", ".join(f"{BED_TYPES[t]} {n(tot[t])}" for t in BED_TYPES if t in tot)
        text = (f"Public sector hospital beds in {state} as at 31 December 2024: total {n(tot['all'])} beds ({parts}). "
                f"The 2023 total for {state} was {n(prev['all'])} beds. "
                f"Beds by district in {state}, 2024, all public hospital types: "
                + "; ".join(f"{dname} {n(b)}" for dname, b in dists) + ". "
                "The dataset covers public sector hospitals only; private hospitals are not included.")
        add(f"DGM-BEDS-{re.sub(r'[^A-Z]', '', state.upper())[:10]}", f"Public sector hospital beds in {state}, 2024",
            "data.gov.my", DGM["hospital_beds"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title),
            "official_open_data_table", "VERIFIED", "2026-10-11", [text],
            "State and district rows of the CC BY dataset rendered as text.", split=False, data_owner=owner)

    # --- healthcare staff ----------------------------------------------------
    dgm_meta_doc("healthcare_staff", "DGM-STAFF-META")
    staff = read_csv(SLICES / "healthcare_staff_slice.csv")
    owner = DGM["healthcare_staff"][0]
    title = meta["healthcare_staff"]["title_en"]
    s = {(r["state"], r["date"][:4], r["type"]): int(r["staff"]) for r in staff}
    syears = sorted({y for _, y, _ in s})
    paras = [f"Malaysia public sector healthcare staff as at 31 December {y}: all staff {n(s[('Malaysia', y, 'all')])}; "
             + ", ".join(f"{STAFF_TYPES[t]} {n(s[('Malaysia', y, t)])}" for t in STAFF_TYPES
                         if ('Malaysia', y, t) in s) + "." for y in syears]
    add("DGM-STAFF-NATIONAL", "Public sector healthcare staff in Malaysia, national totals", "data.gov.my",
        DGM["healthcare_staff"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title), "official_open_data_table",
        "VERIFIED", "2024-09-01", ["\n".join(paras[:5]), "\n".join(paras[5:])], "National rows rendered as text.",
        split=False, data_owner=owner)
    last = syears[-1]
    paras = [f"Public sector healthcare staff in {st} as at 31 December {last}: all staff {n(s[(st, last, 'all')])}; "
             + ", ".join(f"{STAFF_TYPES[t]} {n(s[(st, last, t)])}" for t in STAFF_TYPES if (st, last, t) in s) + "."
             for st in STATES if (st, last, "all") in s]
    add("DGM-STAFF-STATES", f"Public sector healthcare staff by state, {last}", "data.gov.my",
        DGM["healthcare_staff"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title), "official_open_data_table",
        "VERIFIED", "2024-09-01", ["\n".join(paras[i:i + 4]) for i in range(0, len(paras), 4)],
        "State rows for the latest year rendered as text.", split=False, data_owner=owner)

    # --- arrivals ------------------------------------------------------------
    dgm_meta_doc("arrivals_soe", "DGM-ARR-META")
    arr = read_csv(SLICES / "arrivals_soe_aggregates.csv")
    owner = DGM["arrivals_soe"][0]
    title = meta["arrivals_soe"]["title_en"]
    year = [r for r in arr if r["table"] == "arrivals_2025_by_state_of_entry"]
    tot = sum(int(r["arrivals"]) for r in year)
    add("DGM-ARR-2025-SOE", "Foreign arrivals in Malaysia by state of entry, 2025", "data.gov.my",
        DGM["arrivals_soe"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title), "official_open_data_table",
        "VERIFIED", "2026-10-31",
        [f"Foreign arrivals recorded in MyIMMs in calendar year 2025 (January to December), summed over all months and "
         f"nationalities: {n(tot)} arrivals. By state of the point of entry: "
         + "; ".join(f"{r['key']} {n(r['arrivals'])}" for r in year) + ". The state of entry is where the traveller "
         "entered Malaysia and may not be their final destination."],
        "Aggregated from the monthly CC BY dataset (sum over months and nationalities).", split=False, data_owner=owner)
    nat = [r for r in arr if r["table"] == "arrivals_2025_by_nationality"]
    add("DGM-ARR-2025-NAT", "Foreign arrivals in Malaysia by nationality, 2025 (top 15)", "data.gov.my",
        DGM["arrivals_soe"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title), "official_open_data_table",
        "VERIFIED", "2026-10-31",
        ["The 15 nationalities with the most foreign arrivals to Malaysia in calendar year 2025, all points of entry: "
         + "; ".join(f"{i}. {ISO3.get(r['key'], r['key'])} ({r['key']}) {n(r['arrivals'])}"
                     for i, r in enumerate(nat, 1)) + ". Arrivals count entries, not unique people, and include all "
         "purposes of travel; the dataset does not record whether a visit was for medical treatment."],
        "Aggregated from the monthly CC BY dataset; country names added from ISO 3166-1.", split=False, data_owner=owner)
    month = [r for r in arr if r["table"] == "arrivals_latest_month_by_state_of_entry"]
    period = month[0]["period"]
    add("DGM-ARR-LATEST", f"Foreign arrivals in Malaysia by state of entry, {period}", "data.gov.my",
        DGM["arrivals_soe"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title), "official_open_data_table",
        "VERIFIED", "2026-10-31",
        [f"Foreign arrivals recorded in MyIMMs in {period} (the latest month in the dataset as retrieved on "
         f"{RETRIEVED_AT}): {n(sum(int(r['arrivals']) for r in month))} arrivals. By state of entry: "
         + "; ".join(f"{r['key']} {n(r['arrivals'])}" for r in month) + "."],
        "Latest-month rows aggregated over nationalities.", split=False, data_owner=owner)

    # --- ridership -----------------------------------------------------------
    dgm_meta_doc("ridership_headline", "DGM-RID-META")
    rid = read_csv(SLICES / "ridership_aggregates.csv")
    owner = DGM["ridership_headline"][0]
    title = meta["ridership_headline"]["title_en"]
    y25 = [r for r in rid if r["table"] == "ridership_2025" and r["mean_daily_trips"] != ""]
    add("DGM-RID-2025", "Public transport ridership in Malaysia, 2025 daily averages", "data.gov.my",
        DGM["ridership_headline"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title), "official_open_data_table",
        "VERIFIED", "2026-11-12",
        ["Average daily trips in calendar year 2025 (total trips divided by days reported), headline ridership: "
         + "; ".join(f"{RAIL[r['service']]} {n(r['mean_daily_trips'])} per day ({n(r['total_trips'])} trips over "
                     f"{r['days_reported']} days)" for r in y25[:7]) + ".",
         "Average daily trips in 2025, continued: "
         + "; ".join(f"{RAIL[r['service']]} {n(r['mean_daily_trips'])} per day ({n(r['total_trips'])} trips over "
                     f"{r['days_reported']} days)" for r in y25[7:]) + ". Ridership counts trips, not unique people."],
        "Aggregated from the daily CC BY dataset.", split=False, data_owner=owner)
    lt = [r for r in rid if r["table"].startswith("ridership_2") and r["table"] != "ridership_2025"]
    day = lt[0]["table"].split("_", 1)[1]
    add("DGM-RID-LATEST", f"Public transport ridership in Malaysia on {day}", "data.gov.my",
        DGM["ridership_headline"][1], CC_BY, DGM_ATTR.format(owner=owner, title=title), "official_open_data_table",
        "VERIFIED", "2026-11-12",
        [f"Headline ridership on {day}, the latest day in the dataset as retrieved on {RETRIEVED_AT}: "
         + "; ".join(f"{RAIL[r['service']]} {n(r['total_trips'])} trips" for r in lt if r["total_trips"] != "") + "."],
        "Latest-day row rendered as text.", split=False, data_owner=owner)

    # --- World Bank ----------------------------------------------------------
    wb = read_csv(SLICES / "worldbank_malaysia.csv")
    for code, label in WB_SERIES.items():
        rows = [r for r in wb if r["series"] == code]
        vals = "; ".join(f"{r['year']}: {float(r['value']):.2f}" for r in rows)
        add(f"WB-{code.replace('.', '-')}", f"Malaysia - {label} (World Development Indicators)", "World Bank",
            f"https://api.worldbank.org/v2/country/MYS/indicator/{code}", CC_BY, WB_ATTR.format(code=code),
            "intergovernmental_open_data_table", "VERIFIED", rows[-1]["last_updated"],
            [f"World Bank World Development Indicators, Malaysia, {label}, series {code}: {vals}. "
             f"Underlying source as stated by the World Bank: {rows[0]['source_note']}. Series last updated "
             f"{rows[-1]['last_updated']}."],
            "Licence read from the series metadata (License_Type CC BY-4.0).", split=False, data_owner="World Bank")

    # --- Wikipedia -----------------------------------------------------------
    wiki = json.loads((SLICES / "wikipedia_extracts.json").read_text(encoding="utf-8"))
    for key in WIKI:
        w = wiki[key]
        add(f"WIKI-{re.sub(r'[^A-Za-z]', '', key)[:24].upper()}", w["title"], "Wikipedia (English)",
            f"https://en.wikipedia.org/w/index.php?oldid={w['revid']}", CC_BY_SA,
            WIKI_ATTR.format(title=w["title"], rev=w["revid"], ts=w["timestamp"],
                             n=CHUNK_CONFIG["wikipedia_max_words_per_article"]),
            "community_encyclopedia", "PARTIAL", w["timestamp"][:10], w["text"].split("\n\n"),
            "Community-edited; licence verified from the page footer; content NOT independently verified against "
            "primary sources. Claims (counts, rankings, figures) are the article's, not GoWell MY's.")

    # --- write ----------------------------------------------------------------
    chunks, doc_rows = [], []
    for d in docs:
        parts = pack(d["paragraphs"]) if d["split"] else d["paragraphs"]
        text = "\n\n".join(d["paragraphs"])
        d["content_hash"] = sha256_text(text)
        for i, part in enumerate(parts, 1):
            chunks.append({"chunk_id": f"{d['document_id']}#c{i}", "document_id": d["document_id"],
                           "title": d["title"], "text": part, "words": len(part.split()),
                           "license": d["license"], "verification_status": d["verification_status"],
                           "content_hash": sha256_text(part)})
        doc_rows.append({k: v for k, v in d.items() if k not in ("paragraphs", "split")} | {"text": text,
                                                                                        "n_chunks": len(parts)})
    with (HERE / "documents.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for d in doc_rows:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    with (HERE / "chunks.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for c in chunks:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    fields = ["document_id", "title", "publisher", "data_owner", "source_url", "retrieved_at", "published_at",
              "license", "attribution_requirement", "allowed_use", "source_type", "verification_status",
              "content_hash", "n_chunks", "notes"]
    write_csv(HERE / "sources.csv", [{k: d[k] for k in fields} for d in doc_rows], fields)
    slice_hashes = {p.name: sha256_file(p) for p in sorted(SLICES.iterdir()) if p.is_file()}
    manifest = {"dataset_version": DATASET_VERSION, "built_from": "dataset/slices (repository); raw hashes in "
                "slices/raw_hashes.json", "retrieved_at": RETRIEVED_AT, "chunking": CHUNK_CONFIG,
                "n_documents": len(doc_rows), "n_chunks": len(chunks),
                "by_license": {lic: sum(1 for d in doc_rows if d["license"] == lic) for lic in (CC_BY, CC_BY_SA)},
                "by_verification_status": {st: sum(1 for d in doc_rows if d["verification_status"] == st)
                                           for st in ("VERIFIED", "PARTIAL")},
                "slice_hashes": slice_hashes,
                "documents_sha256": sha256_file(HERE / "documents.jsonl"),
                "chunks_sha256": sha256_file(HERE / "chunks.jsonl")}
    (HERE / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"{len(doc_rows)} documents, {len(chunks)} chunks")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["slice", "render"])
    ap.add_argument("--raw", type=Path)
    a = ap.parse_args(argv)
    if a.step == "slice":
        if not a.raw:
            ap.error("--raw is required for slice")
        do_slice(a.raw)
    else:
        do_render()
    return 0


if __name__ == "__main__":
    sys.exit(main())
