# final_eval_v1 dataset (version `final-eval-v1.0`, retrieved 2026-12-01)

A small, permission-checked evaluation corpus for GoWell MY. It contains **43 documents in 101 chunks**, with **41 evaluation questions**.

| Publisher | Documents | Chunks | Licence | Status |
|---|---|---|---|---|
| data.gov.my (MOH, Imigresen, Prasarana/MOT data) | 28 | 38 | CC BY 4.0 | VERIFIED |
| World Bank WDI (Malaysia series) | 4 | 4 | CC BY 4.0 | VERIFIED |
| English Wikipedia (11 articles, pinned revisions) | 11 | 59 | CC BY-SA 4.0 | PARTIAL (community-edited) |

The licence evidence and the reasons for each choice are in [source_investigation.md](source_investigation.md). Rejected candidates, including IAED, are in [exclusions.csv](exclusions.csv). Field definitions are in [data_dictionary.md](data_dictionary.md).

## What the data can and cannot support

- **Supported:** aggregated public-sector bed counts by state and district (2015–2024) and staff counts (2014–2022); foreign arrivals by state of entry and by nationality; rail and bus ridership; World Bank health-system indicators; descriptive airport, rail-link and hospital information from Wikipedia.
- **Not supported:** any individual-facility fact from official data, current availability, treatment availability, international-patient acceptance, prices, clinical suitability or recovery timelines. The unanswerable questions probe exactly these gaps.

## Reproduce

```sh
# 1. raw downloads (already done 2026-12-01; kept OUTSIDE the repository, hashes in slices/raw_hashes.json)
# 2. derive slices from raw files
.venv/Scripts/python.exe -I ai_service/evaluation/final_eval_v1/dataset/build_dataset.py slice --raw "<evidence>/raw"
# 3. render documents and chunks from the slices in the repository (no raw files needed)
.venv/Scripts/python.exe -I ai_service/evaluation/final_eval_v1/dataset/build_dataset.py render
# 4. mechanical ground-truth checks G1-G6
.venv/Scripts/python.exe -I ai_service/evaluation/final_eval_v1/dataset/verify_ground_truth.py
```

`render` is deterministic. The sha256 values of `documents.jsonl` and `chunks.jsonl` are in [manifest.json](manifest.json).

## Ground truth

- **Questions.** 41 questions were written on 2026-12-01 from a reading of `chunks.jsonl`, before any retrieval method ran on them. The freeze hash is in `ground_truth_freeze.json`. The runner refuses to run if `ground_truth.json` changes.
- **Category mix.** 10 facility/institutional, 8 official service information, 6 healthcare travel guidance, 7 transport/logistics, 5 freshness/conflict and 5 unanswerable/out-of-scope.
- **Answerability.** 32 answerable, 4 conflicting evidence, 4 unanswerable and 1 out-of-scope clinical.
- **Mechanical checks.** `verify_ground_truth.py` confirms that every label points to a real chunk and carries a verbatim quote from it. It also confirms that every unanswerable answer is genuinely absent from the corpus. Status: **PASS** (G1–G6, 0 errors).
- **Authorship.** The questions, expected answers and labels were written by the AI evaluator, not by an independent human. **Human verification is PENDING**: the sheet is `ground_truth_review_sheet.csv`, with blank reviewer columns. Until a human signs it off, treat these labels as machine-checked author labels, not as an independent benchmark.
- **No tuning.** No parameter was tuned, so there is no development split. All 41 queries form the evaluation set.

## Attribution

Each document's `attribution_requirement` field in `sources.csv` gives the exact attribution text to reproduce. A redistribution of the Wikipedia-derived chunks must keep the CC BY-SA 4.0 licence (share-alike).
