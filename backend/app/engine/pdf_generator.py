import math, re
from typing import Optional
from app.engine.visits import parse_date, quartile, _num as vnum
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                 TableStyle, HRFlowable, KeepTogether)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.graphics.shapes import Drawing, Rect, Line, Circle, String, PolyLine

# ── Clinical Palette ─────────────────────────────────────────────────────────
NAVY         = colors.HexColor('#0f2042')  # Deep clinical navy for headers
ACCENT_BLUE  = colors.HexColor('#0055b8')  # Bright accent blue
DARKGREY     = colors.HexColor('#222222')  # Main text color
LIGHT_BG     = colors.HexColor('#f8fafc')  # Alternating row background
HEADER_BG    = colors.HexColor('#edf2f9')  # Table header block background
BORDER_COLOR = colors.HexColor('#d1d5db')  # Subtle border lines
RED_ALERT    = colors.HexColor('#dc2626')  # Abnormal finding color
AMBER_WARN   = colors.HexColor('#d97706')  # Not seen / warning color
GREEN_OK     = colors.HexColor('#059669')  # Normal tickmark color

# ── Styles ────────────────────────────────────────────────────────────────────
def make_styles():
    s = getSampleStyleSheet()
    title = ParagraphStyle('DocTitle', fontName='Helvetica-Bold', fontSize=18,
                           leading=22, alignment=1, textColor=NAVY, spaceAfter=2)
    subtitle = ParagraphStyle('DocSubtitle', fontName='Helvetica', fontSize=10,
                              leading=12, alignment=1, textColor=ACCENT_BLUE, spaceAfter=8)
    bold10 = ParagraphStyle('Bold10', fontName='Helvetica-Bold', fontSize=9.5,
                            leading=13, textColor=DARKGREY)
    norm9  = ParagraphStyle('Norm9', fontName='Helvetica', fontSize=9,
                            leading=13, textColor=DARKGREY)
    sec    = ParagraphStyle('SecHeader', fontName='Helvetica-Bold', fontSize=11,
                            leading=15, textColor=colors.white)
    check  = ParagraphStyle('CheckItem', fontName='Helvetica', fontSize=9,
                            leading=14, textColor=DARKGREY)
    remark = ParagraphStyle('RemarkText', fontName='Helvetica', fontSize=9.5,
                            leading=14, textColor=DARKGREY)
    return dict(title=title, subtitle=subtitle, bold10=bold10, norm9=norm9,
                sec=sec, check=check, remark=remark)


def section_banner(title_text: str, styles: dict) -> Table:
    """Creates a full-width dark navy banner for major report section headings."""
    p = Paragraph(f'<b>{title_text}</b>', styles['sec'])
    t = Table([[p]], colWidths=[7.2 * inch])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), NAVY),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
    ]))
    return t


# (ref_table_50th, v_min, v_max, centiles_to_draw, unit, w_min, w_max, w_step)
REF_MAP = {
    'bpd':    ({14:26, 18:42, 22:54, 26:66, 30:78, 34:86, 38:93, 42:98}, 0.0, 120.0, [10, 90], "mm", 14.0, 42.0, 4),
    'hc':     ({14:100, 18:152, 22:198, 26:241, 30:281, 34:314, 38:339, 42:354}, 0.0, 400.0, [10, 90], "mm", 14.0, 42.0, 4),
    'ac':     ({14:85, 18:132, 22:175, 26:220, 30:263, 34:305, 38:341, 42:365}, 0.0, 450.0, [10, 90], "mm", 14.0, 42.0, 4),
    'fl':     ({14:15, 18:27, 22:39, 26:50, 30:60, 34:68, 38:75, 42:80}, 0.0, 100.0, [10, 90], "mm", 14.0, 42.0, 4),
    'efw':    ({22:480, 24:670, 26:910, 28:1210, 30:1560, 32:1950, 34:2380, 36:2830, 38:3280, 40:3650, 42:3900}, 0.0, 5500.0, [5, 10, 90, 95], "g", 22.0, 42.0, 4),
    'uma_pi': ({20:1.30, 24:1.18, 28:1.05, 32:0.95, 36:0.86, 40:0.78}, 0.0, 1.8, [5, 95], "PI", 20.0, 40.0, 4),
    'mca_pi': ({20:1.55, 24:1.80, 28:2.05, 32:2.10, 36:1.85, 40:1.50}, 0.0, 3.0, [5, 95], "PI", 20.0, 40.0, 4),
    'cpr':    ({20:1.25, 24:1.60, 28:1.95, 32:2.15, 36:2.00, 40:1.75}, 0.0, 3.5, [5, 95], "Ratio", 20.0, 40.0, 4),
    'uta_pi': ({20:1.18, 24:0.95, 28:0.82, 32:0.75, 36:0.70, 40:0.68}, 0.0, 2.2, [5, 95], "PI", 20.0, 40.0, 4),
    'dv_piv': ({20:0.65, 24:0.60, 28:0.56, 32:0.52, 36:0.50, 40:0.48}, 0.0, 1.5, [5, 95], "PIV", 20.0, 40.0, 4),
    'nt':     ({45:1.2, 50:1.3, 55:1.4, 60:1.5, 65:1.7, 70:1.8, 75:2.0, 80:2.1, 84:2.2}, 0.0, 4.0, [5, 95], "mm", 45.0, 85.0, 10),
}

# Centile multipliers applied to the 50th-centile tables above (same as the charts).
CENTILE_MULTS = {5: 0.76, 10: 0.86, 90: 1.14, 95: 1.24}


def ref_median(param_key: str, ga_weeks: float) -> Optional[float]:
    """Linear interpolation of the 50th centile; None outside the table's GA range."""
    table = REF_MAP[param_key][0]
    weeks = sorted(table)
    if ga_weeks is None or ga_weeks < weeks[0] or ga_weeks > weeks[-1]:
        return None
    for lo, hi in zip(weeks, weeks[1:]):
        if lo <= ga_weeks <= hi:
            return table[lo] + (table[hi] - table[lo]) * (ga_weeks - lo) / (hi - lo)
    return table[weeks[-1]]


def _num(v) -> Optional[float]:
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


GREEN, RED, GREY = '#059669', '#dc2626', '#64748b'


def doppler_status(param_key: str, value, ga_weeks: float) -> str:
    """Status HTML for a Doppler index, judged against the GA-specific 5th/95th centiles."""
    v = _num(value)
    if v is None:
        return '—'
    med = ref_median(param_key, ga_weeks)
    if med is None:
        return f'<font color="{GREY}">No reference outside 20–40w</font>'
    p5, p95 = med * CENTILE_MULTS[5], med * CENTILE_MULTS[95]
    rng = f'5th–95th: {p5:.2f}–{p95:.2f}'
    if param_key in ('uma_pi', 'uta_pi', 'dv_piv'):           # high is abnormal
        if v > p95:
            return f'<font color="{RED}"><b>Raised (&gt;95th centile)</b></font><br/><font size="7" color="{GREY}">{rng}</font>'
        return f'<font color="{GREEN}">Normal (≤95th centile)</font><br/><font size="7" color="{GREY}">{rng}</font>'
    if param_key == 'cpr':                                    # low is abnormal
        if v < p5:
            return f'<font color="{RED}"><b>Low CPR (&lt;5th centile)</b></font><br/><font size="7" color="{GREY}">{rng}</font>'
        return f'<font color="{GREEN}">Normal CPR (≥5th centile)</font><br/><font size="7" color="{GREY}">{rng}</font>'
    # mca_pi: low is abnormal (brain sparing)
    if v < p5:
        return f'<font color="{RED}"><b>Low (&lt;5th centile)</b></font><br/><font size="7" color="{GREY}">{rng}</font>'
    return f'<font color="{GREEN}">Normal (≥5th centile)</font><br/><font size="7" color="{GREY}">{rng}</font>'


def ga_weeks_from(data: dict) -> float:
    """Scan GA in weeks from ga_days or the 'NNw Nd' ga_scan string (default 22w)."""
    if data.get('ga_days'):
        try:
            return float(data['ga_days']) / 7.0
        except (TypeError, ValueError):
            pass
    m = re.findall(r'(\d+(?:\.\d+)?)', str(data.get('ga_scan', '')))
    if m:
        return float(m[0]) + (float(m[1]) / 7.0 if len(m) > 1 else 0.0)
    return 22.0


NORMAL_SOFT_MARKER_PREFIXES = ('normal', 'absent', 'not seen', 'not present', 'no ', 'none', 'three vessel', 'present (normal)')


def soft_marker_is_normal(marker: str, finding) -> bool:
    """A finding is normal if it reads as normal/absent. Nasal bone is the exception:
    there 'absent', 'not seen' or 'hypoplastic' is the abnormal finding."""
    v = str(finding).strip().lower()
    if 'nasal bone' in str(marker).lower():
        return ('present' in v or v.startswith('normal')) and not any(w in v for w in ('absent', 'hypoplastic', 'not seen', 'short'))
    return v in ('no', 'normal') or v.startswith(NORMAL_SOFT_MARKER_PREFIXES)


def build_growth_chart(param_key: str, title_str: str, patient_ga: float, patient_val: Optional[float], patient_crl: Optional[float] = None, history: Optional[list] = None) -> Drawing:
    """Generate authentic, aesthetic, compact FMF vector charts (252x144pt) for side-by-side display."""
    d = Drawing(252, 144)
    d.add(Rect(0, 0, 252, 144, fillColor=colors.HexColor('#ffffff'), strokeColor=colors.HexColor('#cbd5e1'), strokeWidth=1, rx=6, ry=6))
    
    x_min, x_max = 28.0, 224.0
    y_min, y_max = 24.0, 110.0
    w_w = x_max - x_min
    h_h = y_max - y_min
    
    is_nt = (param_key == 'nt')
    x_label = "CRL (mm)" if is_nt else "Gestational age (w)"
    
    # Header title & centile legend subtitle
    d.add(String(10, 128, f"{title_str}", fontName='Helvetica-Bold', fontSize=8.5, fillColor=colors.HexColor('#0055b8')))
    
    ref_map = REF_MAP
    
    data_tuple = ref_map.get(param_key, ref_map['bpd'])
    ref_table, v_min, v_max, centiles_list, unit, w_min, w_max, w_step = data_tuple
    
    cent_subtitle = "— 50th (median)   " + ("— 10th & 90th centiles" if centiles_list==[10,90] else "— 5th, 10th, 90th & 95th" if len(centiles_list)==4 else "— 5th & 95th centiles")
    d.add(String(10, 116, cent_subtitle, fontName='Helvetica', fontSize=6.5, fillColor=colors.HexColor('#64748b')))
    
    def get_x(w: float) -> float:
        return x_min + ((max(w_min, min(w_max, w)) - w_min) / (w_max - w_min)) * w_w
        
    def get_y(v: float) -> float:
        return y_min + ((max(v_min, min(v_max, v)) - v_min) / (v_max - v_min)) * h_h
        
    # Draw X gridlines & numbers
    curr_w = w_min
    while curr_w <= w_max + 0.1:
        gx = get_x(curr_w)
        d.add(Line(gx, y_min, gx, y_max, strokeColor=colors.HexColor('#f1f5f9'), strokeWidth=0.5))
        d.add(String(gx - 4.5, y_min - 9, f"{int(curr_w)}", fontName='Helvetica', fontSize=6.5, fillColor=colors.HexColor('#475569')))
        curr_w += w_step
        
    # Draw Y gridlines (4 horizontal sections = 5 ticks)
    for step in range(0, 5):
        val_step = v_min + (v_max - v_min) * (step / 4.0)
        gy = get_y(val_step)
        d.add(Line(x_min, gy, x_max, gy, strokeColor=colors.HexColor('#f1f5f9'), strokeWidth=0.5))
        lbl = f"{int(val_step)}" if val_step >= 10 or val_step == 0 else f"{val_step:.1f}"
        d.add(String(4, gy - 2.5, lbl, fontName='Helvetica', fontSize=6.5, fillColor=colors.HexColor('#475569')))
        
    # Axis border lines & inside x-label
    d.add(Line(x_min, y_min, x_max, y_min, strokeColor=colors.HexColor('#64748b'), strokeWidth=0.8))
    d.add(Line(x_min, y_min, x_min, y_max, strokeColor=colors.HexColor('#64748b'), strokeWidth=0.8))
    d.add(String(x_max - 68, y_min + 3, x_label, fontName='Helvetica', fontSize=6.5, fillColor=colors.HexColor('#475569')))
    
    # Plot reference percentile curves
    mults = CENTILE_MULTS
    for c in centiles_list:
        pts = []
        for wk, v50 in sorted(ref_table.items()):
            pts.extend([get_x(wk), get_y(v50 * mults[c])])
        d.add(PolyLine(pts, strokeColor=colors.HexColor('#94a3b8'), strokeWidth=0.8, strokeDashArray=[2, 2]))
        d.add(String(x_max + 2, get_y(ref_table[max(ref_table.keys())] * mults[c]) - 2.5, f"{c}th", fontName='Helvetica', fontSize=6, fillColor=colors.HexColor('#64748b')))
        
    pts_50 = []
    for wk, v50 in sorted(ref_table.items()):
        pts_50.extend([get_x(wk), get_y(v50)])
    d.add(PolyLine(pts_50, strokeColor=colors.HexColor('#0284c7'), strokeWidth=1.4))
    d.add(String(x_max + 2, get_y(ref_table[max(ref_table.keys())]) - 2.5, "50th", fontName='Helvetica-Bold', fontSize=6.5, fillColor=colors.HexColor('#0284c7')))
    
    # Earlier visits of this pregnancy: grey dots joined by a line up to today's red dot
    plot_x_val = patient_crl if (is_nt and patient_crl and patient_crl > 0) else patient_ga
    hist = sorted((g, v) for g, v in (history or []) if g and v and g > 0 and v > 0) if not is_nt else []
    if hist:
        line_pts = []
        for g, v in hist:
            line_pts.extend([get_x(g), get_y(v)])
        if patient_val is not None and patient_val > 0 and plot_x_val > 0:
            line_pts.extend([get_x(plot_x_val), get_y(patient_val)])
        if len(line_pts) >= 4:
            d.add(PolyLine(line_pts, strokeColor=colors.HexColor('#7c3aed'), strokeWidth=1.2))
        for i, (g, v) in enumerate(hist, start=1):
            d.add(Circle(get_x(g), get_y(v), 2.8, fillColor=colors.HexColor('#7c3aed'), strokeColor=colors.white, strokeWidth=0.8))
            d.add(String(get_x(g) - 2, get_y(v) + 4, str(i), fontName='Helvetica-Bold', fontSize=5.5, fillColor=colors.HexColor('#7c3aed')))

    # Today's visit: red dot & footer banner
    if patient_val is not None and patient_val > 0 and plot_x_val > 0:
        px = get_x(plot_x_val)
        py = get_y(patient_val)
        d.add(Circle(px, py, 3.5, fillColor=colors.HexColor('#dc2626'), strokeColor=colors.white, strokeWidth=1.0))
        
        annot_str = f"Today: {round(patient_val, 2)} {unit} at {round(plot_x_val, 1)}{'mm' if is_nt else 'w'}" + (f"   |   earlier visits 1-{len(hist)} in purple" if hist else "")
        d.add(String(10, 4, annot_str, fontName='Helvetica-Bold', fontSize=6.5 if hist else 7.5, fillColor=colors.HexColor('#dc2626')))
        
    return d


def render_graph_grid(chart_drawings: list, story: list):
    """Render compact chart drawings side-by-side in an aesthetic two-column dashboard grid."""
    if not chart_drawings:
        return
    rows = []
    for i in range(0, len(chart_drawings), 2):
        col1 = chart_drawings[i]
        col2 = chart_drawings[i+1] if i + 1 < len(chart_drawings) else ''
        rows.append([col1, col2])
        
    t_grid = Table(rows, colWidths=[255, 255])
    t_grid.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(t_grid)
    story.append(Spacer(1, 0.05 * inch))


def format_anatomy_item(label: str, status: str, custom: dict, comments: list = None) -> str:
    """Format anatomy check items using reliable ZapfDingbats glyphs and color highlighting."""
    val = status.lower().strip()

    if not comments:
        comments = []
    elif isinstance(comments, str):
        comments = [comments]

    note_str = ""
    for c in comments:
        if c and str(c).strip():
            c_clean = str(c).strip()
            note_color = "#dc2626" if val not in ('normal', 'seen', 'intact', 'leftside', 'yes', 'closed', 'no', 'clear') and val not in ('not_seen', 'not seen') else "#334155"
            note_str += f'<br/>&nbsp;&nbsp;&nbsp;&nbsp;<font color="{note_color}" size=8><i><b>Note:</b> {c_clean}</i></font>'

    # Check for custom measurement overrides
    lbl_lower = label.lower()
    if 'lateral ventricle' in lbl_lower or label == 'Lateral Ventricles':
        lv = custom.get('lv', '—')
        return f'<font name="ZapfDingbats" color="#059669" size=10>4</font> &nbsp;Lateral Ventricles: <b>{lv} mm</b>' + note_str
    if 'nuchal thickness' in lbl_lower or label == 'Nuchal Thickness':
        nt = custom.get('nt', '—')
        return f'<font name="ZapfDingbats" color="#059669" size=10>4</font> &nbsp;Nuchal Thickness: <b>{nt} mm</b>' + note_str
    if 'cisterna magna' in lbl_lower or label == 'Cisterna Magna':
        cm_val = custom.get('cm', '—')
        return f'<font name="ZapfDingbats" color="#059669" size=10>4</font> &nbsp;Cisterna Magna: <b>{cm_val} mm</b>' + note_str
    if 'fhm' in lbl_lower:
        fhr = custom.get('fhr', '—')
        return f'<font name="ZapfDingbats" color="#059669" size=10>4</font> &nbsp;FHM: <b>{fhr} bpm</b>' + note_str
    if 'regurgitation' in lbl_lower:
        if val in ('abnormal', 'yes', 'present'):
            return f'<font name="ZapfDingbats" color="#dc2626" size=10>8</font> &nbsp;Regurgitation: <font color="#dc2626"><b>Present / Abnormal</b></font>' + note_str
        else:
            return f'<font name="ZapfDingbats" color="#059669" size=10>4</font> &nbsp;Regurgitation: <b>No</b>' + note_str

    # Clean standard suffixes from labels for elegant display
    core_name = label
    for suffix in [' normal', ' seen/normal', ' seen', ' intact', ' leftside', ' no', ' clear']:
        if core_name.lower().endswith(suffix):
            core_name = core_name[: -len(suffix)].strip()
            break

    # Determine status icon and formatting
    if val in ('normal', 'seen', 'intact', 'leftside', 'yes', 'closed', 'no', 'clear'):
        disp = val.capitalize()
        if val == 'leftside': disp = 'Left side'
        return f'<font name="ZapfDingbats" color="#059669" size=10>4</font> &nbsp;{core_name}: <font color="#333333">{disp}</font>' + note_str
    elif val in ('not_seen', 'not seen'):
        return f'<font name="ZapfDingbats" color="#d97706" size=10>8</font> &nbsp;{core_name}: <font color="#d97706"><b>Not seen</b></font>' + note_str
    elif any(w in val for w in ['abnormal', 'defect', 'cyst', 'mass', 'regurg', 'effusion', 'hygroma']):
        # Abnormal / alert item in RED
        disp = status.strip().replace('_', ' ')
        return f'<font name="ZapfDingbats" color="#dc2626" size=10>8</font> &nbsp;{core_name}: <font color="#dc2626"><b>{disp}</b></font>' + note_str
    else:
        # Custom descriptive value from dropdown (e.g., "Normal (square shape)", "Mild dilation")
        disp = status.strip()
        if any(w in val for w in ['normal', 'seen', 'intact', 'clear', 'no ', 'variant']):
            return f'<font name="ZapfDingbats" color="#059669" size=10>4</font> &nbsp;{core_name}: <font color="#0369a1"><b>{disp}</b></font>' + note_str
        else:
            return f'<font name="ZapfDingbats" color="#0ea5e9" size=10>4</font> &nbsp;{core_name}: <font color="#0284c7"><b>{disp}</b></font>' + note_str


# ── Print choices sent by the app as data['print'] ({key: bool}) ─────────────
# Missing keys print, except the ones below (keep in sync with PRINT_DEFAULTS
# in frontend/src/App.tsx).
PRINT_DEFAULTS = {
    'bio.unmeasured_means': False,
    'growth.table': False,
}


def print_on(data: dict, key: str) -> bool:
    prefs = data.get('print') or {}
    return prefs.get(key, PRINT_DEFAULTS.get(key, True)) is not False


DEFAULT_ANATOMY_SECTIONS = {
    'Head': ['Falx seen', 'Skull Bones normal', 'Cavum Septum Pellucidum normal', 'Corpus Callosum seen', 'Choroid Plexus normal', 'Cerebellum/Vermis seen', 'Anterior & Posterior Horns normal', 'Thalamus & Third Ventricle normal', 'Sylvian Fissure seen', 'Lateral Ventricles', 'Nuchal Thickness', 'Cisterna Magna'],
    'Face & Neck': ['Orbits normal', 'Nose normal', 'Jaw normal', 'Lips & Lip Line intact', 'Nasal Bone seen', 'Profile normal', 'Hard & Soft Palate intact', 'Lenses (Both Eyes) seen', 'Neck (No Hygroma) normal'],
    'Thorax & Lungs': ['Right lung normal', 'Left lung normal', 'Diaphragm normal', 'Thymus seen', 'No Pleural Effusion / Mass normal', 'Thoracic Symmetry normal'],
    'Heart & Circulation': ['FHM seen', 'Position leftside', 'Axis normal', '4 Chambers normal', 'Intraventricular Septum normal', 'Foramen Ovale seen', 'Mitral & Tricuspid Valves normal', 'Three-Vessel View (3VV) normal', 'Three-Vessel Trachea View (3VT) normal', 'Pulmonary Veins to LA seen', 'Regurgitation no'],
    'Great Vessels & Outflow': ['LVOT normal', 'RVOT normal', 'Aortic Arch normal', 'Ductal Arch normal', 'Superior Vena Cava (SVC) normal', 'Inferior Vena Cava (IVC) normal'],
    'Abdomen & Pelvis': ['Stomach/Situs normal', 'Kidney (Left) seen', 'Kidney (Right) seen', 'Bladder seen', 'Abdominal Wall normal', 'Bowel echogenicity normal', 'Gallbladder seen', 'Adrenal Glands normal', 'No Ascites / Mass normal'],
    'Spine & Skeleton': ['Ossification Centres seen', 'Skin Line intact', 'Cervical & Thoracic Spine normal', 'Lumbar & Sacral Spine normal', 'Vertebral Alignment normal'],
    'Extremities': ['12 Long Bones seen', 'Both Hands & Thumbs seen', 'Both Feet & Ankles seen', 'Pelvic Bones & Clavicles normal'],
    'Umbilical Cord & Placenta': ['Cord Insertion normal', '3 Vessel Cord seen', 'Ductus Venosus flow normal', 'Amniotic Fluid echogenicity clear'],
}


def _ordinal(n: float) -> str:
    n = int(round(n))
    suffix = 'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f'{n}{suffix}'


def _structure_name(item: str) -> str:
    return re.sub(r'\s+(seen|normal|intact|no|clear)$', '', item.strip(), flags=re.I)


def auto_impression(data: dict) -> str:
    """Default impression when the summary box is left empty, built only from
    what was actually recorded (replaces a fixed 'all normal, cephalic' text)."""
    parts = []
    number = str(data.get('fetal_number') or 'SINGLE').strip().upper()
    cardiac = str(data.get('cardiac_activity') or '').strip().upper()
    pres = str(data.get('presentation') or '').strip().lower()
    kind = 'Twin' if number.startswith('TWIN') else 'Triplet' if number.startswith('TRIPLET') else 'Single'
    lead = f"{kind} {'live ' if cardiac == 'SEEN' else ''}intrauterine gestation"
    if pres:
        lead += f' in {pres} presentation'
    parts.append(lead + '.')
    if cardiac and cardiac != 'SEEN':
        parts.append(f'Fetal cardiac activity: {cardiac.lower()}.')

    efw = next((r for r in data.get('biometry', []) if r.get('param') == 'EFW'), None)
    c = _num(str(efw.get('perc', '')).replace('%', '')) if efw else None
    if efw and c is not None:
        if c < 10:
            parts.append(f'Estimated fetal weight {efw["meas"]} is below the 10th centile (small for gestational age); '
                         'clinical correlation and a follow-up growth scan are advised.')
        elif c > 90:
            parts.append(f'Estimated fetal weight {efw["meas"]} is above the 90th centile (large for gestational age).')
        else:
            parts.append(f'Fetal growth is appropriate for gestational age (EFW {efw["meas"]}, {_ordinal(c)} centile).')

    anat = data.get('anatomy') or {}
    if anat and print_on(data, 'sec.anatomy'):
        def bad(v):
            v = str(v).lower()
            return v == 'abnormal' or any(w in v for w in ('abnormal', 'cyst', 'defect', 'cpam'))
        abn = [k for k, v in anat.items() if bad(v)]
        unseen = [_structure_name(k) for k, v in anat.items() if str(v).lower() in ('not_seen', 'not seen')]
        if abn:
            parts.append('Finding(s) noted: ' + ', '.join(
                _structure_name(k) + ('' if str(anat[k]).lower() == 'abnormal' else f' ({anat[k]})') for k in abn) + '.')
        else:
            parts.append('No obvious structural anomaly detected in the visualized structures.')
        if unseen:
            parts.append('Not visualized: ' + ', '.join(unseen) + '.')

    sm = data.get('soft_markers') or {}
    flagged = [k for k, v in sm.items() if not soft_marker_is_normal(k, v)]
    if flagged:
        parts.append('Aneuploidy soft marker(s) present: ' + ', '.join(flagged) + '.')
    return ' '.join(parts)


def generate_pdf(data: dict, output_path: str):
    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        rightMargin=36, leftMargin=36,
        topMargin=32, bottomMargin=32
    )
    st = make_styles()
    story = []

    # ── HEADER & TITLE ───────────────────────────────────────────────────────
    story.append(Paragraph("FETAL ANOMALY DIAGNOSTIC SCAN REPORT", st['title']))
    story.append(Paragraph("COMPREHENSIVE ULTRASOUND ASSESSMENT", st['subtitle']))
    story.append(HRFlowable(width="100%", thickness=2, color=NAVY, spaceAfter=10))

    # ── PRINT CHOICES & SECTION NUMBERING ────────────────────────────────────
    def P(key: str) -> bool:
        return print_on(data, key)

    sec_counter = [0]

    def banner(title: str):
        sec_counter[0] += 1
        return section_banner(f"{sec_counter[0]}. {title}", st)

    def has(v) -> bool:
        return v not in (None, '', '—', '-') and str(v).strip() not in ('', '—', 'None', 'nan')

    # Earlier visits of this pregnancy (oldest first), excluding today's exam date
    today = parse_date(data.get('exam_date'))
    prior = [v for v in (data.get('prior_visits') or []) if isinstance(v, dict)
             and not (today and parse_date(v.get('exam_date')) == today)]

    def history(key: str):
        if not P('trend.prior'):
            return None
        return [(v['ga_days'] / 7.0, v[key]) for v in prior if v.get('ga_days') and v.get(key)]

    TICK = '<font name="ZapfDingbats" color="#059669" size=10>4</font> &nbsp;'
    CROSS = '<font name="ZapfDingbats" color="#dc2626" size=10>8</font> &nbsp;'

    # ── PATIENT DETAILS BLOCK ────────────────────────────────────────────────
    left = [('Patient Name:', f'<b>{data.get("patient_name","").upper()}</b>'),
            ('Patient ID:', data.get('patient_id', ''))]
    if P('pt.refdoc'):
        left.append(('Referring Doctor:', data.get('referring_doctor', '').upper()))
    left.append(('Sonologist:', data.get('doctor_name', '').upper()))
    right = [('Date:', data.get('exam_date', ''))]
    if P('pt.lmp'):
        right += [('GA (LMP):', data.get('ga_lmp', '')), ('EDD (LMP):', data.get('edd_lmp', ''))]
    if data.get('visit_no'):
        right.insert(1, ('Visit No.:', f'<b>{data.get("visit_no")}</b>'))
    right.append(('GA (Scan):', f'<b>{data.get("ga_scan","")}</b>'))
    if P('pt.eddscan'):
        right.append(('EDD (Scan):', data.get('edd_scan', '')))
    ph_data = []
    for i in range(max(len(left), len(right))):
        l = left[i] if i < len(left) else ('', '')
        r = right[i] if i < len(right) else ('', '')
        ph_data.append([Paragraph(f'<b>{l[0]}</b>' if l[0] else '', st['bold10']), Paragraph(l[1], st['norm9']),
                        Paragraph(f'<b>{r[0]}</b>' if r[0] else '', st['bold10']), Paragraph(r[1], st['norm9'])])
    t_ph = Table(ph_data, colWidths=[1.5*inch, 2.6*inch, 1.2*inch, 1.9*inch])
    t_ph.setStyle(TableStyle([
        ('VALIGN',(0,0),(-1,-1),'TOP'),
        ('TOPPADDING',(0,0),(-1,-1),3),
        ('BOTTOMPADDING',(0,0),(-1,-1),3),
        ('BACKGROUND',(0,0),(-1,-1),HEADER_BG),
        ('BOX',(0,0),(-1,-1),1,BORDER_COLOR),
        ('INNERGRID',(0,0),(-1,-1),0.5,colors.HexColor('#e2e8f0')),
    ]))
    story.append(t_ph)
    story.append(Spacer(1, 0.16 * inch))

    # ── FETAL DETAILS ────────────────────────────────────────────────────────
    myo = str(data.get('myometrial_interface', 'yes')).lower()
    myo_text = 'Clearly defined' if myo in ('yes', 'true', 'defined') else '<font color="#dc2626"><b>Indistinct (loss of clear zone)</b></font>'
    fd_items = [
        ('fd.number', 'Fetal Number', data.get('fetal_number', '')),
        ('fd.placenta', 'Placenta Location', data.get('placenta', '')),
        ('fd.cardiac', 'Cardiac Activity', f'<b>{data.get("cardiac_activity","")}</b>' if has(data.get('cardiac_activity')) else ''),
        ('fd.liquor', 'Liquor (AFI)', f"{data.get('liquor','')}  {data.get('afi','')}".strip()),
        ('fd.presentation', 'Presentation', data.get('presentation', '')),
        ('fd.myometrial', 'Myometrial Interface', myo_text),
    ]
    fd_items = [(lbl, val) for key, lbl, val in fd_items if P(key) and has(val)]
    if P('sec.fetal') and fd_items:
        story.append(banner("FETAL DETAILS"))
        story.append(Spacer(1, 0.04 * inch))
        if len(fd_items) % 2:
            fd_items.append(('', ''))
        fd_data = []
        for i in range(0, len(fd_items), 2):
            (l1, v1), (l2, v2) = fd_items[i], fd_items[i + 1]
            fd_data.append([Paragraph(f'<b>{l1}</b>', st['bold10']), Paragraph(str(v1), st['norm9']),
                            Paragraph(f'<b>{l2}</b>' if l2 else '', st['bold10']), Paragraph(str(v2), st['norm9'])])
        t_fd = Table(fd_data, colWidths=[1.6*inch, 2.0*inch, 1.6*inch, 2.0*inch])
        t_fd.setStyle(TableStyle([
            ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
            ('TOPPADDING',(0,0),(-1,-1),5),
            ('BOTTOMPADDING',(0,0),(-1,-1),5),
            ('LEFTPADDING',(0,0),(-1,-1),6),
            ('GRID',(0,0),(-1,-1),0.5,BORDER_COLOR),
            ('BACKGROUND',(0,0),(0,-1),LIGHT_BG),
            ('BACKGROUND',(2,0),(2,-1),LIGHT_BG),
        ]))
        story.append(t_fd)
        story.append(Spacer(1, 0.16 * inch))

    # ── FETAL BIOMETRY ───────────────────────────────────────────────────────
    biometry = [r for r in data.get('biometry', []) if r.get('meas')]
    if P('sec.biometry') and biometry:
        story.append(banner("FETAL BIOMETRY & ESTIMATED WEIGHT"))
        story.append(Spacer(1, 0.04 * inch))
        bm_rows = [[
            Paragraph('<b>Parameter</b>', st['bold10']),
            Paragraph('<b>Measurement</b>', st['bold10']),
            Paragraph('<b>Percentile (FMF)</b>', st['bold10']),
        ]]
        for row in biometry:
            perc_str = row.get('perc', '')
            perc_display = perc_str or '—'
            try:
                p_val = float(perc_str.replace('%', '').strip())
                if p_val < 10.0 or p_val > 90.0:
                    perc_display = f'<font color="#dc2626"><b>{perc_str} (Abnormal)</b></font>'
            except Exception:
                pass
            is_efw = row.get("param") == "EFW"
            bm_rows.append([
                Paragraph(f'<b>{row.get("param","")}</b>' if is_efw else row.get('param', ''), st['norm9']),
                Paragraph(f'<b>{row.get("meas","")}</b>' if is_efw else row.get('meas', ''), st['norm9']),
                Paragraph(perc_display, st['norm9']),
            ])
        t_bm = Table(bm_rows, colWidths=[2.4*inch, 2.4*inch, 2.4*inch])
        t_bm_style = [
            ('BACKGROUND',(0,0),(-1,0),HEADER_BG),
            ('ALIGN',(1,0),(-1,-1),'CENTER'),
            ('TOPPADDING',(0,0),(-1,-1),5),
            ('BOTTOMPADDING',(0,0),(-1,-1),5),
            ('LEFTPADDING',(0,0),(-1,-1),10),
            ('GRID',(0,0),(-1,-1),0.5,BORDER_COLOR),
        ]
        for r_idx in range(1, len(bm_rows)):
            if r_idx % 2 == 1:
                t_bm_style.append(('BACKGROUND', (0, r_idx), (-1, r_idx), LIGHT_BG))
        t_bm.setStyle(TableStyle(t_bm_style))
        story.append(t_bm)
        story.append(Spacer(1, 0.16 * inch))

    # ── SERIAL GROWTH TREND (earlier visits of this pregnancy + today) ──────
    if prior and P('sec.trend'):
        def bio_val(param, field):
            row = next((r for r in biometry if str(r.get('param', '')).upper() == param), None)
            return vnum(row.get(field)) if row else None
        cur = {'exam_date': data.get('exam_date', ''), 'ga_days': _num(data.get('ga_days')),
               'efw': bio_val('EFW', 'meas'), 'efw_p': bio_val('EFW', 'perc'), 'ac_p': bio_val('AC', 'perc')}
        series = prior + [cur]
        head = ['Visit', 'Date', 'GA', 'EFW (g)', 'EFW centile', 'AC centile', 'Growth since last']
        t_rows = [[Paragraph(f'<b>{h}</b>', st['bold10']) for h in head]]
        alerts = []
        for i, v in enumerate(series):
            ga = v.get('ga_days')
            ga_txt = f"{int(ga // 7)}w {int(round(ga % 7))}d" if ga else '—'
            efw, efw_p, ac_p = v.get('efw'), v.get('efw_p'), v.get('ac_p')
            growth = '—'
            if i > 0:
                pv = series[i - 1]
                d1, d0 = parse_date(v.get('exam_date')), parse_date(pv.get('exam_date'))
                days = (d1 - d0).days if d1 and d0 else ((ga - pv['ga_days']) if ga and pv.get('ga_days') else None)
                if efw and pv.get('efw') and days and days > 0:
                    growth = f"{int(round((efw - pv['efw']) / days))} g/day over {days} d"
                for lbl, key in (('EFW', 'efw_p'), ('AC', 'ac_p')):
                    q0, q1 = quartile(pv.get(key)), quartile(v.get(key))
                    if q0 is not None and q1 is not None and q0 - q1 >= 2:
                        alerts.append(f"{lbl} centile fell from {pv[key]:.0f} to {v[key]:.0f} (visit {i} to {i + 1}), "
                                      "crossing 2 or more quartiles: assess for fetal growth restriction.")
            def cen(p):
                if p is None: return '—'
                return f'<font color="#dc2626"><b>{p:.0f}</b></font>' if p < 10 or p > 90 else f'{p:.0f}'
            is_today = i == len(series) - 1
            cells = [f'<b>{i + 1}{" (today)" if is_today else ""}</b>', v.get('exam_date') or '—', ga_txt,
                     f'{efw:.0f}' if efw else '—', cen(efw_p), cen(ac_p), growth]
            t_rows.append([Paragraph(c, st['norm9']) for c in cells])
        story.append(banner("SERIAL GROWTH TREND (THIS PREGNANCY)"))
        story.append(Spacer(1, 0.04 * inch))
        t_tr = Table(t_rows, colWidths=[0.85*inch, 0.95*inch, 0.75*inch, 0.8*inch, 0.95*inch, 0.95*inch, 1.95*inch])
        t_tr_style = [('BACKGROUND', (0, 0), (-1, 0), HEADER_BG), ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                      ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('TOPPADDING', (0, 0), (-1, -1), 4),
                      ('BOTTOMPADDING', (0, 0), (-1, -1), 4), ('LEFTPADDING', (0, 0), (-1, -1), 5),
                      ('BACKGROUND', (0, len(t_rows) - 1), (-1, len(t_rows) - 1), LIGHT_BG)]
        t_tr.setStyle(TableStyle(t_tr_style))
        story.append(t_tr)
        if alerts:
            story.append(Spacer(1, 0.05 * inch))
            for a in alerts:
                story.append(Paragraph(f'<font color="#dc2626"><b>Alert:</b> {a}</font>', st['norm9']))
        story.append(Spacer(1, 0.16 * inch))

    # ── FETAL ANATOMY CHECKLIST ──────────────────────────────────────────────
    custom = data.get('custom_measures', {})
    anatomy = data.get('anatomy', {})
    anatomy_comments = data.get('anatomy_comments', {})
    anatomy_sections = data.get('anatomy_sections', {})

    if not anatomy_sections or not isinstance(anatomy_sections, dict):
        anatomy_sections = DEFAULT_ANATOMY_SECTIONS

    def build_anatomy_block(section_title: str, candidate_items: list, cols: int = 3):
        """Builds an anatomy table only for items explicitly evaluated (ticked)."""
        active_items = []
        for item in candidate_items:
            item_clean = item.strip()
            if item_clean in anatomy or item in anatomy:
                active_items.append(item_clean if item_clean in anatomy else item)
            elif item == 'Lateral Ventricles' and str(custom.get('lv', '')).strip():
                active_items.append(item)
            elif item == 'Nuchal Thickness' and str(custom.get('nt', '')).strip():
                active_items.append(item)
            elif item == 'Cisterna Magna' and str(custom.get('cm', '')).strip():
                active_items.append(item)

        if not active_items:
            return []

        has_comments = any(bool(anatomy_comments.get(i, [])) for i in active_items)
        if has_comments:
            cols = min(cols, 2)

        elements = []
        p_head = Paragraph(f'<b><u>{section_title.upper()}</u></b>', ParagraphStyle('SubSec', fontName='Helvetica-Bold', fontSize=9.5, textColor=NAVY, spaceAfter=3, spaceBefore=4))
        cells = []
        for item_key in active_items:
            val = anatomy.get(item_key, 'normal')
            comments = anatomy_comments.get(item_key, [])
            cells.append(Paragraph(format_anatomy_item(item_key, val, custom, comments), st['check']))
        while len(cells) % cols != 0:
            cells.append(Paragraph('', st['check']))

        rows = [cells[i:i+cols] for i in range(0, len(cells), cols)]
        col_w = 7.2 * inch / cols
        t = Table(rows, colWidths=[col_w]*cols)
        t.setStyle(TableStyle([
            ('VALIGN',(0,0),(-1,-1),'TOP'),
            ('BOTTOMPADDING',(0,0),(-1,-1),3),
            ('TOPPADDING',(0,0),(-1,-1),2),
            ('LEFTPADDING',(0,0),(-1,-1),2),
        ]))
        elements.append(p_head)
        elements.append(t)
        elements.append(Spacer(1, 0.06 * inch))
        return elements

    anatomy_story = []
    if P('sec.anatomy'):
        for section_title, candidate_list in anatomy_sections.items():
            candidate_items = list(candidate_list)
            if section_title.lower() == 'head':
                for special in ['Lateral Ventricles', 'Nuchal Thickness', 'Cisterna Magna']:
                    if special not in candidate_items:
                        candidate_items.append(special)
            default_cols = 2 if len(candidate_items) <= 3 else 3
            anatomy_story.extend(build_anatomy_block(section_title, candidate_items, cols=default_cols))

    # Placenta, cervix & maternal structures (printed under anatomy, or on its own)
    plac_cells = []
    if P('sec.placenta'):
        if P('pl.site') and has(data.get('placenta')):
            plac_cells.append(f'{TICK}Placental Site: <b>{data.get("placenta")}</b>')
        if P('pl.dist') and has(data.get('placenta_dist')):
            plac_cells.append(f'{TICK}Dist from Int. Os: <b>{data.get("placenta_dist")} cm</b>')
        if P('pl.cervix'):
            closed = data.get('cervix_closed', True)
            status = '<font color="#059669"><b>Closed</b></font>' if closed else '<font color="#dc2626"><b>Open / Abnormal</b></font>'
            mark = TICK if closed else CROSS
            if has(data.get('cervix_length')):
                plac_cells.append(f'{mark}Cervical Length: <b>{data.get("cervix_length")} cm</b> ({status})')
            else:
                plac_cells.append(f'{mark}Cervix: {status}')
        if P('pl.uterus'):
            plac_cells.append(f'{TICK}Maternal Uterus: <font color="#333333">Normal</font>')
        if P('pl.adnexa'):
            plac_cells.append(f'{TICK}Adnexa: <font color="#333333">Normal</font>')

    if anatomy_story or plac_cells:
        story.append(banner("FETAL ANATOMY ASSESSMENT" if anatomy_story else "PLACENTA, CERVIX & MATERNAL STRUCTURES"))
        story.append(Spacer(1, 0.04 * inch))
        story.extend(anatomy_story)
        if plac_cells:
            if anatomy_story:
                story.append(Paragraph('<b><u>PLACENTA, CERVIX & MATERNAL STRUCTURES</u></b>', ParagraphStyle('SubSec2', fontName='Helvetica-Bold', fontSize=9.5, textColor=NAVY, spaceAfter=3, spaceBefore=4)))
            cells = [Paragraph(c, st['check']) for c in plac_cells]
            while len(cells) % 3:
                cells.append(Paragraph('', st['check']))
            t_plac = Table([cells[i:i+3] for i in range(0, len(cells), 3)], colWidths=[2.4*inch, 2.4*inch, 2.4*inch])
            t_plac.setStyle(TableStyle([
                ('VALIGN',(0,0),(-1,-1),'TOP'),
                ('BOTTOMPADDING',(0,0),(-1,-1),4),
                ('TOPPADDING',(0,0),(-1,-1),2),
                ('LEFTPADDING',(0,0),(-1,-1),2),
            ]))
            story.append(t_plac)
        story.append(Spacer(1, 0.16 * inch))

    # ── ANEUPLOIDY SOFT MARKERS (2ND TRIMESTER) ──────────────────────────────
    soft_markers = data.get('soft_markers', {})
    if soft_markers and isinstance(soft_markers, dict):
        story.append(banner("ANEUPLOIDY SOFT MARKERS (2ND TRIMESTER SCREENING)"))
        story.append(Spacer(1, 0.04 * inch))
        sm_rows = [[Paragraph('<b>Ultrasound Soft Marker</b>', st['bold10']), Paragraph('<b>Sonographic Finding</b>', st['bold10']), Paragraph('<b>Aneuploidy Modifier Status</b>', st['bold10'])]]
        for m_key, m_val in soft_markers.items():
            is_abn = not soft_marker_is_normal(m_key, m_val)
            stat = '<font color="#dc2626"><b>Abnormal (LR+ increased)</b></font>' if is_abn else '<font color="#059669">Normal / Unremarkable</font>'
            sm_rows.append([Paragraph(f'<b>{m_key}</b>', st['norm9']), Paragraph(str(m_val), st['norm9']), Paragraph(stat, st['norm9'])])
        t_sm = Table(sm_rows, colWidths=[2.5*inch, 2.3*inch, 2.4*inch])
        t_sm.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), HEADER_BG), ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4), ('LEFTPADDING', (0, 0), (-1, -1), 8)]))
        story.append(t_sm)
        story.append(Spacer(1, 0.16 * inch))

    # ── Values used by charts ────────────────────────────────────────────────
    patient_ga = ga_weeks_from(data)
    patient_vals = {}
    for b_item in biometry:
        param = str(b_item.get('param', '')).lower()
        val_str = str(b_item.get('meas', '')).lower().replace(' mm', '').replace(' g', '').replace('(mean)', '').strip()
        num_match = re.findall(r'(\d+(?:\.\d+)?)', val_str)
        if num_match:
            f_val = float(num_match[0])
            for key in ('bpd', 'hc', 'ac', 'fl', 'efw', 'crl'):
                if param.startswith(key):
                    patient_vals[key] = f_val
                    break
    if has(custom.get('nt')):
        try: patient_vals['nt'] = float(str(custom.get('nt')).replace('mm', '').strip())
        except Exception: pass
    selected_graphs = data.get('selected_graphs', {})

    # ── FETAL & MATERNAL DOPPLER ASSESSMENT ──────────────────────────────────
    dop = data.get('doppler', {}) or {}
    dop_ga = patient_ga
    lt_val, rt_val = dop.get('lt'), dop.get('rt')
    mean_val = dop.get('mean') or dop.get('uta_pi_mean')
    if not has(mean_val) and has(lt_val) and has(rt_val):
        try: mean_val = f"{(float(lt_val) + float(rt_val)) / 2:.3f}"
        except Exception: mean_val = None
    uma_pi, mca_pi = dop.get('uma_pi'), dop.get('mca_pi')
    cpr_val = dop.get('cpr')
    if not has(cpr_val) and has(mca_pi) and has(uma_pi):
        try: cpr_val = f"{(float(mca_pi) / float(uma_pi)):.2f}"
        except Exception: cpr_val = None
    dv_piv = dop.get('dv_piv')
    dv_wave = dop.get('dv_waveform') or ''
    mca_psv = dop.get('mca_psv')

    def dash(v):
        return v if has(v) else '—'

    dop_rows, printed_dop = [], set()
    if P('sec.doppler'):
        if P('dop.uta') and (has(lt_val) or has(rt_val) or has(mean_val)):
            dop_rows.append(['Uterine Artery PI (Left / Right / Mean)', f'Lt: <b>{dash(lt_val)}</b> | Rt: <b>{dash(rt_val)}</b> | Mean: <b>{dash(mean_val)}</b>', doppler_status('uta_pi', mean_val, dop_ga)])
            printed_dop.add('uta_pi')
        if P('dop.mca_psv') and has(mca_psv):
            exp, mom = _num(dop.get('mca_psv_expected')), _num(dop.get('mca_psv_mom'))
            val_txt = f'<b>{mca_psv} cm/s</b>' + (f' (expected {exp:.1f})' if exp else '')
            if mom is not None:
                cat = dop.get('mca_anemia_category') or ''
                colour = RED if mom > 1.5 else ('#b45309' if mom > 1.29 else GREEN)
                stat = f'<font color="{colour}"><b>{mom:.2f} MoM</b>{" — " + cat if cat else ""}</font>'
            else:
                stat = '—'
            dop_rows.append(['MCA Peak Systolic Velocity (Anaemia)', val_txt, stat])
        if P('dop.uma') and has(uma_pi):
            dop_rows.append(['Umbilical Artery PI (UmA PI)', f'<b>{uma_pi}</b>', doppler_status('uma_pi', uma_pi, dop_ga)])
            printed_dop.add('uma_pi')
        if P('dop.mca') and has(mca_pi):
            dop_rows.append(['Middle Cerebral Artery PI (MCA PI)', f'<b>{mca_pi}</b>', doppler_status('mca_pi', mca_pi, dop_ga)])
            printed_dop.add('mca_pi')
        if P('dop.cpr') and has(cpr_val):
            dop_rows.append(['Cerebroplacental Ratio (CPR = MCA/UmA)', f'<b>{cpr_val}</b>', doppler_status('cpr', cpr_val, dop_ga)])
            printed_dop.add('cpr')
        if P('dop.dv') and (has(dv_piv) or has(dv_wave)):
            abn_wave = 'Reversed' in str(dv_wave) or 'Absent' in str(dv_wave)
            wave_stat = ('<font color="#dc2626"><b>Abnormal A-wave</b></font>' if abn_wave else '<font color="#059669">Positive A-wave</font>') if has(dv_wave) else ''
            piv_stat = doppler_status('dv_piv', dv_piv, dop_ga) if has(dv_piv) else ''
            dop_rows.append(['<b>Ductus Venosus PIV & Waveform</b>', f'PIV: <b>{dash(dv_piv)}</b> | Waveform: <b>{dash(dv_wave)}</b>', '<br/>'.join(x for x in (wave_stat, piv_stat) if x)])
            if has(dv_piv):
                printed_dop.add('dv_piv')

    for d_key, p_key in [('mean', 'uta_pi'), ('uma_pi', 'uma_pi'), ('mca_pi', 'mca_pi'), ('cpr', 'cpr'), ('dv_piv', 'dv_piv')]:
        v = mean_val if d_key == 'mean' else (cpr_val if d_key == 'cpr' else dop.get(d_key))
        if p_key in printed_dop and _num(v) is not None:
            patient_vals[p_key] = _num(v)

    dop_graph_keys = {'uma_pi': 'Umbilical Artery PI (UmA PI)', 'mca_pi': 'Middle Cerebral Artery PI (MCA PI)', 'cpr': 'Cerebroplacental Ratio (CPR)', 'uta_pi': 'Mean Uterine Artery PI (UtA PI)', 'dv_piv': 'Ductus Venosus PIV (DV PIV)'}
    dop_drawings = [build_growth_chart(k, t, patient_ga, patient_vals[k], history=history(k))
                    for k, t in dop_graph_keys.items()
                    if k in printed_dop and selected_graphs.get(k) is not False and k in patient_vals]

    if dop_rows:
        story.append(banner("FETAL & MATERNAL DOPPLER ASSESSMENT"))
        story.append(Spacer(1, 0.04 * inch))
        header = [Paragraph('<b>Vessel / Doppler Index</b>', st['bold10']), Paragraph('<b>Recorded Value / Waveform</b>', st['bold10']), Paragraph('<b>Reference Centile & Status</b>', st['bold10'])]
        rows = [header] + [[Paragraph(a, st['norm9']), Paragraph(b, st['norm9']), Paragraph(c, st['norm9'])] for a, b, c in dop_rows]
        t_dop = Table(rows, colWidths=[2.3*inch, 2.5*inch, 2.4*inch])
        t_dop_style = [
            ('BACKGROUND', (0, 0), (-1, 0), HEADER_BG),
            ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ]
        for idx in range(1, len(rows)):
            if idx % 2 == 1: t_dop_style.append(('BACKGROUND', (0, idx), (-1, idx), LIGHT_BG))
        t_dop.setStyle(TableStyle(t_dop_style))
        story.append(t_dop)
        story.append(Spacer(1, 0.12 * inch))
        if dop_drawings:
            render_graph_grid(dop_drawings, story)

    # ── FMF RISK ASSESSMENT ──────────────────────────────────────────────────
    risk_assessment = data.get('risk_assessment', {})
    if risk_assessment and isinstance(risk_assessment, dict):
        risk_rows = [
            [Paragraph('<b>Evaluation Engine</b>', st['bold10']), Paragraph('<b>Calculated Risk Ratios</b>', st['bold10']), Paragraph('<b>Risk Status & Recommendation</b>', st['bold10'])]
        ]
        for engine_key, r_data in risk_assessment.items():
            if not r_data or not isinstance(r_data, dict): continue
            title = r_data.get('title', engine_key.upper())
            is_high = r_data.get('is_high_risk', False) or r_data.get('t21_high_risk', False) or r_data.get('t18_13_high_risk', False)
            rec = r_data.get('recommendation', 'Routine management')

            ratios_list = []
            for k, label in [
                ('risk_pe_early_ratio', 'Early PE (&lt;34w)'), ('risk_pe_preterm_ratio', 'Preterm PE (&lt;37w)'), ('risk_pe_term_ratio', 'Term PE (37w+)'),
                ('comb_t21_ratio', 'Trisomy 21 (Down)'), ('comb_t18_ratio', 'Trisomy 18 (Edwards)'), ('comb_t13_ratio', 'Trisomy 13 (Patau)'),
                ('sga_preterm_ratio', 'Preterm SGA (&lt;37w)'), ('sga_term_ratio', 'Term SGA (37w+)'),
                ('gdm_risk_percent', 'GDM Probability'),
                ('preterm_34_ratio', 'Spontaneous PTB (&lt;34w)'), ('preterm_37_ratio', 'Spontaneous PTB (&lt;37w)')
            ]:
                val = r_data.get(k)
                if val and val != 'N/A':
                    if k == 'gdm_risk_percent' and not str(val).endswith('%'): val = f"{val}%"
                    ratios_list.append(f"<b>{label}:</b> {val}")

            ratios_text = "<br/>".join(ratios_list) if ratios_list else "Risk calculated within expected range."
            status_badge = '<font color="#dc2626"><b>HIGH RISK (Above threshold)</b></font>' if is_high else '<font color="#059669"><b>LOW RISK (Normal screen)</b></font>'
            rec_text = f'<font color="#b91c1c">{rec}</font>' if is_high else f'<font color="#333333">{rec}</font>'
            risk_rows.append([Paragraph(f'<b>{title}</b>', st['norm9']), Paragraph(ratios_text, st['norm9']), Paragraph(f"{status_badge}<br/><br/><i>{rec_text}</i>", st['norm9'])])

        if len(risk_rows) > 1:
            story.append(banner("FMF MULTI-PARAMETER RISK ASSESSMENT"))
            story.append(Spacer(1, 0.04 * inch))
            t_risk = Table(risk_rows, colWidths=[2.2*inch, 2.4*inch, 2.6*inch])
            t_risk_style = [('BACKGROUND', (0, 0), (-1, 0), HEADER_BG), ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR), ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 6), ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6)]
            for r_idx in range(1, len(risk_rows)):
                if r_idx % 2 == 1: t_risk_style.append(('BACKGROUND', (0, r_idx), (-1, r_idx), LIGHT_BG))
            t_risk.setStyle(TableStyle(t_risk_style))
            story.append(t_risk)
            story.append(Spacer(1, 0.16 * inch))

    # ── FETAL GROWTH ASSESSMENT (charts for measured parameters) ─────────────
    growth_keys = {'bpd': 'Biparietal Diameter (BPD)', 'hc': 'Head Circumference (HC)', 'ac': 'Abdominal Circumference (AC)', 'fl': 'Femur Length (FL)', 'efw': 'Estimated Fetal Weight (EFW)'}
    growth_drawings = [build_growth_chart(k, t, patient_ga, patient_vals[k], history=history(k))
                       for k, t in growth_keys.items()
                       if selected_graphs.get(k) is not False and k in patient_vals] if P('sec.biometry') else []
    growth_table_rows = []
    if P('growth.table') and P('sec.biometry'):
        for item in biometry:
            param = str(item.get('param', ''))
            if 'EFW' in param or 'CRL' in param: continue
            growth_table_rows.append([Paragraph(f'<b>{param}</b>', st['norm9']), Paragraph(str(item.get('meas', '')), st['norm9']), Paragraph(f'<font color="#0055b8"><b>{item.get("perc") or "—"}</b></font>', st['norm9'])])

    if growth_drawings or growth_table_rows:
        story.append(banner("FETAL GROWTH ASSESSMENT (14-42 WEEKS)"))
        story.append(Spacer(1, 0.04 * inch))
        if growth_table_rows:
            header = [Paragraph('<b>Biometry Parameter</b>', st['bold10']), Paragraph('<b>Recorded Value</b>', st['bold10']), Paragraph('<b>Percentile</b>', st['bold10'])]
            t_bio = Table([header] + growth_table_rows, colWidths=[2.4*inch, 2.4*inch, 2.4*inch])
            t_bio.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), HEADER_BG), ('GRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5), ('LEFTPADDING', (0, 0), (-1, -1), 8)]))
            story.append(t_bio)
            story.append(Spacer(1, 0.08 * inch))
        if growth_drawings:
            render_graph_grid(growth_drawings, story)

    # ── FIRST TRIMESTER NT (only when a CRL was measured, i.e. an 11-14w scan) ─
    if 'crl' in patient_vals and selected_graphs.get('nt') is not False and P('sec.nt'):
        story.append(banner("FIRST TRIMESTER SCREENING & NUCHAL TRANSLUCENCY (NT)"))
        story.append(Spacer(1, 0.04 * inch))
        nt_val = patient_vals.get('nt', '—')
        crl_val = patient_vals['crl']
        story.append(Paragraph(f"<b>Nuchal Translucency (NT):</b> <b>{nt_val} mm</b> &nbsp;&nbsp;|&nbsp;&nbsp; <b>Crown-Rump Length (CRL):</b> <b>{crl_val} mm</b>", st['norm9']))
        story.append(Spacer(1, 0.06 * inch))
        nt_chart = build_growth_chart('nt', 'Nuchal Translucency vs CRL', patient_ga, patient_vals.get('nt'), patient_crl=crl_val)
        render_graph_grid([nt_chart], story)

    # ── SUMMARY & IMPRESSION ─────────────────────────────────────────────────
    summary_block = []
    if P('sec.summary'):
        summary_block.append(banner("SUMMARY / REMARKS & IMPRESSION"))
        summary_block.append(Spacer(1, 0.04 * inch))
        summary_text = data.get('summary', '').strip() or auto_impression(data)
        t_sum = Table([[Paragraph(summary_text, st['remark'])]], colWidths=[7.2 * inch])
        t_sum.setStyle(TableStyle([
            ('TOPPADDING',(0,0),(-1,-1),8),
            ('BOTTOMPADDING',(0,0),(-1,-1),8),
            ('LEFTPADDING',(0,0),(-1,-1),10),
            ('RIGHTPADDING',(0,0),(-1,-1),10),
            ('BACKGROUND',(0,0),(-1,-1),HEADER_BG),
            ('BOX',(0,0),(-1,-1),1,BORDER_COLOR),
        ]))
        summary_block.append(t_sum)
    summary_block.append(Spacer(1, 0.4 * inch))

    # ── FOOTER & SIGNATURE ────────────────────────────────────────────────────
    summary_block.append(HRFlowable(width="100%", thickness=0.8, color=NAVY, spaceAfter=8))
    footer = [
        [Paragraph(f"<b>Sonologist's Name &amp; Signature:</b><br/><b>{data.get('doctor_name','DR MAHESH SHETA')}</b>", st['bold10']),
         Paragraph(f"<b>Registration No.:</b> {data.get('reg_no','G-10577')}<br/><b>FMF Certified ID:</b> {data.get('fmf_id','131606')}", st['bold10'])],
    ]
    t_footer = Table(footer, colWidths=[4.2*inch, 3.0*inch])
    t_footer.setStyle(TableStyle([
        ('VALIGN',(0,0),(-1,-1),'TOP'),
        ('BOTTOMPADDING',(0,0),(-1,-1),2),
    ]))
    summary_block.append(t_footer)
    
    # Use KeepTogether so signature never breaks alone onto an empty page
    story.append(KeepTogether(summary_block))

    doc.build(story)


# ── Quick self-test ────────────────────────────────────────────────────────────
if __name__ == '__main__':
    test_data = {
        'patient_name': 'SAYTI BOSH', 'patient_id': '124523-C3AA',
        'referring_doctor': 'MAHESH SHETA', 'exam_date': '16/07/2026',
        'ga_lmp': '22 weeks 4 days', 'edd_lmp': '15/11/2026',
        'ga_scan': '22 weeks 6 days', 'edd_scan': '13/11/2026',
        'fetal_number': 'SINGLE', 'cardiac_activity': 'SEEN',
        'presentation': 'CEPHALIC', 'placenta': 'POST WALL',
        'liquor': 'NORMAL', 'afi': '14.2 cm',
        'biometry': [
            {'param':'BPD','meas':'54.9 MM','perc':'50.1%'},
            {'param':'HC','meas':'203.8 MM','perc':'34.1%'},
            {'param':'AC','meas':'181.1 MM','perc':'54.8%'},
            {'param':'FL','meas':'40.5 MM','perc':'56.4%'},
            {'param':'HL','meas':'35.5 MM','perc':''},
            {'param':'EFW','meas':'550 g','perc':'47.6%'},
        ],
        'anatomy': {
            'Falx seen': 'normal', 'Skull Bones normal': 'normal', 'Cavum Septum Pellucidum normal': 'normal',
            'Corpus Callosum seen': 'normal', 'Choroid Plexus normal': 'normal', 'Cerebellum/Vermis seen': 'normal',
            'Orbits normal': 'normal', 'Nose normal': 'normal', 'Jaw normal': 'normal',
            'Lips intact': 'normal', 'Nasal Bone seen': 'normal', 'Profile normal': 'normal',
            'Right lung normal': 'normal', 'Left lung normal': 'normal', 'Diaphragm normal': 'normal',
            'FHM seen': 'normal', 'Position leftside': 'normal', 'Axis normal': 'normal',
            '4 Chambers normal': 'normal', 'Intraventricular Septum normal': 'normal',
            'Mitral Valve normal': 'normal', 'Tricuspid Valve normal': 'normal', 'Regurgitation no': 'normal',
            'Stomach/Situs normal': 'normal', 'Kidney (Left) seen': 'normal', 'Kidney (Right) seen': 'not_seen',
            'Bladder seen': 'normal', 'Abdominal Wall normal': 'abnormal',
            'Ossification Centres seen/normal': 'normal', 'Skin Line intact': 'normal',
            '12 Long Bones seen': 'normal', 'Hands/Fingers seen': 'normal', 'Feet/Toes seen': 'normal',
            'Cord Insertion normal': 'normal', '3 Vessel Cord seen': 'normal',
        },
        'custom_measures': {'lv':'5.6','nt':'4.5','cm':'5.2','fhr':'156'},
        'placenta_dist': '1.88', 'myometrial_interface': 'yes',
        'cervix_length': '2.84', 'cervix_closed': True,
        'doppler': {'lt':'1.00','rt':'0.87','mean':'0.935'},
        'summary': 'Single live intrauterine pregnancy in cephalic presentation. Fetal biometry corresponds to gestational age. Abdominal wall hernia noted (abnormal). Right kidney obscured by acoustic shadow (not seen).',
        'doctor_name': 'DR MAHESH SHETA', 'reg_no': 'G-10577', 'fmf_id': '131606',
    }
    generate_pdf(test_data, 'test_report_v3.pdf')
    print('test_report_v3.pdf generated successfully!')
