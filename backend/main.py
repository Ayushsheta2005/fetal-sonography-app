from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import uvicorn
import tempfile
import os
from dotenv import load_dotenv

load_dotenv()  # must run before app.db reads SUPABASE_URL / SUPABASE_KEY

from app import db
from app.engine.fmf import FMFEngine, FMFRiskEngine
from app.engine.pdf_generator import generate_pdf
from app.engine.visits import compact_visit, same_pregnancy
import re

app = FastAPI(
    title="Fetal Sonography Reporting Platform",
    description="FMF-based Calculation Engine for Fetal Biometry, Dopplers, and Risk Assessment",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Report-Id", "X-Visit-No"],
)

# ─── Schemas ──────────────────────────────────────────────────────────────────

class BiometryInput(BaseModel):
    ga_days: float = Field(..., description="Gestational age in days")
    hc_mm: Optional[float] = None
    ac_mm: Optional[float] = None
    fl_mm: Optional[float] = None
    bpd_mm: Optional[float] = None

class BiometryResult(BaseModel):
    hc_z: Optional[float] = None
    hc_p: Optional[float] = None
    ac_z: Optional[float] = None
    ac_p: Optional[float] = None
    fl_z: Optional[float] = None
    fl_p: Optional[float] = None
    bpd_z: Optional[float] = None
    bpd_p: Optional[float] = None
    efw_grams: Optional[float] = None
    efw_z: Optional[float] = None
    efw_p: Optional[float] = None
    efw_category: Optional[str] = None  # SGA / AGA / LGA

class DopplerInput(BaseModel):
    ga_weeks: float
    mca_psv: Optional[float] = None
    uta_pi_left: Optional[float] = None
    uta_pi_right: Optional[float] = None

class DopplerResult(BaseModel):
    mca_psv_expected: Optional[float] = None
    mca_psv_mom: Optional[float] = None
    mca_anemia_category: Optional[str] = None
    uta_pi_mean: Optional[float] = None

class PreeclampsiaInput(BaseModel):
    age: float = 30
    bmi: float = 24.0
    ethnicity: str = 'Caucasian'
    chronic_htn: bool = False
    prev_pe: bool = False
    diabetes: bool = False
    nulliparous: bool = True
    smoking: bool = False
    family_hx_pe: bool = False
    sle_aps: bool = False
    map_mmHg: Optional[float] = None
    uta_pi_mom: Optional[float] = None
    plgf_mom: Optional[float] = None
    pappa_mom: Optional[float] = None

class TrisomyInput(BaseModel):
    maternal_age: float = 30
    ga_weeks: float = 12.0
    crl_mm: float = 60.0
    nt_mm: float = 1.6
    fhr_bpm: float = 160
    free_hcg_mom: float = 1.0
    pappa_mom: float = 1.0
    nasal_bone: str = 'normal'
    tr_regurgitation: bool = False
    dv_reversed: bool = False

class SGAInput(BaseModel):
    maternal_age: float = 30
    bmi: float = 24.0
    ethnicity: str = 'Caucasian'
    smoking: bool = False
    nulliparous: bool = True
    prev_sga: bool = False
    chronic_htn: bool = False
    efw_centile: Optional[float] = 50.0
    uta_pi_mom: Optional[float] = 1.0
    plgf_mom: Optional[float] = 1.0

class GDMInput(BaseModel):
    maternal_age: float = 30
    bmi: float = 24.0
    ethnicity: str = 'Caucasian'
    family_hx_diabetes: bool = False
    prev_gdm: bool = False
    prev_macrosomia: bool = False

class PretermInput(BaseModel):
    cervical_length_mm: Optional[float] = 35.0
    prev_preterm_34: bool = False
    prev_preterm_37: bool = False
    cervical_surgery: bool = False

class ReportInput(BaseModel):
    patient_name: str
    patient_id: str
    referring_doctor: str
    exam_date: str
    ga_lmp: str
    edd_lmp: str
    ga_scan: str
    edd_scan: str
    ga_days: Optional[float] = None
    fetal_number: Optional[str] = "SINGLE"
    cardiac_activity: Optional[str] = "SEEN"
    presentation: Optional[str] = "CEPHALIC"
    placenta: Optional[str] = "POST WALL"
    liquor: Optional[str] = "NORMAL"
    afi: Optional[str] = ""
    biometry: Optional[list] = []
    anatomy: Optional[dict] = {}
    anatomy_comments: Optional[dict] = {}
    anatomy_sections: Optional[dict] = {}
    custom_measures: Optional[dict] = {}
    placenta_dist: Optional[str] = ""
    myometrial_interface: Optional[str] = "yes"
    cervix_length: Optional[str] = ""
    cervix_closed: Optional[bool] = True
    doppler: Optional[dict] = {}
    risk_assessment: Optional[dict] = {}
    selected_graphs: Optional[dict] = {}
    soft_markers: Optional[dict] = {}
    soft_marker_custom: Optional[dict] = {}
    # Print / don't-print choices per PDF section and row, e.g. {"dop.uta": false}
    print: Optional[dict] = {}
    # Serial visits of the same pregnancy (compact values from /db/patients/{id}/visits)
    prior_visits: Optional[list] = []
    # Set when re-saving a scan opened from History: that row is overwritten.
    report_id: Optional[str] = None
    visit_no: Optional[int] = None
    summary: Optional[str] = ""
    doctor_name: Optional[str] = ""
    reg_no: Optional[str] = ""
    fmf_id: Optional[str] = ""

# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.post("/calculate/biometry", response_model=BiometryResult)
def calculate_biometry(data: BiometryInput):
    r = BiometryResult()

    if data.hc_mm:
        r.hc_z = FMFEngine.hc_zscore(data.hc_mm, data.ga_days)
        r.hc_p = FMFEngine.get_centile(r.hc_z)

    if data.ac_mm:
        r.ac_z = FMFEngine.ac_zscore(data.ac_mm, data.ga_days)
        r.ac_p = FMFEngine.get_centile(r.ac_z)

    if data.fl_mm:
        r.fl_z = FMFEngine.fl_zscore(data.fl_mm, data.ga_days)
        r.fl_p = FMFEngine.get_centile(r.fl_z)

    if data.bpd_mm:
        r.bpd_z = FMFEngine.bpd_zscore(data.bpd_mm, data.ga_days)
        r.bpd_p = FMFEngine.get_centile(r.bpd_z)

    if data.hc_mm and data.ac_mm and data.fl_mm:
        r.efw_grams = FMFEngine.fw_from_hc_ac_fl(data.hc_mm, data.ac_mm, data.fl_mm)
        if r.efw_grams:
            r.efw_z = FMFEngine.efw_zscore(r.efw_grams, data.ga_days)
            r.efw_p = FMFEngine.get_centile(r.efw_z)
            if r.efw_p is not None:
                if r.efw_p < 10:
                    r.efw_category = "SGA"
                elif r.efw_p > 90:
                    r.efw_category = "LGA"
                else:
                    r.efw_category = "AGA"
    return r

@app.post("/calculate/doppler", response_model=DopplerResult)
def calculate_doppler(data: DopplerInput):
    r = DopplerResult()
    if data.mca_psv:
        r.mca_psv_expected = FMFEngine.mca_psv_expected(data.ga_weeks)
        if r.mca_psv_expected:
            r.mca_psv_mom = data.mca_psv / r.mca_psv_expected
            # Mari et al. (NEJM 2000) MoM cut-offs; below 1.29 MoM is normal.
            if r.mca_psv_mom < 1.29:
                r.mca_anemia_category = "Normal (No Anemia)"
            elif r.mca_psv_mom < 1.50:
                r.mca_anemia_category = "Mild Anemia"
            elif r.mca_psv_mom < 1.55:
                r.mca_anemia_category = "Moderate Anemia"
            else:
                r.mca_anemia_category = "Severe Anemia (IUT Indicated)"
    if data.uta_pi_left or data.uta_pi_right:
        r.uta_pi_mean = FMFEngine.uta_pi_mean(data.uta_pi_left, data.uta_pi_right)
    return r

# ─── Risk Endpoints ───────────────────────────────────────────────────────────

@app.post("/calculate/risk/preeclampsia")
def calc_pe_risk(data: PreeclampsiaInput):
    return FMFRiskEngine.preeclampsia_risk(
        age=data.age, bmi=data.bmi, ethnicity=data.ethnicity,
        chronic_htn=data.chronic_htn, prev_pe=data.prev_pe,
        diabetes=data.diabetes, nulliparous=data.nulliparous,
        smoking=data.smoking, family_hx_pe=data.family_hx_pe, sle_aps=data.sle_aps,
        map_mmHg=data.map_mmHg, uta_pi_mom=data.uta_pi_mom,
        plgf_mom=data.plgf_mom, pappa_mom=data.pappa_mom
    )

@app.post("/calculate/risk/trisomies")
def calc_trisomy_risk(data: TrisomyInput):
    return FMFRiskEngine.trisomies_risk(
        maternal_age=data.maternal_age, ga_weeks=data.ga_weeks,
        crl_mm=data.crl_mm, nt_mm=data.nt_mm, fhr_bpm=data.fhr_bpm,
        free_hcg_mom=data.free_hcg_mom, pappa_mom=data.pappa_mom,
        nasal_bone=data.nasal_bone, tr_regurgitation=data.tr_regurgitation, dv_reversed=data.dv_reversed
    )

@app.post("/calculate/risk/sga")
def calc_sga_risk(data: SGAInput):
    return FMFRiskEngine.sga_risk(
        maternal_age=data.maternal_age, bmi=data.bmi, ethnicity=data.ethnicity,
        smoking=data.smoking, nulliparous=data.nulliparous, prev_sga=data.prev_sga,
        chronic_htn=data.chronic_htn, efw_centile=data.efw_centile, uta_pi_mom=data.uta_pi_mom, plgf_mom=data.plgf_mom
    )

@app.post("/calculate/risk/gdm")
def calc_gdm_risk(data: GDMInput):
    return FMFRiskEngine.gdm_risk(
        maternal_age=data.maternal_age, bmi=data.bmi, ethnicity=data.ethnicity,
        family_hx_diabetes=data.family_hx_diabetes, prev_gdm=data.prev_gdm,
        prev_macrosomia=data.prev_macrosomia
    )

@app.post("/calculate/risk/preterm")
def calc_preterm_risk(data: PretermInput):
    return FMFRiskEngine.preterm_birth_risk(
        cervical_length_mm=data.cervical_length_mm,
        prev_preterm_34=data.prev_preterm_34,
        prev_preterm_37=data.prev_preterm_37,
        cervical_surgery=data.cervical_surgery
    )

@app.post("/report/pdf")
def make_pdf(data: ReportInput):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        output_path = tmp.name

    # Visit number: kept when overwriting a saved scan, else 1 + earlier scans of this patient
    visit_no = data.visit_no
    # The app sends the visit number within this pregnancy; count all scans only as a fallback.
    if not data.report_id and visit_no is None and db.ENABLED and data.patient_id:
        try:
            visit_no = db.count("scan_reports", {"patient_id": f"eq.{data.patient_id}"}) + 1
        except Exception as err:
            print(f"⚠️ Visit count failed: {err}")
    payload = data.model_dump(exclude={"report_id"})
    payload["visit_no"] = visit_no
    generate_pdf(payload, output_path)
    saved_id = data.report_id

    # ── Archival into Supabase Postgres Database via PostgREST ──
    try:
        import re, json
        efw_val = None
        if data.biometry:
            for row in data.biometry:
                if isinstance(row, dict) and row.get("param") == "EFW":
                    meas = str(row.get("meas", ""))
                    num_match = re.search(r"(\d+(?:\.\d+)?)", meas)
                    if num_match:
                        efw_val = float(num_match.group(1))

        calc_ga_days = data.ga_days
        if calc_ga_days is None and data.ga_scan:
            w_match = re.search(r"(\d+)\s*w", data.ga_scan, re.I)
            d_match = re.search(r"(\d+)\s*d", data.ga_scan, re.I)
            w = int(w_match.group(1)) if w_match else 0
            d = int(d_match.group(1)) if d_match else 0
            if w or d:
                calc_ga_days = float(w * 7 + d)

        clean_payload = json.loads(json.dumps(payload, default=str))

        db_data = {
            "patient_id": data.patient_id or "ANONYMOUS",
            "patient_name": data.patient_name or "Anonymous Patient",
            "ga_days": calc_ga_days or 0.0,
            "efw_grams": efw_val,
            "report_data": clean_payload
        }

        if db.ENABLED:
            if data.report_id:
                db.request("PATCH", "scan_reports", params={"id": f"eq.{data.report_id}"},
                           body=db_data, prefer="return=minimal")
                print(f"✅ Updated scan report {data.report_id} for patient {data.patient_id}")
            else:
                rows, _ = db.request("POST", "scan_reports", body=db_data, prefer="return=representation")
                if rows:
                    saved_id = rows[0].get("id")
                print(f"✅ Archived scan report for patient {data.patient_id}")
    except Exception as err:
        print(f"⚠️ Supabase Archival Exception: {err}")

    headers = {}
    if saved_id is not None:
        headers["X-Report-Id"] = str(saved_id)
    if visit_no is not None:
        headers["X-Visit-No"] = str(visit_no)
    return FileResponse(
        output_path,
        media_type="application/pdf",
        filename=f"fetal_report_{data.patient_id}.pdf",
        headers=headers,
    )

@app.post("/report/pdf/regenerate")
def regenerate_pdf(payload: Dict[str, Any]):
    """Re-generate a PDF from archived raw report JSON without re-archiving to DB."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        output_path = tmp.name
    generate_pdf(payload, output_path)
    patient_id = payload.get("patient_id", "archived")
    return FileResponse(
        output_path,
        media_type="application/pdf",
        filename=f"fetal_report_{patient_id}.pdf"
    )

# ─── Universal Cloud Database Endpoints (No Logins Required!) ───────────────

class CustomFindingInput(BaseModel):
    category: str  # 'anatomy' or 'soft_marker'
    marker_key: str
    option_text: str

@app.get("/db/custom_findings/{category}")
def get_custom_findings(category: str):
    """Universal fetch of shared clinic custom dropdown options."""
    if not db.ENABLED: return {"options": {}}
    try:
        rows, _ = db.request("GET", "custom_findings", params={
            "select": "marker_key,option_text", "category": f"eq.{category}"})
        grouped = {}
        for row in rows or []:
            mk = row["marker_key"]
            val = row["option_text"]
            if mk not in grouped: grouped[mk] = []
            grouped[mk].append(val)
        return {"options": grouped}
    except Exception as e:
        return {"options": {}, "error": str(e)}

@app.post("/db/custom_findings")
def add_custom_finding(data: CustomFindingInput):
    """Write a new custom option globally to cloud storage so all doctors see it."""
    if not db.ENABLED: return {"status": "offline_mode"}
    try:
        db.request("POST", "custom_findings",
                   params={"on_conflict": "category,marker_key,option_text"},
                   body={"category": data.category, "marker_key": data.marker_key, "option_text": data.option_text},
                   prefer="resolution=ignore-duplicates,return=minimal")
        return {"status": "success"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.delete("/db/custom_findings")
def remove_custom_finding(data: CustomFindingInput):
    """Remove a custom option globally."""
    if not db.ENABLED: return {"status": "offline_mode"}
    try:
        db.request("DELETE", "custom_findings", params={
            "category": f"eq.{data.category}",
            "marker_key": f"eq.{data.marker_key}",
            "option_text": f"eq.{data.option_text}",
        })
        return {"status": "deleted"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

def efw_classification(efw_g: Optional[float], ga_days: Optional[float]):
    """FMF EFW centile for the scan's GA -> (centile, 'SGA' <10th | 'AGA' | 'LGA' >90th).
    Returns (None, None) when EFW is missing or GA is outside the FMF EFW model (< 150 days)."""
    try:
        z = FMFEngine.efw_zscore(float(efw_g), float(ga_days)) if efw_g and ga_days else None
    except (TypeError, ValueError):
        z = None
    if z is None:
        return None, None
    centile = round(FMFEngine.get_centile(z), 1)
    return centile, ("SGA" if centile < 10 else "LGA" if centile > 90 else "AGA")

@app.get("/db/patients/search")
def search_patients(q: str = "", limit: int = 10):
    """Returning-patient lookup by name or ID: one entry per patient ID."""
    if not db.ENABLED: return {"patients": []}
    term = re.sub(r"[^\w\s-]", "", q).strip()
    if len(term) < 2: return {"patients": []}
    try:
        rows, _ = db.request("GET", "scan_reports", params={
            "select": "patient_id,patient_name,created_at,report_data",
            "or": f"(patient_name.ilike.*{term}*,patient_id.ilike.*{term}*)",
            "order": "created_at.desc", "limit": "200"})
    except db.DBError as e:
        return {"patients": [], "error": str(e)}
    out = {}
    for r in rows or []:
        pid = r.get("patient_id") or ""
        if pid in out:
            out[pid]["scans"] += 1
            continue
        rd = r.get("report_data") or {}
        out[pid] = {
            "patient_id": pid, "patient_name": r.get("patient_name"), "scans": 1,
            "last_scan": r.get("created_at"),
            "last": {k: rd.get(k) for k in ("referring_doctor", "edd_lmp", "edd_scan", "ga_lmp", "exam_date")},
        }
    return {"patients": list(out.values())[:limit]}

@app.get("/db/patients/{patient_id}/visits")
def patient_visits(patient_id: str, edd: str = ""):
    """Archived scans of one patient as compact chartable values, oldest first.
    `pregnancy` = the visits of the pregnancy with this EDD (default: the latest
    scan's EDD), one per exam day; `dating_edd` = EDD set at that pregnancy's
    first visit, which later visits should keep."""
    if not db.ENABLED: return {"visits": []}
    try:
        rows, _ = db.request("GET", "scan_reports", params={
            "select": "id,created_at,report_data", "patient_id": f"eq.{patient_id}",
            "order": "created_at.asc", "limit": "500"})
    except db.DBError as e:
        return {"visits": [], "error": str(e)}
    visits = [compact_visit(r.get("report_data"), r.get("created_at"), r.get("id")) for r in rows or []]
    target = edd or (visits[-1].get("edd") if visits else "")
    preg = same_pregnancy(visits, target) if visits else []
    return {"visits": visits, "pregnancy": preg,
            "dating_edd": next((v["edd"] for v in preg if v.get("edd")), "")}

@app.get("/db/reports")
def get_recent_reports(limit: int = 50):
    """Retrieve recent clinical scan history from Postgres cloud archive."""
    if not db.ENABLED: return {"reports": []}
    try:
        rows, _ = db.request("GET", "scan_reports", params={
            "select": "id,created_at,patient_id,patient_name,ga_days,efw_grams,report_data",
            "order": "created_at.desc", "limit": str(limit)})
        rows = rows or []
        for r in rows:
            r["efw_centile"], r["efw_category"] = efw_classification(r.get("efw_grams"), r.get("ga_days"))
        return {"reports": rows}
    except Exception as e:
        return {"reports": [], "error": str(e)}

@app.get("/db/stats")
def get_report_stats():
    """Exact archive counts for the dashboard: all-time total and scans since midnight IST."""
    if not db.ENABLED: return {"total": None, "today": None}
    from datetime import datetime, timedelta, timezone
    ist = timezone(timedelta(hours=5, minutes=30))
    midnight_utc = datetime.now(ist).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    try:
        return {
            "total": db.count("scan_reports"),
            "today": db.count("scan_reports", {"created_at": f"gte.{midnight_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}"}),
        }
    except Exception as e:
        return {"total": None, "today": None, "error": str(e)}

@app.get("/")
@app.get("/health")
def health_check():
    """Lightweight 24/7 pinger endpoint for Uptime monitoring and Render cold-start prevention."""
    return {
        "status": "online",
        "service": "Fetal Sonography Reporting Platform API",
        "engine": "Hadlock / FMF Certified Vector Analytics",
        "version": "1.0.0"
    }

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
