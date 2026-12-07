# Project Handoff Document: Fetal Sonography Platform & Janani Hospital Digital Suite

> **Prepared:** 2026-12-07
> **Purpose:** Complete context handoff for continuing development in **Claude / Claude Code**.
> **Workspace Path:** `/Users/ayushmsheta/.gemini/antigravity/scratch/fetal_sonography_app`
> **GitHub Repository:** `https://github.com/Ayushsheta2005/fetal-sonography-app` (branch: `main`, latest commit: `967e074`)

---

## 1. Executive Summary & Live Status (Verified 2026-12-07)

This project has two connected tracks for **Janani Women's Hospital & Maternity Center (Katargam, Surat, Gujarat)**. (Track B, the public website, now lives in a separate project; the hospital no longer offers IVF.)
1. **Fetal Sonography Diagnostic & Reporting Platform (Built & Deployed):** A web-based ultrasound reporting tool modeled after FMF / Astraia / GE / Philips / Samsung systems. Doctors enter measurements manually from the ultrasound machine; the software computes FMF Z-scores, Hadlock percentiles, EFW, Doppler indices, multi-parameter pregnancy risks, vector growth/Doppler charts, and generates clinical PDFs while archiving scans to cloud Postgres.
2. **Janani Hospital Public Website & Digital Growth Roadmap (Planned, Not Yet Built):** A multi-page, local-SEO-optimized hospital website + patient acquisition system tailored to modest-income families in Surat.

### Live Infrastructure Status (Checked 2026-12-07)

| Service | URL / Location | Current Status | Notes |
| :--- | :--- | :--- | :--- |
| **Frontend (Vercel)** | `https://fetal-sonography-app.vercel.app` | **ONLINE (`HTTP 200`)** | Vite React SPA deployed from `frontend/`. Uses env var `VITE_BACKEND_URL`. |
| **Backend (Render)** | `https://fetal-sonography-app.onrender.com` | **ONLINE (`HTTP 200`)** | Python FastAPI deployed from `backend/`. **Free tier sleeps when idle (~50–60s cold start)** on first request. `/health` and `/calculate/biometry` verified working. |
| **Database (Supabase)** | `https://rchgoxrxdlcwltpszqnk.supabase.co` | **OFFLINE (`NXDOMAIN`)** | DNS fails to resolve (`[Errno -2] Name or service not known`). Likely paused/retired after inactivity since Aug 4, 2026. Needs restore or replacement in Supabase Dashboard. |
| **Local Git & Servers** | `/Users/ayushmsheta/.gemini/antigravity/scratch/fetal_sonography_app` | **Clean / Stopped** | Working tree clean at `967e074`. Local Vite (`5173`) & Uvicorn (`8000`) processes are stopped. |

**Impact of Supabase being offline:** Biometry calculations, Doppler/risk calculations, and PDF generation still work. **Patient Scan History** (`GET /db/reports`), saving new reports to the archive, and cloud syncing **custom anatomy / soft-marker dropdowns** (`/db/custom_findings`) currently fail silently or return errors until Supabase is restored.

---

## 2. Hospital & Business Context (Janani Women's Hospital & Maternity Center)

- **Hospital Name:** Janani Women's Hospital & Maternity Center, Katargam, Surat, Gujarat (formerly "Janani Hospital & IVF Center"; IVF is no longer offered). Set in `frontend/src/config/clinic.ts`.
- **Current Competitive Snapshot (as of Aug 2026):** 4.7★ (~30 Google reviews), competing in local Surat searches against clinics like Ruta Women's Hospital (4.8★, 11 reviews).
- **Patient Demographics:** Largely modest / lower-income backgrounds.
- **Core Messaging & UX Requirements for Patient-Facing Features:**
  - Emphasize **affordable consultation**, **transparent pricing**, **no hidden charges**, and **government scheme support** (where applicable).
  - Support **Gujarati / Hindi** patient communication and clear explanations.
  - Prioritize **mobile-first** usability and **WhatsApp** convenience (appointment booking, scan/vaccination reminders, report sharing, Google Review QR links).
- **Clinical User Workflow (Sonography App):**
  - Doctors/sonologists use the app on **iPhone, iPad, Android, and clinic PCs** (via Safari/Chrome "Add to Home Screen" or browser bookmark — **zero login / zero installer required**).
  - Workflow: Enter patient details & GA → Enter biometry & Doppler values → Check ISUOG Level-II anatomy & soft markers → Click **Generate Diagnostic PDF** → Share PDF via WhatsApp/Email or print on clinic desktop.

---

## 3. Repository Structure & Tech Stack

### Tech Stack
- **Backend (`backend/`):** Python, FastAPI (`>=0.128.8`), Uvicorn (`>=0.39.0`), Pydantic (`>=2.13.4`), ReportLab (`>=5.0.0`), NumPy (`>=2.0.2`), SciPy (`>=1.13.1`), Pillow (`>=11.3.0`), `python-dotenv` (`>=1.0.1`).
- **Frontend (`frontend/`):** React `19.2.8`, TypeScript `~6.0.2`, Vite `8.2.0`, Tailwind CSS `4.3.3` (`@tailwindcss/postcss`), Axios `1.19.0`, Chart.js `4.5.1` + `react-chartjs-2` `5.3.1`, `lucide-react` `1.28.0`, `react-hook-form` `7.84.0`, `react-router-dom` `7.18.2`.

### File Tree
```text
fetal_sonography_app/
├── .gitignore
├── run_dev.sh                         # Starts uvicorn (:8000) and vite (:5173) locally
├── backend/
│   ├── main.py                        # FastAPI entrypoint, Pydantic models, DB & PDF routes
│   ├── requirements.txt
│   ├── app/
│   │   ├── db.py                      # Env-only Supabase PostgREST helper (urllib)
│   │   ├── api/router.py              # Legacy/unused biometry router
│   │   └── engine/
│   │       ├── fmf.py                 # FMFEngine (biometry/Doppler math) + FMFRiskEngine
│   │       └── pdf_generator.py       # ReportLab PDF layout + 11 FMF vector growth/Doppler charts
│   └── test_*.pdf                     # Local test PDFs (gitignored)
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx                    # Main app shell, state router ('home'|'scan'|'history'), full scan UI
        ├── GrowthChart.tsx            # Live interactive Chart.js growth curves (HC, AC, FL, EFW)
        ├── components/
        │   └── NavBar.tsx             # Sticky top nav: Dashboard, New Scan, Patient History
        └── pages/
            ├── HomePage.tsx           # Clinical dashboard with stats, action cards, recent 5 scans
            └── HistoryPage.tsx        # Searchable/filterable archive + 1-click PDF regeneration
```

### Commit History
- `26f2511` — Initial production release: FMF Fetal Diagnostic Reporting Platform
- `c0602dd` — Integrate universal Supabase cloud database for shared custom findings & scan report archival
- `417aaf2` — Enable dynamic anatomical structure creation and deletion inside Manage Saved Options dashboard
- `8dc10da` — Add homepage dashboard, patient history viewer with search/filters, PDF regeneration from archive, NavBar navigation shell
- `364ab37` — Fix `ReportInput` schema (`ga_days`) so scan reports archive to Supabase on PDF generation
- `a3f5afc` — Sanitize JSON payload with `json.dumps`/`loads` for Supabase JSONB archival
- `2f1b503` — Switch `make_pdf` archival to direct HTTP PostgREST (`urllib.request`) calls
- `967e074` — Include `report_data` in `GET /db/reports` SELECT so **Re-open PDF** works in Patient History

---

## 4. Detailed Architecture & Implemented Features

### A. FMF Mathematical & Risk Engine (`backend/app/engine/fmf.py`)
We proved that `archive.fetalmedicine.org` calculators use parametric regression equations + Gaussian SDs (no patient rank database lookup required):
- **`FMFEngine`:**
  - `hc_zscore`, `expected_hc` (`ga = min(ga_weeks, 39.776)`, `log10(hc + 1)`, SD `0.01997`)
  - `ac_zscore`, `expected_ac` (`log10(ac + 9)`, SD `0.02947`)
  - `fl_zscore`, `expected_fl` (`sqrt(fl)`, SD `0.1852`)
  - `bpd_zscore` (quadratic expected mean, SD `3.5`)
  - `fw_from_hc_ac_fl` (Hadlock HC/AC/FL formula in cm) & `efw_zscore` (`e = ga_days - 199`)
  - `get_centile(z)` (`scipy.stats.norm.cdf(z) * 100`)
  - `mca_psv_expected(ga_weeks)` & `uta_pi_mean(left, right)`
- **`FMFRiskEngine`:**
  - `preeclampsia_risk` (competing risks: PE <34w, <37w, >=37w; recommends Aspirin 150mg if >1:100)
  - `trisomies_risk` (T21, T18, T13 background + NT, free hCG, PAPP-A, nasal bone, TR, DV)
  - `sga_risk` (preterm & term SGA ratios)
  - `gdm_risk` (GDM % risk + OGTT timing recommendation)
  - `preterm_birth_risk` (cervical length & obstetric history; progesterone/cerclage flag at <=25mm or prior <34w)

### B. Vector PDF Engine (`backend/app/engine/pdf_generator.py`)
- Uses ReportLab vector primitives in a **compact 2-column chart grid** (`render_graph_grid`).
- **11 FMF Charts across 3 Clinical Modules:**
  1. **Fetal Growth (14–42w):** BPD (`0-120mm`), HC (`0-400mm`), AC (`0-450mm`), FL (`0-100mm`) with 10th/50th/90th centiles; EFW (`22-42w`, `0-5500g`) with **5th/10th/50th/90th/95th centiles**.
  2. **Fetal & Maternal Doppler (20–40w):** UmA PI (`0-1.8`), MCA PI (`0-3.0`), CPR (`MCA PI / UmA PI`, `0-3.5`, flags `<1.08`), UtA Mean PI (`0-2.2`), Ductus Venosus PIV (`0-1.5`) with 5th/50th/95th centiles.
  3. **First Trimester NT:** NT vs CRL (`45-85mm CRL`, `0-4.0mm NT`) with 5th/50th/95th centiles.
- **Patient Marker Red Dot (`●`):** Regex parser extracts numeric values from `'meas'` strings (e.g., `"203.8 MM"`) and plots `●` directly on the curves.

### C. FastAPI Backend (`backend/main.py`)
- **CORS:** `allow_origins=["*"]`.
- **Supabase Configuration:** `backend/app/db.py` reads `SUPABASE_URL` and `SUPABASE_KEY` from the environment only (`backend/.env` locally, see `.env.example`; Render env vars in production). No fallback: if unset, DB features are disabled and calculations/PDFs still work. It talks to PostgREST over `urllib` (no `supabase` package) and sends new `sb_secret_…` keys only in the `apikey` header.
- **Endpoints:**
  - `GET /` and `GET /health` → `{"status": "online", ...}` (single definition).
  - `POST /calculate/biometry` → `BiometryResult`
  - `POST /calculate/doppler` → `DopplerResult`
  - `POST /calculate/risk/preeclampsia`
  - `POST /calculate/risk/trisomies`
  - `POST /calculate/risk/sga`
  - `POST /calculate/risk/gdm`
  - `POST /calculate/risk/preterm`
  - `POST /report/pdf` → Generates PDF + extracts `efw_grams` & `ga_days` + archives `clean_payload` into Supabase `scan_reports` via direct HTTP PostgREST `urllib.request`.
  - `POST /report/pdf/regenerate` → Takes stored `report_data` JSON and returns regenerated PDF without inserting a duplicate DB row.
  - `GET /db/custom_findings/{category}` / `POST /db/custom_findings` / `DELETE /db/custom_findings` → Global sync for `'anatomy'` and `'soft_marker'` custom options.
  - `GET /db/reports?limit=50` → Returns `id, created_at, patient_id, patient_name, ga_days, efw_grams, report_data` ordered newest first, plus computed `efw_centile` and `efw_category` (FMF EFW centile for GA: `<10th` SGA, `>90th` LGA; `null` before 21w3d).
  - `GET /db/stats` → `{total, today}` exact counts (today = since midnight IST) for the dashboard.

### D. React Frontend (`frontend/src/`)
- **Navigation (`NavBar.tsx` + `App.tsx`):** Conditional rendering via `currentPage` state (`'home' | 'scan' | 'history'`).
- **API Base URL:** `import.meta.env.VITE_BACKEND_URL || 'http://localhost:8000'`.
- **Scan Page (`App.tsx`):**
  - Patient demographics, LMP/EDD/Scan GA calculators, live Biometry table with auto-expected means + interactive `GrowthChart.tsx`.
  - Doppler tab: UtA L/R/Mean, UmA PI, MCA PI, auto CPR (`MCA/UmA`), MCA PSV MoM, **Ductus Venosus PIV & A-wave selector** (Normal / Absent / Reversed).
  - ISUOG Level-II Anatomy checklist: Organ-grouped sections (`Head`, `Face & Neck`, `Thorax & Lungs`, `Heart & Circulation`, etc.), custom measurements (`LV`, `NT`, `CM`, `FHR`), **dynamic custom structure creation & deletion** inside `Manage Saved Options`, and per-item custom dropdown options persisted in `localStorage` + synced to Supabase `/db/custom_findings`.
  - Risk Engines tab: 6 sub-tabs (`pe`, `trisomy`, `sga`, `gdm`, `preterm`, and **`soft_markers`** covering 10 aneuploidy criteria with per-marker custom option persistence/deletion).
  - Sidebar 3-module accordion chart selector for PDF inclusion.
- **Dashboard (`HomePage.tsx`):** Today's scan count and total DB scans (from `/db/stats`), platform status, hero cards (`New Diagnostic Scan`, `Patient History`), recent 5 scans strip.
- **Patient History (`HistoryPage.tsx`):** Live search (name/ID), date filter (`All Time`, `Today`, `This Week`, `This Month`), EFW filter (`All`, `SGA`, `AGA`, `LGA`, by FMF centile), GA min/max weeks range, 10/page pagination, **Re-open PDF** button.

---

## 5. Supabase Database: Setup & Schema

The backend is the only thing that talks to Supabase, using a **secret key** (`sb_secret_…`, maps to `service_role`, bypasses RLS) set as `SUPABASE_KEY` on Render. The anon/publishable key gets **no access** to either table.

### Restore the old project (`rchgoxrxdlcwltpszqnk`)
1. supabase.com/dashboard → open the project → **Restore project** (free plan; DB must be ≤ 1 GB). Current docs give a 1-year restore window after pausing.
2. As soon as it is up, run the SQL below in **SQL Editor** (it also drops the old public policies).
3. **Settings → API Keys** → create a **secret key** (e.g. `render-backend`) and copy it.
4. Render → service → **Environment**: `SUPABASE_URL=https://rchgoxrxdlcwltpszqnk.supabase.co`, `SUPABASE_KEY=<sb_secret_…>`. Save / redeploy.
5. After confirming History loads on the live app, **Settings → API Keys → Legacy API keys → Disable** (kills the old anon key that was committed to this public repo in `c0602dd`).
6. Local dev: copy `backend/.env.example` to `backend/.env` and fill in the same two values.

### If it can't be restored: new project
1. If the dashboard offers **Download backup**, download it (contains patient data; keep it out of the repo).
2. Create a new project (region `ap-south-1` Mumbai), run the SQL below, then steps 3–6 above with the new URL.
3. Optional: import the old backup with `psql "<session pooler connection string>" -f file.backup`, then **re-run the SQL below** (the backup brings back the old public policies).

### Schema SQL (idempotent, safe to re-run)
```sql
CREATE TABLE IF NOT EXISTS public.custom_findings (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    category TEXT NOT NULL,
    marker_key TEXT NOT NULL,
    option_text TEXT NOT NULL,
    UNIQUE (category, marker_key, option_text)
);

CREATE TABLE IF NOT EXISTS public.scan_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc', NOW()),
    patient_id TEXT,
    patient_name TEXT,
    ga_days REAL,
    efw_grams REAL,
    report_data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS scan_reports_created_at_idx ON public.scan_reports (created_at DESC);

-- Backend-only access: RLS on, no policies, no grants for anon/authenticated.
DROP POLICY IF EXISTS "Universal public access for custom_findings" ON public.custom_findings;
DROP POLICY IF EXISTS "Universal public access for scan_reports"    ON public.scan_reports;
ALTER TABLE public.custom_findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scan_reports    ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.custom_findings, public.scan_reports FROM anon, authenticated;
```

---

## 6. Known Issues & Tech Debt to Address Next

1. **Supabase Endpoint Currently Dead (`NXDOMAIN`):**
   - Follow Section 5. Credentials now come only from env vars (Render / `backend/.env`); nothing to edit in code.
   - Free projects pause after ~7 days without DB activity. A `/health` pinger does **not** touch the DB; ping `/db/stats` instead to keep Supabase awake.
2. **Render Cold-Start Latency (~50–60s):**
   - Set up a free cron/uptime monitor (e.g., UptimeRobot or cron-job.org) pinging `https://fetal-sonography-app.onrender.com/health` every 10 minutes (and consider a lightweight DB ping if desired so Supabase free tier also stays active!).
3. **Audit bugs: fixed (Dec 2026):**
   - ~~Duplicate `/health` route~~ removed (`6c4e3e5`).
   - ~~Dashboard total capped at 5~~ → `GET /db/stats` exact counts (`8e6362e`). History still loads only the newest 200 rows for client-side search (shows "newest 200 of N").
   - ~~History EFW fixed 2500g/4000g cutoffs~~ → FMF EFW centile for GA (`d2205c1`).
   - ~~Hardcoded Reg No / FMF ID~~ → `frontend/src/config/clinic.ts`, editable per report (`e0ac366`). `pdf_generator.py` still has fallback defaults for these.
   - ~~Hardcoded Supabase key fallback in `main.py`~~ removed (`158228f`); the key remains in git history, so disable legacy keys (Section 5 step 5).
   - Git remote uses HTTPS. Do not commit tokens to repo files.

---

## 7. Planned Roadmap (Not Yet Implemented)

### Track A: Clinical Platform Phase 2 Modules (see `implementation_plan.md` history)
1. **Customizable Clinic Report Letterhead:** Upload Janani Hospital logo, configure clinic name/address, doctor name, Reg No — auto-embedded into all generated & regenerated PDFs.
2. **ANC Visit Schedule Generator:** Input LMP or scan-confirmed GA → outputs full Antenatal Care schedule (`Booking, 12w, 16w, 20w, 28w, 32w, 36w, 40w`) with recommended tests as a printable/WhatsApp-ready PDF card.
3. **CTG Interpretation Aid:** Baseline FHR, variability, accelerations, decelerations, contractions → FIGO/NICE classification (`Normal / Suspicious / Pathological`) + action plan.
4. **Medication & Dose Calculator:** Trimester Folate/Iron/Calcium, Magnesium Sulphate (eclampsia), Betamethasone (fetal lung maturity).
5. **Antenatal Risk Calculator:** Maternal age, BMI, BP tracker, GDM OGTT score, Hb/anaemia screening.

### Track B: Janani Hospital & IVF Center Public Website & Growth System
- **Pages to build:** `Home`, `About`, `Doctors`, `IVF`, `Pregnancy Care`, `PCOS`, `Normal Delivery`, `High Risk Pregnancy`, `Contact`, `Blog`.
- **SEO & Local Search Targets (Surat):** `"Women's Hospital in Surat"`, `"Best Gynecologist in Katargam"`, `"Normal Delivery Hospital in Surat"`, `"IVF Centre Surat"`, `"Pregnancy Hospital Near Me"`.
- **Patient Experience & Conversion Features:**
  - Click-to-WhatsApp appointment booking & inquiry buttons
  - Transparent care / affordable package & government-scheme highlights
  - Gujarati / Hindi friendly copy & educational blog articles (Signs of Pregnancy, Pregnancy Diet, Normal vs C-section, PCOS Symptoms, Pregnancy Scans Timeline, IVF Success Rate)
  - Printable Google Review QR code system for reception & prescription pads
  - Channel strategy: Google Business Profile optimization (target 300+ keyword-rich reviews + weekly photos + full service list), WhatsApp Business reminders, Instagram/YouTube Shorts in Gujarati/Hindi, Practo/Lybrate/JustDial.
