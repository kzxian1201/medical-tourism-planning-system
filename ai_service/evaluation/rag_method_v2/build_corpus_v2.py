"""Build the synthetic RAG method-evaluation corpus v2 (Phase 4, 2026-11-23).

    python ai_service/evaluation/rag_method_v2/build_corpus_v2.py

EVERYTHING HERE IS FICTIONAL. Every facility, service, hotel and note is invented for a
controlled engineering comparison of retrieval methods. Nothing is a real Malaysian
provider, price, policy or service; no record may be shown as real (OD-06). Real place
names (states, cities) are used only as locations, so queries can be realistic.

No prices, ratings, doctors, accreditations or recovery durations are included, so the
corpus cannot be mistaken for provider evidence. Writes corpus_v2.json; refuses to
overwrite.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus_v2.json"
LABEL = "SYNTHETIC EVALUATION RECORD - fictional; not a real provider, service, price or policy"


def H(i, name, state, city, specialties, services, languages, description):
    return ("hospital", f"syn-hosp-{i:02d}", f"{name} (synthetic)", {
        "state": state, "city": city, "specialties": specialties, "patient_services": services,
        "languages": languages, "description": description})


def T(i, name, specialty, description, setting):
    return ("treatment", f"syn-trt-{i:02d}", f"{name} (synthetic)", {
        "specialty": specialty, "description": description, "care_setting": setting})


def A(i, name, state, city, near, features, description):
    return ("accommodation", f"syn-acc-{i:02d}", f"{name} (synthetic)", {
        "state": state, "city": city, "near": near, "accessibility_features": features,
        "description": description})


def L(i, name, state, mode, features, description):
    return ("transport", f"syn-trn-{i:02d}", f"{name} (synthetic)", {
        "state": state, "mode": mode, "accessibility_features": features, "description": description})


def N(i, name, description):
    return ("travel_note", f"syn-note-{i:02d}", f"{name} (synthetic)", {"description": description})


RECORDS = [
    # ---- hospitals (16) ----
    H(1, "Seri Harapan Heart Institute", "W.P. Kuala Lumpur", "Kuala Lumpur",
      ["cardiology", "cardiothoracic surgery"], ["international patient desk", "interpreter"],
      ["English", "Malay", "Mandarin"], "Referral centre for heart disease, angiography and bypass surgery."),
    H(2, "Seri Harapan Women's Centre", "W.P. Kuala Lumpur", "Kuala Lumpur",
      ["obstetrics", "gynaecology", "fertility"], ["family lounge"], ["English", "Malay"],
      "Maternity, gynaecology and assisted reproduction services."),
    H(3, "Bukit Damai Orthopaedic Hospital", "W.P. Kuala Lumpur", "Kuala Lumpur",
      ["orthopaedics", "sports medicine", "physiotherapy"], ["wheelchair loan", "airport pickup"],
      ["English", "Malay", "Tamil"], "Joint replacement, spine and sports injury care with an inpatient rehabilitation ward."),
    H(4, "Taman Sentosa Medical Centre", "Selangor", "Shah Alam",
      ["general surgery", "gastroenterology", "endoscopy"], ["day surgery unit"], ["English", "Malay"],
      "Community hospital offering day surgery, colonoscopy and gastroscopy."),
    H(5, "Lembah Klang Eye Specialist Clinic", "Selangor", "Petaling Jaya",
      ["ophthalmology"], ["same-day assessment"], ["English", "Malay", "Cantonese"],
      "Cataract, glaucoma and retina clinic with laser vision correction."),
    H(6, "Pulau Mutiara General Hospital", "Pulau Pinang", "George Town",
      ["cardiology", "oncology", "orthopaedics"], ["international patient desk", "ferry terminal pickup"],
      ["English", "Malay", "Mandarin", "Hokkien", "Bahasa Indonesia"],
      "Tertiary hospital with cancer, heart and bone services for local and visiting patients."),
    H(7, "Gurney Bay Wellness Clinic", "Pulau Pinang", "George Town",
      ["health screening", "preventive medicine"], ["screening packages"], ["English", "Malay", "Mandarin"],
      "Executive health screening and preventive check-ups; no inpatient beds."),
    H(8, "Selat Tebrau Specialist Hospital", "Johor", "Johor Bahru",
      ["cardiology", "orthopaedics", "paediatrics"], ["cross-border patient desk"], ["English", "Malay", "Mandarin"],
      "Specialist hospital near the border serving patients from the southern region."),
    H(9, "Iskandar Fertility and Women's Clinic", "Johor", "Iskandar Puteri",
      ["fertility", "gynaecology"], ["counselling"], ["English", "Malay", "Mandarin"],
      "IVF, egg freezing and gynaecology consultations."),
    H(10, "Bandar Hilir Heritage Hospital", "Melaka", "Melaka City",
       ["orthopaedics", "urology", "cardiology"], ["ferry terminal pickup", "interpreter"],
       ["English", "Malay", "Bahasa Indonesia"], "Hospital in the historic city centre with urology and joint care."),
    H(11, "Sungai Sarawak Medical Centre", "Sarawak", "Kuching",
       ["oncology", "radiotherapy", "general medicine"], ["patient hostel referral"], ["English", "Malay", "Iban", "Mandarin"],
       "Cancer treatment centre with radiotherapy and chemotherapy day wards."),
    H(12, "Miri Coastal Hospital", "Sarawak", "Miri",
       ["general surgery", "orthopaedics"], ["airport pickup"], ["English", "Malay"],
       "District specialist hospital for surgery and fracture care."),
    H(13, "Kinabalu Highlands Rehabilitation Centre", "Sabah", "Kota Kinabalu",
       ["rehabilitation", "physiotherapy", "stroke care"], ["wheelchair loan", "caregiver training"],
       ["English", "Malay", "Kadazandusun"], "Post-operative and stroke rehabilitation with hydrotherapy."),
    H(14, "Kinta Valley Dental Centre", "Perak", "Ipoh",
       ["dentistry", "oral surgery"], ["same-day appointments"], ["English", "Malay", "Cantonese"],
       "Dental implants, root canal treatment and wisdom tooth surgery."),
    H(15, "Alor Setar Skin and Hair Clinic", "Kedah", "Alor Setar",
       ["dermatology"], ["teledermatology follow-up"], ["English", "Malay", "Thai"],
       "Eczema, psoriasis, acne and hair loss treatment."),
    H(16, "Kota Bharu Kidney Care Centre", "Kelantan", "Kota Bharu",
       ["nephrology", "dialysis"], ["holiday dialysis booking"], ["English", "Malay"],
       "Haemodialysis sessions for residents and visiting dialysis patients."),
    # ---- treatments (12) ----
    T(1, "Knee Replacement Surgery", "orthopaedics",
      "Replaces a worn knee joint with an implant to relieve arthritis pain.", "inpatient"),
    T(2, "Hip Replacement Surgery", "orthopaedics",
      "Replaces a damaged hip joint; usually followed by physiotherapy.", "inpatient"),
    T(3, "Coronary Artery Bypass Grafting", "cardiothoracic surgery",
      "Open-heart operation that reroutes blood around blocked heart arteries.", "inpatient"),
    T(4, "Coronary Angioplasty and Stenting", "cardiology",
      "A catheter opens a narrowed heart artery and places a stent.", "inpatient"),
    T(5, "Cataract Surgery", "ophthalmology",
      "Removes a cloudy lens and inserts an artificial intraocular lens.", "day case"),
    T(6, "In Vitro Fertilisation Cycle", "fertility",
      "Eggs are fertilised in a laboratory and an embryo is transferred to the womb.", "outpatient"),
    T(7, "Executive Health Screening Package", "preventive medicine",
      "Blood tests, imaging and a doctor review; known locally as pemeriksaan kesihatan.", "outpatient"),
    T(8, "Dental Implant Placement", "dentistry",
      "A titanium post is placed in the jaw to support a replacement tooth.", "outpatient"),
    T(9, "Colonoscopy", "gastroenterology",
      "Camera examination of the large bowel, often with sedation.", "day case"),
    T(10, "Haemodialysis Session", "nephrology",
      "Filters the blood of patients with kidney failure, usually three times a week.", "outpatient"),
    T(11, "Radiotherapy Course", "oncology",
      "High-energy radiation directed at a tumour over several sessions.", "outpatient"),
    T(12, "Stroke Rehabilitation Programme", "rehabilitation",
      "Physiotherapy, speech and occupational therapy after a stroke.", "inpatient or outpatient"),
    # ---- accommodation (10) ----
    A(1, "Jalan Ampang Serviced Suites", "W.P. Kuala Lumpur", "Kuala Lumpur", "Seri Harapan Heart Institute",
      ["step-free entrance", "roll-in shower", "lift"], "Serviced apartments with a kitchenette, suited to long stays."),
    A(2, "Bukit Damai Recovery Residence", "W.P. Kuala Lumpur", "Kuala Lumpur", "Bukit Damai Orthopaedic Hospital",
      ["wheelchair-accessible rooms", "grab bars", "lift"], "Rooms for patients recovering from joint surgery."),
    A(3, "Shah Alam Lakeside Inn", "Selangor", "Shah Alam", "Taman Sentosa Medical Centre",
      ["ground-floor rooms"], "Budget inn beside the lake gardens."),
    A(4, "Gurney Seafront Apartments", "Pulau Pinang", "George Town", "Pulau Mutiara General Hospital",
      ["lift", "accessible bathroom"], "Sea-view apartments with a kitchen; family rooms available."),
    A(5, "Lebuh Chulia Heritage Guesthouse", "Pulau Pinang", "George Town", "Gurney Bay Wellness Clinic",
      [], "Shophouse guesthouse with steep stairs; no lift."),
    A(6, "Tebrau Business Hotel", "Johor", "Johor Bahru", "Selat Tebrau Specialist Hospital",
      ["wheelchair-accessible rooms", "lift"], "City hotel near the border checkpoint."),
    A(7, "Melaka Riverside Lodge", "Melaka", "Melaka City", "Bandar Hilir Heritage Hospital",
      ["step-free entrance"], "Lodge on the river walk, a short ride from the old town."),
    A(8, "Kuching Waterfront Stay", "Sarawak", "Kuching", "Sungai Sarawak Medical Centre",
      ["lift", "accessible bathroom"], "Hotel on the waterfront with halal breakfast."),
    A(9, "Tanjung Aru Care Home Stay", "Sabah", "Kota Kinabalu", "Kinabalu Highlands Rehabilitation Centre",
      ["wheelchair-accessible rooms", "caregiver room"], "Stay with a room for a family caregiver."),
    A(10, "Ipoh Old Town Rooms", "Perak", "Ipoh", "Kinta Valley Dental Centre",
       ["ground-floor rooms"], "Small rooms in the old town near cafes."),
    # ---- local transport (8) ----
    L(1, "KL Accessible Van Service", "W.P. Kuala Lumpur", "van",
      ["wheelchair ramp", "space for one wheelchair"], "Pre-booked van between hotels, hospitals and the airport."),
    L(2, "Klang Valley Patient Shuttle", "Selangor", "shuttle bus",
      ["low floor"], "Scheduled shuttle linking Shah Alam and Petaling Jaya clinics."),
    L(3, "Penang Ferry Transfer Desk", "Pulau Pinang", "ferry and car",
      ["assistance at the jetty"], "Meets patients at the ferry terminal and drives them to hospital."),
    L(4, "Johor Border Car Transfer", "Johor", "car", [],
      "Private car from the checkpoint to hospitals in Johor Bahru."),
    L(5, "Melaka Trishaw Tour", "Melaka", "trishaw", [],
      "Sightseeing ride in the old town; not suitable for wheelchairs."),
    L(6, "Kuching Airport Taxi Counter", "Sarawak", "taxi", ["boot space for a folding wheelchair"],
      "Fixed-route taxis from the airport to the city."),
    L(7, "Kota Kinabalu Rehab Transport", "Sabah", "van", ["wheelchair lift"],
      "Daily trips between home stays and the rehabilitation centre."),
    L(8, "Ipoh Railway Station Shuttle", "Perak", "shuttle bus", [],
      "Connects the railway station to the old town."),
    # ---- travel notes (6): generic planning text, NOT rules or policies ----
    N(1, "Planning note: bring your medical records",
      "Carry recent test results, imaging and a list of medicines to your first appointment."),
    N(2, "Planning note: travelling with a companion",
      "A companion can help after surgery; book a room with space for a caregiver."),
    N(3, "Planning note: dialysis while travelling",
      "Book dialysis sessions before you travel and bring your latest blood results."),
    N(4, "Planning note: flying after surgery",
      "Ask your surgeon when it is safe to fly; this note gives no time limit."),
    N(5, "Planning note: halal and vegetarian food",
      "Hospitals and hotels may offer halal or vegetarian meals; ask when booking."),
    N(6, "Planning note: travelling between states",
      "Check road travel time between states and plan rest stops for patients after treatment."),
]


def build() -> dict:
    ids = [r[1] for r in RECORDS]
    assert len(ids) == len(set(ids)), "duplicate record id"
    records = [{
        "entity_id": eid, "category": cat, "name": name, "data": data,
        "provenance": {"source": "GoWell MY synthetic evaluation corpus v2 (author-written)", "source_url": None,
                       "is_mock_data": True, "verification_status": "synthetic", "label": LABEL},
    } for cat, eid, name, data in RECORDS]
    body = json.dumps(records, ensure_ascii=False, sort_keys=True)
    return {"corpus_id": "gowellmy-rag-method-corpus", "version": "2.0.0", "created": "2026-11-23",
            "synthetic": True, "label": LABEL,
            "statement": ("Author-written fictional records for a controlled retrieval comparison. "
                          "Contains no prices, ratings, doctors, accreditations or medical durations. "
                          "Never present as real Malaysian healthcare data."),
            "record_count": len(records), "records_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            "records": records}


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"{OUT} exists; the corpus is never overwritten (make a new version)")
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
