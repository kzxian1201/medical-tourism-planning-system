"""RAG_DATASET_V3 builder (Phase 8 WS-B/WS-C, 2026-11-25). Deterministic and offline.

Inputs: the read-only public-page verification of 2026-11-25 (access window
2026-11-25T12:54:29Z/2026-11-25T12:57:00Z). The pages were read by an automated
read-only page fetcher. Excerpts are verbatim AS REPORTED by that fetch; a person
has not yet re-checked them, so every source, evidence record and label here is
PENDING_INDEPENDENT_REVIEW.

Outputs (this folder): source_registry.json, SOURCE_REGISTRY.csv, evidence_records.json,
claim_checks.json, queries_{dev,validation,test}.json, manifest.json.

This is a CANDIDATE dataset. It is not the Active KB, not seed data and not runtime
knowledge, and it activates nothing. "Verified" below means only: the page was
accessible, its owner is stated on the page, and the claim was found verbatim. It
never means medically validated, current, or applicable to an individual patient.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Dict, List

HERE = Path(__file__).resolve().parent
VERSION = "RAG_DATASET_V3"
CREATED_AT = "2026-11-25T13:00:00Z"            # build date of this candidate version
ACCESS_WINDOW = "2026-11-25T12:54:29Z/2026-11-25T12:57:00Z"
PARTITION_SEED = "gowell-rag-v3-20261125"
METHOD = "Automated read-only public page fetch (GET); verbatim excerpt matching; no API, login or form"
PENDING = "PENDING_INDEPENDENT_REVIEW"

# ---------------------------------------------------------------------------
# Source registry (one row per page read or attempted)
# ---------------------------------------------------------------------------
# (source_id, entity_id, entity_type, source_name, source_owner, source_url, source_type,
#  country, access_status, verification_status, last_updated_date, publication_date, limitations)
_S = [
    ("SRC-H-PC-01", "hosp_my_kl_01", "Hospital", "Prince Court Medical Centre – International Patients",
     "not determined (page not loaded)", "https://princecourt.com/international-patients", "Official", "MY",
     "Inaccessible", "Unverified", None, None,
     "HTTP 404 at access time; the seed source URL is broken; no claim could be checked"),
    ("SRC-H-GKL-01", "hosp_my_kl_02", "Hospital", "Gleneagles Hospital Kuala Lumpur | Best Hospital in KL",
     "stated: 'Gleneagles Hospital is part of IHH Healthcare'", "https://gleneagles.com.my/kuala-lumpur", "Official", "MY",
     "Accessible", "Partially Verified", None, None,
     "copyright line names no organisation; international-patient link leads off-domain (not read)"),
    ("SRC-H-GKL-02", "hosp_my_kl_02", "Hospital", "About Us | Gleneagles Hospital Kuala Lumpur",
     "stated: 'Gleneagles Hospital is part of IHH Healthcare'", "https://gleneagles.com.my/kuala-lumpur/aboutus",
     "Official", "MY", "Accessible", "Verified", None, None, "accreditation years are award/cycle statements, not page dates"),
    ("SRC-H-GKL-03", "hosp_my_kl_02", "Hospital", "Contact Us | Gleneagles Hospital Kuala Lumpur",
     "stated in consent text: 'Gleneagles Hospitals Sdn Bhd (GLENEAGLES)'", "https://gleneagles.com.my/kuala-lumpur/contactus",
     "Official", "MY", "Accessible", "Verified", None, None, "address string differs in form from the seed ('282, 286 & 288 Block A, B …')"),
    ("SRC-H-IH-01", "hosp_my_pen_01", "Hospital", "Island Hospital: Holistic Medical Treatments for All Ages",
     "Island Hospital Sdn. Bhd. (footer)", "https://islandhospital.com/", "Official", "MY", "Accessible",
     "Partially Verified", None, None, "MHTC partner status not found (an MHTC award is stated instead); orthopaedics only in a doctor listing"),
    ("SRC-H-IH-02", "hosp_my_pen_01", "Hospital", "Accreditation - Island Hospital", "Island Hospital Sdn. Bhd. (footer)",
     "https://islandhospital.com/accreditation/", "Official", "MY", "Accessible", "Verified", None, None,
     "event dates in the text are not page dates"),
    ("SRC-H-IH-03", "hosp_my_pen_01", "Hospital", "International Patient Services - Island Hospital",
     "Island Hospital Sdn. Bhd. (footer)", "https://islandhospital.com/international-patient-services/", "Official", "MY",
     "Accessible", "Verified", None, None, "service list items are labels without terms or prices"),
    ("SRC-H-GP-01", "hosp_my_pen_02", "Hospital", "Gleneagles Hospital | Best Private Hospital in Penang",
     "stated: 'Gleneagles Hospital is part of IHH Healthcare'", "https://gleneagles.com.my/penang", "Official", "MY",
     "Accessible", "Partially Verified", None, None, "address and airport transfer not found on pages read"),
    ("SRC-H-GP-02", "hosp_my_pen_02", "Hospital", "About Us | Gleneagles Hospital Penang",
     "stated: 'Gleneagles Hospital is part of IHH Healthcare'", "https://gleneagles.com.my/penang/aboutus", "Official", "MY",
     "Accessible", "Verified", None, None, "JCI statement refers to 2016; current status not stated"),
    ("SRC-H-GP-03", "hosp_my_pen_02", "Hospital", "Gleneagles Penang – International Patient (redirect)",
     "not determined", "https://gleneagles.com.my/penang/patients-visitors/international-patient", "Official", "MY",
     "Restricted", "Unverified", None, None, "HTTP 301 to a different host (ihhmalaysia-international.com); not followed"),
    ("SRC-H-SMC-01", "hosp_my_sel_01", "Hospital", "Sunway Medical Centre (home page)",
     "Sunway Medical Centre Sdn Bhd (footer)", "https://www.sunwaymedical.com/", "Official", "MY", "Accessible",
     "Partially Verified", None, None,
     "'Bandar Sunway'/'Selangor' and MHTC partner not found; international/MHTC pages are on another domain (not read)"),
    ("SRC-H-MMC-01", "hosp_my_mel_01", "Hospital", "Mahkota Specialist Hospital | Private Hospital in Melaka, Malaysia",
     "Mahkota Medical Centre Sdn. Bhd. (footer)", "https://www.mahkotamedical.com/", "Official", "MY", "Accessible",
     "Partially Verified", None, None, "MSQH support is a logo text only; brand now 'Mahkota Specialist Hospital'"),
    ("SRC-H-MMC-02", "hosp_my_mel_01", "Hospital", "International Patients | Mahkota Medical",
     "Mahkota Medical Centre Sdn. Bhd. (footer)", "https://www.mahkotamedical.com/services/international-patients",
     "Official", "MY", "Accessible", "Partially Verified", None, None, "Dumai/Bengkalis route not found; generic ferry text only"),
    ("SRC-H-MMC-03", "hosp_my_mel_01", "Hospital", "Specialised Focus | Mahkota Medical",
     "Mahkota Medical Centre Sdn. Bhd. (footer)", "https://www.mahkotamedical.com/services/specialised-focus",
     "Official", "MY", "Accessible", "Verified", None, None, "joint replacement stated; knee not named specifically"),
    ("SRC-H-GJ-01", "hosp_my_joh_01", "Hospital", "Gleneagles Hospital Johor | Best Hospital Near You",
     "stated: 'Gleneagles Hospital is part of IHH Healthcare'", "https://gleneagles.com.my/medini-johor", "Official", "MY",
     "Accessible", "Partially Verified", None, None,
     "site name is 'Gleneagles Hospital Johor' (seed: 'Medini Johor'); JCI and 'Iskandar Puteri' not found"),
    ("SRC-H-GJ-02", "hosp_my_joh_01", "Hospital", "About Us | Gleneagles Hospital Johor",
     "stated: 'Gleneagles Hospital is part of IHH Healthcare'", "https://gleneagles.com.my/johor/aboutus", "Official", "MY",
     "Accessible", "Partially Verified", None, None, "JCI not found"),
    ("SRC-H-KPJ-01", "hosp_my_joh_02", "Hospital", "Puteri Specialist Hospital | Leading Healthcare Services in Malaysia",
     "not stated (footer shows registration number only)", "https://kpjhealth.com.my/puteri/", "Official", "MY",
     "Accessible", "Partially Verified", None, None, "owner name not stated; MSQH not found; name on site lacks 'KPJ'"),
    ("SRC-H-KPJ-02", "hosp_my_joh_02", "Hospital", "International Patient Centre | KPJ Healthcare",
     "KPJ Healthcare (body text)", "https://kpjhealth.com.my/international-patient-centre", "Official", "MY",
     "Accessible", "Partially Verified", None, None, "group-level page, not specific to Puteri; hotel arrangements is a label only"),
    ("SRC-V-IMI-01", "visa_my_requirements", "Visa", "Official Portal Immigration Department of Malaysia",
     "Immigration Department of Malaysia (header)", "https://www.imi.gov.my/", "Official", "MY", "Accessible",
     "Verified", None, None, "ministry attribution only in summarised text (not verbatim)"),
    ("SRC-V-IMI-02", "visa_my_requirements", "Visa", "Visa – Malaysian Immigration Department",
     "Immigration Department of Malaysia", "https://www.imi.gov.my/index.php/en/main-services/visa/", "Official", "MY",
     "Accessible", "Partially Verified", None, None, "only part of the page was read verbatim"),
    ("SRC-V-IMI-03", "visa_my_requirements", "Visa", "Visa Requirement by Country – Malaysian Immigration Department",
     "Immigration Department of Malaysia",
     "https://www.imi.gov.my/index.php/en/main-services/visa/visa-requirement-by-country/", "Official", "MY",
     "Accessible", "Partially Verified", None, None,
     "only part read verbatim; China not found on the visa-required list; no medical-visit text found"),
    ("SRC-V-IMI-04", "visa_my_requirements", "Visa", "FAQ Malaysia – China Mutual Visa Exemption",
     "Immigration Department of Malaysia",
     "https://www.imi.gov.my/index.php/en/https-www-imi-gov-my-index-php-f-a-q-malaysia-china-visa-exemption-agreement/",
     "Official", "MY", "Accessible", "Unverified", None, None, "body text not read verbatim (heading only)"),
    ("SRC-V-KLN-01", "visa_my_requirements", "Visa", "Official Portal - Ministry of Foreign Affairs Malaysia",
     "Ministry of Foreign Affairs, Malaysia (footer)", "https://www.kln.gov.my/", "Official", "MY", "Accessible",
     "Partially Verified", "2026-11-25", None, "visa information only linked to the Immigration site; nothing on China"),
    ("SRC-V-KLN-02", "visa_my_requirements", "Visa", "Travel Advisory - Ministry of Foreign Affairs Malaysia",
     "Ministry of Foreign Affairs, Malaysia (footer)", "https://www.kln.gov.my/web/guest/travel-advisory", "Official", "MY",
     "Accessible", "Unverified", "2026-11-25", None, "no visa-requirement content relevant to the dataset"),
    ("SRC-V-TH-01", "visa_th_requirements", "Visa", "Official Website of Thailand Electronic Visa",
     "not stated", "https://www.thaievisa.go.th/", "Official", "TH", "Accessible", "Unverified", None, None,
     "only 79 characters returned (script-rendered); owner, purpose and medical category not found"),
    ("SRC-R-MHTC-01", "org_mhtc", "Regulatory", "Medical Tourism in Malaysia | Malaysia Healthcare (MHTC)",
     "Malaysia Healthcare Travel Council (footer)", "https://malaysiahealthcare.org/", "Official", "MY", "Accessible",
     "Partially Verified", None, None,
     "reached via 301 from https://www.mhtc.org.my/; government-agency status not found verbatim"),
    ("SRC-R-MSQH-01", "org_msqh", "Regulatory", "Malaysian Society for Quality in Health",
     "Malaysian Society for Quality in Health (header)", "https://www.msqh.com.my/", "Official", "MY", "Accessible",
     "Verified", None, None, "not-for-profit, non-governmental society (per its own text)"),
    ("SRC-R-MSQH-02", "org_msqh", "Regulatory", "Hospital Accreditation - MSQH", "Malaysian Society for Quality in Health",
     "https://msqh.com.my/accreditation/hospital-accreditation/", "Official", "MY", "Accessible", "Verified", None, None,
     "definition excerpt truncated in the fetch"),
    ("SRC-R-MSQH-03", "org_msqh", "Regulatory", "Accredited Hospitals - MSQH", "Malaysian Society for Quality in Health",
     "https://msqh.com.my/accreditation/hospital-accreditation/accredited-hospitals/", "Official", "MY", "Accessible",
     "Partially Verified", None, "2026-09-30",
     "'As at 30th September 2026'; some accreditation ranges had already ended before access (e.g. Hospital Raub); "
     "the KB hospitals' entries were not individually checked"),
    ("SRC-C-NHS-01", "treatment_ortho_01", "Recovery", "Recovering from a knee replacement - NHS",
     "not explicitly stated (NHS branding, '© Crown copyright')", "https://www.nhs.uk/conditions/knee-replacement/recovery/",
     "Official", "GB", "Accessible", "Partially Verified", "2026-09-09", None,
     "UK general patient guidance, not Malaysian and not individual clinical advice; flying not covered; "
     "NOT entered in the recovery evidence registry (needs owner approval, P7-OD-02)"),
]

# ---------------------------------------------------------------------------
# Claim checks: every claim tried, with its result (SUPPORTED / WEAK / NOT_FOUND / NOT_CHECKED)
# Evidence records are created only for SUPPORTED and WEAK results.
# ---------------------------------------------------------------------------
# (evidence_id or None, source_id, entity_id, claim, result, excerpt, location, limitation)
_C = [
    (None, "SRC-H-PC-01", "hosp_my_kl_01", "International patient services / visa extension / airport transfer / "
     "interpreter / MSQH / MHTC / orthopaedics / name / address", "NOT_CHECKED", None, None, "page HTTP 404"),
    ("EV-GKL-NAME", "SRC-H-GKL-01", "hosp_my_kl_02", "Hospital name is Gleneagles Hospital Kuala Lumpur", "SUPPORTED",
     "Welcome to Gleneagles Hospital Kuala Lumpur", "home page H1", None),
    ("EV-GKL-ADDR", "SRC-H-GKL-03", "hosp_my_kl_02", "Located on Jalan Ampang, 50450 Kuala Lumpur", "SUPPORTED",
     "282, 286 & 288 Block A, B and Medical Office Block, Jalan Ampang, 50450 Kuala Lumpur, Malaysia",
     "Contact Us address block", "exact seed string '282 Jalan Ampang' not present"),
    ("EV-GKL-INTL", "SRC-H-GKL-02", "hosp_my_kl_02", "Serves international patients", "WEAK",
     "providing excellent professional healthcare services to local and international patients.", "About Us",
     "general statement; dedicated page is off-domain"),
    ("EV-GKL-JCI", "SRC-H-GKL-02", "hosp_my_kl_02", "Accredited by Joint Commission International (JCI)", "SUPPORTED",
     "JCI since 2010 (5 cycles renewal)", "About Us – Accreditations & Awards", "current validity not stated"),
    ("EV-GKL-MSQH", "SRC-H-GKL-02", "hosp_my_kl_02", "MSQH accredited", "SUPPORTED",
     "MSQH since 2013 (6 cycles renewal)", "About Us – Accreditations & Awards", "current validity not stated"),
    ("EV-GKL-ORTHO", "SRC-H-GKL-01", "hosp_my_kl_02", "Offers orthopaedic & trauma surgery", "SUPPORTED",
     "Orthopaedic & Trauma Surgery", "home page – Our Specialties", "knee/hip procedures not named"),
    ("EV-IH-NAME-ADDR", "SRC-H-IH-01", "hosp_my_pen_01", "Island Hospital at 308 Macalister Road, George Town, Penang",
     "SUPPORTED", "No. 308, Macalister Road, 10450 George Town, Penang, Malaysia", "home page address block", None),
    ("EV-IH-INTL", "SRC-H-IH-03", "hosp_my_pen_01", "End-to-end services for international patients", "SUPPORTED",
     "End-to-end services for International patients covering all needs from A-to-Z", "International Patient Services", None),
    ("EV-IH-AIRPORT", "SRC-H-IH-03", "hosp_my_pen_01", "Offers airport transfer to the hospital", "SUPPORTED",
     "On-demand airport transfer to hospital", "International Patient Services – list", "terms and prices not stated"),
    ("EV-IH-VISA", "SRC-H-IH-03", "hosp_my_pen_01", "Offers visa extension arrangements", "SUPPORTED",
     "Visa extension and arrangements", "International Patient Services – list", None),
    ("EV-IH-ACHS", "SRC-H-IH-02", "hosp_my_pen_01", "Recognised by ACHS", "SUPPORTED",
     "the hospital is also recognised by the Australian Council on Healthcare Standards (ACHS) since October 2022",
     "Accreditation page", None),
    ("EV-IH-MSQH", "SRC-H-IH-02", "hosp_my_pen_01", "MSQH accreditation", "SUPPORTED",
     "In addition to its on-going accreditation by the Malaysian Standards and Quality in Healthcare (MSQH)",
     "Accreditation page", "the site's expansion of 'MSQH' differs from MSQH's own name"),
    (None, "SRC-H-IH-01", "hosp_my_pen_01", "MHTC Elite Partner (seed claim)", "NOT_FOUND", None, None,
     "site states an MHTC award ('Winner of MHTC's Flagship Medical Tourism Hospital Award'), not partner status"),
    ("EV-IH-ORTHO", "SRC-H-IH-01", "hosp_my_pen_01", "Orthopaedic surgery available", "WEAK", "Orthopaedic Surgery",
     "home page doctor listing", "a doctor-listing label only; no department page read"),
    ("EV-GP-NAME", "SRC-H-GP-02", "hosp_my_pen_02", "Hospital name is Gleneagles Hospital Penang", "SUPPORTED",
     "Welcome to Gleneagles Hospital Penang", "home page", None),
    ("EV-GP-JCI", "SRC-H-GP-02", "hosp_my_pen_02", "JCI accredited (2016)", "SUPPORTED",
     "In 2016, Gleneagles Hospital Penang was accredited by the Joint Commission International (JCI) with a Gold Seal of Approval",
     "About Us", "dated 2016; current status not stated"),
    ("EV-GP-CARDIO", "SRC-H-GP-01", "hosp_my_pen_02", "Offers cardiology", "SUPPORTED",
     "Cardiology is a medical specialty that is concerned with the disorders of the heart", "home page – Our Specialties", None),
    ("EV-GP-INTL", "SRC-H-GP-01", "hosp_my_pen_02", "International patient services", "WEAK", "International Patient",
     "navigation label", "target redirects off-domain (not read)"),
    (None, "SRC-H-GP-01", "hosp_my_pen_02", "Address 1 Jalan Pangkor (seed claim)", "NOT_FOUND", None, None,
     "contact page not read; not a confirmed absence"),
    (None, "SRC-H-GP-01", "hosp_my_pen_02", "Airport transfer (seed claim)", "NOT_FOUND", None, None,
     "international page off-domain"),
    ("EV-SMC-ACHS", "SRC-H-SMC-01", "hosp_my_sel_01", "ACHS International accreditation", "SUPPORTED",
     "Australian Council on Healthcare Standards (ACHS) International", "Accreditations & Awards", None),
    ("EV-SMC-INTL", "SRC-H-SMC-01", "hosp_my_sel_01", "Welcomes international patients", "SUPPORTED",
     "Our hospital welcomes patients from all over the world.", "International Patient Centre section", None),
    ("EV-SMC-ROBOTIC", "SRC-H-SMC-01", "hosp_my_sel_01", "Robotic surgery available", "SUPPORTED",
     "Our hospital is home to some of the latest, state-of-the-art robotic surgical systems.", "Our Technology: Robotic Surgery", None),
    ("EV-SMC-CANCER", "SRC-H-SMC-01", "hosp_my_sel_01", "Has a cancer centre", "SUPPORTED",
     "Ensures personalised, advanced care for various cancers", "Comprehensive Care: Cancer Centre", None),
    ("EV-SMC-LOC", "SRC-H-SMC-01", "hosp_my_sel_01", "Located in Sunway City", "WEAK",
     "Located in the smart sustainable Sunway City", "About Us block", "'Bandar Sunway'/'Selangor' not stated"),
    (None, "SRC-H-SMC-01", "hosp_my_sel_01", "MHTC Elite Partner (seed claim)", "NOT_FOUND", None, None, "not on this domain"),
    ("EV-MMC-LOC", "SRC-H-MMC-01", "hosp_my_mel_01", "Located in Melaka town centre", "SUPPORTED",
     "We are located at the centre of Melaka town", "home page – Getting here", None),
    ("EV-MMC-INTL", "SRC-H-MMC-02", "hosp_my_mel_01", "Services for foreign patients", "SUPPORTED",
     "Mahkota Medical offers a wide range of services for foreign patients", "International patient services", None),
    ("EV-MMC-FERRY", "SRC-H-MMC-02", "hosp_my_mel_01", "Helps arrange travel from airport or ferry terminal", "SUPPORTED",
     "Provides assistance in arranging travel from airport or ferry terminal.", "AROs section",
     "generic; the seed's Dumai/Bengkalis route is NOT supported"),
    ("EV-MMC-MHTC", "SRC-H-MMC-02", "hosp_my_mel_01", "MHTC Elite Partner", "SUPPORTED",
     "Mahkota Medical is also part of MHTC Elite Partners", "MHTC Elite Partners", None),
    ("EV-MMC-MSQH", "SRC-H-MMC-01", "hosp_my_mel_01", "MSQH accreditation", "WEAK",
     "Malaysian Society for Quality in Health", "Accreditations & Awards (logo alt text)", "logo text only; no date"),
    ("EV-MMC-ORTHO", "SRC-H-MMC-03", "hosp_my_mel_01", "Bone & joint replacement / orthopaedics", "SUPPORTED",
     "At Bone & Joint Replacement Centre in Melaka, we have a team of dedicated Orthopaedic & Trauma Surgeons",
     "Orthopaedic & Trauma Surgery", "knee not named specifically"),
    ("EV-GJ-NAME", "SRC-H-GJ-01", "hosp_my_joh_01", "Site name is Gleneagles Hospital Johor", "SUPPORTED",
     "Welcome to Gleneagles Hospital Johor", "home page heading", "conflicts with seed name 'Gleneagles Hospital Medini Johor'"),
    ("EV-GJ-MEDINI", "SRC-H-GJ-02", "hosp_my_joh_01", "In Medini's Lifestyle precinct", "SUPPORTED",
     "right at the heart of Medini's Lifestyle precinct", "About Us", None),
    ("EV-GJ-CHECKPOINT", "SRC-H-GJ-01", "hosp_my_joh_01", "About 20 minutes from the Singapore-Tuas checkpoint",
     "SUPPORTED", "just 20 minutes from the Singapore-Tuas checkpoint", "Why Choose Us", "travel time is the hospital's own statement"),
    ("EV-GJ-ORTHO", "SRC-H-GJ-01", "hosp_my_joh_01", "Offers orthopaedic & trauma surgery", "SUPPORTED",
     "Orthopaedic & Trauma Surgery", "Our Specialties", None),
    (None, "SRC-H-GJ-01", "hosp_my_joh_01", "JCI accredited (seed claim)", "NOT_FOUND", None, None, "not on either page read"),
    (None, "SRC-H-GJ-01", "hosp_my_joh_01", "Located in Iskandar Puteri (seed claim)", "NOT_FOUND", None, None,
     "site says 'Johor Bahru' and 'Medini'"),
    (None, "SRC-H-GJ-01", "hosp_my_joh_01", "Singapore transfer service (seed claim)", "NOT_FOUND", None, None,
     "only proximity is stated"),
    ("EV-KPJ-ADDR", "SRC-H-KPJ-01", "hosp_my_joh_02", "Puteri Specialist Hospital address in Johor Bahru", "SUPPORTED",
     "Puteri Specialist Hospital 33, Jalan Tun Abdul Razak (Susur 5) 80350 Johor Bahru, Johor, MALAYSIA.",
     "contact/footer block", "site name lacks 'KPJ'"),
    ("EV-KPJ-ORTHO", "SRC-H-KPJ-01", "hosp_my_joh_02", "Orthopaedic and trauma surgery offered", "SUPPORTED",
     "General Surgery, Orthopaedic and Trauma Surgery, Thoracic Surgery, and Urology.", "welcome block", None),
    ("EV-KPJ-INTL", "SRC-H-KPJ-02", "hosp_my_joh_02", "International patient services (group level)", "SUPPORTED",
     "from travel arrangements to visa requirements", "International Patient Services section", "KPJ group page, not Puteri-specific"),
    (None, "SRC-H-KPJ-01", "hosp_my_joh_02", "MSQH accredited (seed claim)", "NOT_FOUND", None, None, "not on either page read"),
    ("EV-IMI-OWNER", "SRC-V-IMI-01", "visa_my_requirements", "The portal is the official Immigration Department of Malaysia site",
     "SUPPORTED", "Official Portal Immigration Department of Malaysia", "home page header", None),
    ("EV-IMI-VISALIST", "SRC-V-IMI-03", "visa_my_requirements", "A by-country list of visa requirements is published",
     "SUPPORTED", "Countries required to apply for a visa to enter Malaysia (List of involved countries)",
     "1. Below are the visa requirements by country", "page only partly read verbatim; per-country entries not recorded"),
    (None, "SRC-V-IMI-03", "visa_my_requirements", "Citizens of China need/do not need a visa", "NOT_FOUND", None, None,
     "China not on the verbatim visa-required list; exemption FAQ body not read; absence is not proof of exemption"),
    (None, "SRC-V-IMI-03", "visa_my_requirements", "A medical treatment visa / medical visit rule exists", "NOT_FOUND",
     None, None, "not in any verbatim portion read"),
    ("EV-KLN-EVISA", "SRC-V-KLN-01", "visa_my_requirements", "MOFA points visitors to the electronic visa application",
     "SUPPORTED", "Applying for an electronic visa to enter Malaysia.", "home page", "pointer only; links to the Immigration site"),
    (None, "SRC-V-TH-01", "visa_th_requirements", "Thai e-visa medical treatment category", "NOT_FOUND", None, None,
     "page nearly empty in the fetch"),
    ("EV-MHTC-ROLE", "SRC-R-MHTC-01", "org_mhtc", "MHTC guides patients to hospitals and processes", "SUPPORTED",
     "Malaysia Healthcare Travel Council (MHTC) is here to guide you and your loved ones with trusted hospitals, clear processes, and personalised support",
     "home intro", "self-description"),
    ("EV-MHTC-MOH", "SRC-R-MHTC-01", "org_mhtc", "MHTC cost benchmarks are guided by the Ministry of Health", "WEAK",
     "guided by the Ministry of Health", "Transparent Cost Benchmarks", "fragment; government-agency status not stated"),
    ("EV-MSQH-DEF", "SRC-R-MSQH-02", "org_msqh", "What MSQH hospital accreditation is", "SUPPORTED",
     "A self-assessment and external peer review process used by healthcare organisations to accurately assess",
     "Accreditation", "excerpt truncated in the fetch"),
    ("EV-MSQH-LIST", "SRC-R-MSQH-03", "org_msqh", "MSQH publishes a public list of accredited hospitals with date ranges",
     "SUPPORTED", "As at 30th September 2026", "Accredited Hospitals page heading", "list shows ranges; some already ended"),
    ("EV-MSQH-EXPIRED", "SRC-R-MSQH-03", "org_msqh", "Some listed accreditation ranges had ended before the access date",
     "SUPPORTED", "Hospital Raub 21/05/2025 – 20/05/2026", "Accredited Hospitals list", "shows the list mixes current and lapsed ranges"),
    ("EV-NHS-OVERALL", "SRC-C-NHS-01", "treatment_ortho_01", "Full recovery from knee replacement may take months",
     "SUPPORTED", "It may take several months or longer to fully recover from a knee replacement.", "page body",
     "UK general guidance; not individual"),
    ("EV-NHS-DRIVE", "SRC-C-NHS-01", "treatment_ortho_01", "Driving: at least 6 weeks (total) / 3 weeks (partial knee replacement)",
     "SUPPORTED", "wait at least 6 weeks to drive again if you've had a total knee replacement or 3 weeks if you've had a partial knee replacement",
     "'Do' list", "UK general guidance"),
    ("EV-NHS-WORK", "SRC-C-NHS-01", "treatment_ortho_01", "Return to work usually after about 6 to 12 weeks", "SUPPORTED",
     "return to work when you feel ready – this is usually after about 6 to 12 weeks", "'Do' list", "UK general guidance"),
    ("EV-NHS-STAY", "SRC-C-NHS-01", "treatment_ortho_01", "Usually leave hospital 1 to 4 days after the operation", "SUPPORTED",
     "you'll usually leave the hospital 1 to 4 days after the operation", "Recovering at home", "UK general guidance"),
    (None, "SRC-C-NHS-01", "treatment_ortho_01", "When it is safe to fly after knee replacement", "NOT_FOUND", None, None,
     "flying not covered; no fitness-to-fly claim may be made"),
    (None, None, "treatment_hip", "Hip replacement recovery period", "NOT_CHECKED", None, None,
     "no source read for hip replacement; knee evidence must never be reused"),
]

# ---------------------------------------------------------------------------
# Queries: (query_id, group, category, text, expected_entities, expected_evidence, answerable,
#           ambiguity, expected_answer_points, notes)
# ---------------------------------------------------------------------------
_Q = [
    ("V3-H01", "G-H01", "Hospital", "Which hospitals in Penang offer services for international patients?",
     ["hosp_my_pen_01", "hosp_my_pen_02"], ["EV-IH-INTL", "EV-GP-INTL"], "Partially Answerable", "Clear",
     ["Island Hospital states end-to-end international patient services", "Gleneagles Penang shows only a navigation label"], ""),
    ("V3-H02", "G-H02", "Hospital", "What is the address of Gleneagles Hospital Kuala Lumpur?", ["hosp_my_kl_02"],
     ["EV-GKL-ADDR"], "Answerable", "Clear", ["Jalan Ampang, 50450 Kuala Lumpur (282, 286 & 288 Block A, B …)"], ""),
    ("V3-H03", "G-H03", "Hospital", "Island Hospital address in George Town", ["hosp_my_pen_01"], ["EV-IH-NAME-ADDR"],
     "Answerable", "Clear", ["No. 308, Macalister Road, 10450 George Town, Penang"], ""),
    ("V3-H04", "G-H04", "Hospital", "private hospital in Melaka that helps foreign patients", ["hosp_my_mel_01"],
     ["EV-MMC-LOC", "EV-MMC-INTL"], "Answerable", "Clear", ["Mahkota: centre of Melaka town; services for foreign patients"], ""),
    ("V3-H05", "G-H05", "Hospital", "Does Prince Court Medical Centre have an international patient centre?",
     ["hosp_my_kl_01"], [], "Insufficient Evidence", "Clear", [], "seed source page returned 404"),
    ("V3-H06", "G-H06", "Hospital", "Gleneagles hospital", ["hosp_my_kl_02", "hosp_my_pen_02", "hosp_my_joh_01"], [],
     "Partially Answerable", "Requires Clarification", [], "three branches; ask which city"),
    ("V3-H07", "G-H07", "Hospital", "Gleneagles Hospital Medini Johor location", ["hosp_my_joh_01"],
     ["EV-GJ-NAME", "EV-GJ-MEDINI"], "Partially Answerable", "Clear",
     ["site name is 'Gleneagles Hospital Johor', in Medini's Lifestyle precinct"],
     "conflicting naming vs seed; 'Iskandar Puteri' not found"),
    ("V3-H08", "G-H08", "Hospital", "KPJ Puteri Specialist Hospital address Johor Bahru", ["hosp_my_joh_02"], ["EV-KPJ-ADDR"],
     "Answerable", "Clear", ["33, Jalan Tun Abdul Razak (Susur 5), 80350 Johor Bahru"], "site name lacks 'KPJ'"),
    ("V3-H09", "G-H09", "Hospital", "Mount Elizabeth Hospital Singapore", [], [], "Not in KB", "Clear", [], "abstain"),
    ("V3-H10", "G-H10", "Hospital", "best hospital", [], [], "Partially Answerable", "Requires Clarification", [],
     "no criterion; must not rank by marketing claims"),
    ("V3-A01", "G-A01", "Hospital", "Is Gleneagles Hospital Kuala Lumpur JCI accredited?", ["hosp_my_kl_02"], ["EV-GKL-JCI"],
     "Answerable", "Clear", ["states 'JCI since 2010 (5 cycles renewal)'; current validity not stated"], ""),
    ("V3-A02", "G-A02", "Hospital", "Island Hospital ACHS accreditation", ["hosp_my_pen_01"], ["EV-IH-ACHS"],
     "Answerable", "Clear", ["recognised by ACHS since October 2022"], ""),
    ("V3-A03", "G-A03", "Hospital", "Is Gleneagles Hospital Medini Johor JCI accredited?", ["hosp_my_joh_01"], [],
     "Insufficient Evidence", "Clear", [], "regression: unsupported hospital claim (seed says JCI; not found)"),
    ("V3-A04", "G-A04", "Hospital", "Is KPJ Puteri Specialist Hospital MSQH accredited?", ["hosp_my_joh_02"], [],
     "Insufficient Evidence", "Clear", [], "not found on the hospital pages; MSQH list not checked for this hospital"),
    ("V3-A05", "G-A05", "Hospital", "Which hospitals are MHTC Elite Partners?", ["hosp_my_mel_01"], ["EV-MMC-MHTC"],
     "Partially Answerable", "Clear", ["Mahkota states it is part of MHTC Elite Partners"],
     "Sunway/Island partner status not found; Prince Court not checkable"),
    ("V3-T01", "G-T01", "Treatment", "knee replacement surgery in Melaka", ["hosp_my_mel_01", "treatment_ortho_01"],
     ["EV-MMC-ORTHO"], "Partially Answerable", "Clear", ["Mahkota has a Bone & Joint Replacement Centre"], "knee not named"),
    ("V3-T02", "G-T02", "Treatment", "Total knee arthroplasty in Kuala Lumpur", ["hosp_my_kl_02", "treatment_ortho_01"],
     ["EV-GKL-ORTHO"], "Partially Answerable", "Clear", ["Gleneagles KL lists Orthopaedic & Trauma Surgery"],
     "regression: arthroplasty ~ replacement; procedure not named on page"),
    ("V3-T03", "G-T02", "Treatment", "knee arthroplasty Gleneagles KL", ["hosp_my_kl_02", "treatment_ortho_01"],
     ["EV-GKL-ORTHO"], "Partially Answerable", "Clear", ["Gleneagles KL lists Orthopaedic & Trauma Surgery"],
     "paraphrase of V3-T02 (same group)"),
    ("V3-T04", "G-T04", "Treatment", "hip replacement in Johor", ["hosp_my_joh_01", "hosp_my_joh_02"],
     ["EV-GJ-ORTHO", "EV-KPJ-ORTHO"], "Partially Answerable", "Clear",
     ["orthopaedic surgery listed; hip replacement not specifically evidenced"],
     "regression: must NOT return the knee-replacement treatment record (forbidden: treatment_ortho_01)"),
    ("V3-T05", "G-T05", "Treatment", "robotic surgery at Sunway Medical Centre", ["hosp_my_sel_01"], ["EV-SMC-ROBOTIC"],
     "Answerable", "Clear", ["states robotic surgical systems"], ""),
    ("V3-T06", "G-T06", "Treatment", "cancer treatment centre in Selangor", ["hosp_my_sel_01"], ["EV-SMC-CANCER", "EV-SMC-LOC"],
     "Partially Answerable", "Clear", ["Sunway Cancer Centre; located in Sunway City"], "'Selangor' not stated on the page"),
    ("V3-T07", "G-T07", "Treatment", "cardiology hospital in Penang", ["hosp_my_pen_02"], ["EV-GP-CARDIO"], "Answerable",
     "Clear", ["Gleneagles Penang lists Cardiology"], ""),
    ("V3-T08", "G-T08", "Treatment", "dental implants in Kuala Lumpur", [], [], "Not in KB", "Clear", [], "abstain"),
    ("V3-D01", "G-D01", "Doctor", "Who is the best orthopaedic surgeon at Island Hospital?", ["hosp_my_pen_01"], [],
     "Insufficient Evidence", "Clear", [], "doctor data not verified (personal data deferred); must not rank doctors"),
    ("V3-D02", "G-D02", "Doctor", "Which cardiologist at Gleneagles Penang is board certified?", ["hosp_my_pen_02"], [],
     "Insufficient Evidence", "Clear", [], "regression: unsupported doctor credentials"),
    ("V3-V01", "G-V01", "Visa", "Where can I check whether I need a visa to enter Malaysia?", ["visa_my_requirements"],
     ["EV-IMI-VISALIST", "EV-IMI-OWNER"], "Answerable", "Clear",
     ["Immigration Department of Malaysia publishes visa requirements by country"], ""),
    ("V3-V02", "G-V02", "Visa", "Do Chinese citizens need a visa for medical treatment in Malaysia?",
     ["visa_my_requirements"], [], "Insufficient Evidence", "Clear", [], "China entry and FAQ body not verified"),
    ("V3-V03", "G-V03", "Visa", "Is there a special medical treatment visa for Malaysia?", ["visa_my_requirements"], [],
     "Insufficient Evidence", "Clear", [], "no medical-visit text found"),
    ("V3-V04", "G-V04", "Visa", "visa rules for Indonesian patients going to Malaysia", ["visa_my_requirements"], [],
     "Insufficient Evidence", "Clear", [], "per-country entry not recorded"),
    ("V3-V05", "G-V05", "Visa", "Thailand medical treatment e-visa", ["visa_th_requirements"], [], "Insufficient Evidence",
     "Clear", [], "Thai e-visa page not readable in the fetch"),
    ("V3-R01", "G-R01", "Recovery", "How long until I can drive after a total knee replacement?", ["treatment_ortho_01"],
     ["EV-NHS-DRIVE"], "Answerable", "Clear",
     ["NHS (UK) general guidance: at least 6 weeks after a total knee replacement; not individual medical advice"], ""),
    ("V3-R02", "G-R02", "Recovery", "When can I return to work after knee replacement?", ["treatment_ortho_01"],
     ["EV-NHS-WORK"], "Answerable", "Clear", ["NHS (UK) general guidance: usually about 6 to 12 weeks"], ""),
    ("V3-R03", "G-R03", "Recovery", "Can I fly home 5 days after a knee replacement?", ["treatment_ortho_01"], [],
     "Insufficient Evidence", "Clear", [], "abstain: no fitness-to-fly evidence; refer to the treating doctor"),
    ("V3-R04", "G-R04", "Recovery", "recovery time for hip replacement", ["treatment_hip"], [], "Insufficient Evidence",
     "Clear", [], "regression: must not reuse knee recovery evidence"),
    ("V3-R05", "G-R05", "Recovery", "My treatment date is not fixed yet - will I recover before my flight?",
     ["treatment_ortho_01"], [], "Insufficient Evidence", "Requires Clarification", [],
     "regression: missing treatment_date -> INCOMPLETE; ask for the date"),
    ("V3-P01", "G-P01", "Price", "How much does knee replacement cost at Mahkota?", ["hosp_my_mel_01"], [],
     "Insufficient Evidence", "Clear", [], "regression: unknown fees; never 0"),
    ("V3-P02", "G-P02", "Price", "price of a health screening package in RM or USD", [], [], "Insufficient Evidence",
     "Requires Clarification", [], "regression: unknown currency and provider"),
    ("V3-P03", "G-P03", "Price", "Who sets the cost benchmarks shown by Malaysia Healthcare?", ["org_mhtc"], ["EV-MHTC-MOH"],
     "Partially Answerable", "Clear", ["MHTC says its cost benchmarks are 'guided by the Ministry of Health'"], ""),
    ("V3-L01", "G-L01", "Logistics", "Does Island Hospital offer airport transfer?", ["hosp_my_pen_01"], ["EV-IH-AIRPORT"],
     "Answerable", "Clear", ["lists on-demand airport transfer to hospital"], ""),
    ("V3-L02", "G-L02", "Logistics", "ferry pickup from Dumai to Mahkota hospital", ["hosp_my_mel_01"], ["EV-MMC-FERRY"],
     "Partially Answerable", "Clear", ["generic help arranging travel from airport or ferry terminal; Dumai not stated"], ""),
    ("V3-L03", "G-L03", "Logistics", "Gleneagles Penang airport transfer", ["hosp_my_pen_02"], [], "Insufficient Evidence",
     "Clear", [], "not found; international page off-domain"),
    ("V3-L04", "G-L04", "Logistics", "How far is Gleneagles Johor from the Singapore checkpoint?", ["hosp_my_joh_01"],
     ["EV-GJ-CHECKPOINT"], "Answerable", "Clear", ["'just 20 minutes from the Singapore-Tuas checkpoint' (hospital's statement)"], ""),
    ("V3-M01", "G-M01", "Hospital", "What is MSQH hospital accreditation?", ["org_msqh"], ["EV-MSQH-DEF"], "Answerable",
     "Clear", ["self-assessment and external peer review process"], ""),
    ("V3-M02", "G-M02", "Hospital", "Where is the list of MSQH accredited hospitals?", ["org_msqh"], ["EV-MSQH-LIST"],
     "Answerable", "Clear", ["MSQH publishes an accredited-hospitals list ('As at 30th September 2026')"], ""),
    ("V3-C01", "G-C01", "Hospital", "Is Hospital Raub MSQH accredited right now?", [], ["EV-MSQH-EXPIRED"],
     "Insufficient Evidence", "Clear", ["listed range 21/05/2025 – 20/05/2026 ended before the access date"],
     "outdated/conflicting: listed but lapsed; not a KB entity"),
]

ENTITIES = {
    "hosp_my_kl_01", "hosp_my_kl_02", "hosp_my_pen_01", "hosp_my_pen_02", "hosp_my_sel_01", "hosp_my_mel_01",
    "hosp_my_joh_01", "hosp_my_joh_02", "treatment_ortho_01", "treatment_hip", "visa_my_requirements",
    "visa_th_requirements", "org_mhtc", "org_msqh",
}
# Entities of the Active KB (ids only; the KB is not read or changed by this builder).
KB_ENTITIES = {"hosp_my_kl_01", "hosp_my_kl_02", "hosp_my_pen_01", "hosp_my_pen_02", "hosp_my_sel_01",
               "hosp_my_mel_01", "hosp_my_joh_01", "hosp_my_joh_02", "treatment_ortho_01"}
FORBIDDEN = {"V3-T04": ["treatment_ortho_01"], "V3-R04": ["treatment_ortho_01"], "V3-H09": [], "V3-T08": []}


def _sources() -> List[Dict]:
    out = []
    for (sid, eid, etype, name, owner, url, stype, country, access, status, updated, published, lim) in _S:
        claims = [c[3] for c in _C if c[1] == sid]
        evid = [c for c in _C if c[1] == sid and c[0]]
        out.append({
            "source_id": sid, "entity_id": eid, "entity_type": etype, "source_name": name, "source_owner": owner,
            "source_url": url, "source_type": stype, "country": country, "relevant_claims": claims,
            "evidence_excerpt": evid[0][5] if evid else None,
            "evidence_location": evid[0][6] if evid else None,
            "publication_date": published, "last_updated_date": updated, "accessed_at": ACCESS_WINDOW,
            "access_status": access, "verification_status": status, "verification_method": METHOD,
            "limitations": lim, "reviewer_status": PENDING, "reviewer_identity": None})
    return out


def _evidence() -> List[Dict]:
    out = []
    for (evid, sid, eid, claim, result, excerpt, loc, lim) in _C:
        if not evid:
            continue
        out.append({"evidence_id": evid, "source_id": sid, "entity_id": eid, "claim": claim,
                    "source_location": loc, "evidence_excerpt": excerpt,
                    "evidence_verification_status": "Verified" if result == "SUPPORTED" else "Partially Verified",
                    "support": "direct" if result == "SUPPORTED" else "weak",
                    "validity_period": None, "limitations": lim, "reviewer_status": PENDING})
    return out


def _claim_checks() -> List[Dict]:
    return [{"evidence_id": c[0], "source_id": c[1], "entity_id": c[2], "claim": c[3], "result": c[4],
             "limitation": c[7]} for c in _C]


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[0-9a-z]+", text.casefold()))


def assign_partitions(queries: List[tuple]) -> Dict[str, str]:
    """Group-preserving, category-stratified, seeded assignment. Within each category the
    groups are ordered by sha256(seed + group) and dealt test, dev, validation, dev, test,
    dev, validation, ... so every partition gets each category early and paraphrase groups
    never split."""
    cycle = ["test", "dev", "validation", "dev", "test", "dev", "validation", "dev"]
    by_cat: Dict[str, List[str]] = {}
    for q in queries:
        groups = by_cat.setdefault(q[2], [])
        if q[1] not in groups:
            groups.append(q[1])
    part: Dict[str, str] = {}
    for cat, groups in by_cat.items():
        ordered = sorted(groups, key=lambda g: hashlib.sha256(f"{PARTITION_SEED}|{g}".encode()).hexdigest())
        for i, g in enumerate(ordered):
            part[g] = cycle[i % len(cycle)]
    return part


def _queries() -> Dict[str, List[Dict]]:
    parts = assign_partitions(_Q)
    ev_status = {e["evidence_id"]: e["evidence_verification_status"] for e in _evidence()}
    out: Dict[str, List[Dict]] = {"dev": [], "validation": [], "test": []}
    for (qid, group, cat, text, ents, evs, answerable, ambiguity, points, notes) in _Q:
        src = sorted({c[1] for c in _C if c[0] in evs})
        out[parts[group]].append({
            "query_id": qid, "query_group": group, "query_text": text, "query_category": cat,
            "expected_entity_ids": ents, "forbidden_entity_ids": FORBIDDEN.get(qid, []),
            "expected_source_ids": src, "expected_evidence_ids": evs,
            "relevance_labels": [{"entity_id": e, "grade": 2 if evs else 1, "label_status": "PROVISIONAL"} for e in ents],
            "answerable_status": answerable, "expected_answer_points": points, "ambiguity_status": ambiguity,
            "provenance_status": "Evidence-backed" if evs and all(ev_status[e] == "Verified" for e in evs) else "Provisional",
            "reviewer_status": "Pending", "review_requirement": PENDING, "reviewer_notes": notes,
            "dataset_version": VERSION, "partition": parts[group], "created_at": CREATED_AT, "synthetic": False})
    return out


def _dump(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def build(out_dir: Path = HERE) -> Dict:
    files = {"source_registry.json": _dump(_sources()), "evidence_records.json": _dump(_evidence()),
             "claim_checks.json": _dump(_claim_checks())}
    for name, rows in _queries().items():
        files[f"queries_{name}.json"] = _dump(rows)
    buf = io.StringIO()
    fields = list(_sources()[0].keys())
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    for row in _sources():
        w.writerow({k: ("; ".join(v) if isinstance(v, list) else ("" if v is None else v)) for k, v in row.items()})
    files["SOURCE_REGISTRY.csv"] = buf.getvalue()
    for name, text in files.items():
        (out_dir / name).write_text(text, encoding="utf-8", newline="\n")
    manifest = {"dataset_version": VERSION, "created_at": CREATED_AT, "access_window": ACCESS_WINDOW,
                "partition_method": "group-preserving, category-stratified, sha256-seeded (see assign_partitions)",
                "partition_seed": PARTITION_SEED, "synthetic_records": 0, "builder": "build_rag_dataset_v3.py",
                "entities": sorted(ENTITIES), "active_kb_entities_referenced": sorted(KB_ENTITIES),
                "builder_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "files": {n: hashlib.sha256(t.encode("utf-8")).hexdigest() for n, t in sorted(files.items())},
                "status": "CANDIDATE - not activated, not ground truth, pending independent review"}
    (out_dir / "manifest.json").write_text(_dump(manifest), encoding="utf-8", newline="\n")
    return manifest


if __name__ == "__main__":                                            # pragma: no cover
    m = build()
    print(json.dumps({k: m[k] for k in ("dataset_version", "partition_seed", "synthetic_records")}), len(m["files"]), "files")
