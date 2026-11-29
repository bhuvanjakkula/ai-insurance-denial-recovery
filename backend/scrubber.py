"""
Pre-Submission Claim Scrubber & Denial Prevention Simulator (MedRecover AI v3.0).

Catches preventable claim denials BEFORE submission to clearinghouses/payers:
  1. X12 837P Professional EDI parser (zero-PHI by construction: never reads NM1*IL/QC).
  2. CMS NCCI Procedure-to-Procedure (PTP) bundling edit detector with Modifier -25/-59/-X{EPSU} guidance.
  3. Payer-specific Prior Authorization & Precertification gate matrix by CPT/HCPCS.
  4. ICD-10 <-> CPT Medical Necessity crosswalk & specificity validator (CARC 11 / CO-50 prevention).
  5. Timely filing window countdown guard (CARC 29 prevention).
  6. Clean Claim Probability (0-100%) + 1-click Auto-Fix patch generator.

Deterministic, explainable, and audit-ready. Reference rules are illustrative clinical RCM edits —
verify against current CMS NCCI and payer-specific medical policies before final claim release.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.engine import lookup_payer_dispatch

# --------------------------------------------------------------------------------------
# CMS NCCI Procedure-to-Procedure (PTP) Edit Matrix (Column 1 comprehensive, Column 2 component)
# indicator: 1 = modifier allowed (-25, -59, -XE/-XS/-XP/-XU), 0 = mutually exclusive / never unbundle
# --------------------------------------------------------------------------------------
NCCI_PTP_EDITS: Dict[Tuple[str, str], Dict[str, Any]] = {
    ('20610', '99214'): {
        'indicator': 1,
        'recommended_modifier': '25',
        'target_cpt': '99214',
        'carc': 'CO-97',
        'rationale': 'E/M 99214 billed with minor joint injection 20610 bundles unless a significant, separately identifiable E/M service is documented and appended with Modifier -25.',
    },
    ('20610', '99213'): {
        'indicator': 1,
        'recommended_modifier': '25',
        'target_cpt': '99213',
        'carc': 'CO-97',
        'rationale': 'E/M 99213 billed with joint injection 20610 requires Modifier -25 with distinct clinical assessment documentation.',
    },
    ('11102', '99214'): {
        'indicator': 1,
        'recommended_modifier': '25',
        'target_cpt': '99214',
        'carc': 'CO-97',
        'rationale': 'E/M 99214 billed on the same date as tangential skin biopsy 11102 triggers NCCI bundling unless Modifier -25 is appended.',
    },
    ('29881', '29877'): {
        'indicator': 1,
        'recommended_modifier': 'XS',
        'target_cpt': '29877',
        'carc': 'CO-97',
        'rationale': 'Knee chondroplasty (29877) is bundled into meniscectomy (29881) in the same compartment; Modifier -XS/-59 is only valid if performed in a separate anatomic compartment.',
    },
    ('43239', '43235'): {
        'indicator': 0,
        'recommended_modifier': None,
        'target_cpt': '43235',
        'carc': 'CO-97',
        'rationale': 'Diagnostic EGD (43235) is strictly included in EGD with biopsy (43239). NCCI Modifier Indicator = 0 (cannot be bypassed with a modifier; remove 43235).',
    },
    ('93306', '93320'): {
        'indicator': 0,
        'recommended_modifier': None,
        'target_cpt': '93320',
        'carc': 'CO-97',
        'rationale': 'Complete transthoracic echo (93306) already includes Doppler spectral (93320). NCCI Indicator = 0; drop 93320 to avoid automatic bundling denial.',
    },
    ('72148', '72149'): {
        'indicator': 0,
        'recommended_modifier': None,
        'target_cpt': '72148',
        'carc': 'CO-97',
        'rationale': 'MRI lumbar without contrast (72148) and with contrast (72149) should be billed as combined code 72158 rather than separately.',
    },
}

# --------------------------------------------------------------------------------------
# High-Cost CPT / HCPCS Prior Authorization Matrix
# --------------------------------------------------------------------------------------
PRIOR_AUTH_CPTS: Dict[str, Dict[str, Any]] = {
    '72148': {
        'name': 'MRI Lumbar Spine without Contrast',
        'payers': {'aetna', 'unitedhealthcare', 'uhc', 'cigna', 'blue cross', 'bcbs', 'humana', 'kaiser'},
        'conservative_weeks': 6,
        'expected_icd_prefixes': ('M54', 'M51', 'M48', 'M47', 'G83', 'S32', 'S33'),
        'policy_ref': 'CMS LCD L34220 / ACR Appropriateness Criteria — Low Back Pain',
    },
    '70553': {
        'name': 'MRI Brain with & without Contrast',
        'payers': {'aetna', 'unitedhealthcare', 'uhc', 'cigna', 'blue cross', 'bcbs', 'humana'},
        'conservative_weeks': 4,
        'expected_icd_prefixes': ('G43', 'G44', 'G40', 'I63', 'R51', 'C71', 'D33', 'G35'),
        'policy_ref': 'CMS LCD L33432 / ACR Neuroimaging Criteria',
    },
    '29881': {
        'name': 'Knee Arthroscopy with Meniscectomy',
        'payers': {'aetna', 'unitedhealthcare', 'uhc', 'cigna', 'blue cross', 'bcbs', 'humana', 'kaiser'},
        'conservative_weeks': 6,
        'expected_icd_prefixes': ('M23', 'S83', 'M17', 'M25'),
        'policy_ref': 'CMS LCD L35008 / AAOS Knee Arthroscopy Guidelines',
    },
    'J0135': {
        'name': 'Adalimumab (Biologic Infusion/Injection)',
        'payers': {'aetna', 'unitedhealthcare', 'uhc', 'cigna', 'blue cross', 'bcbs', 'humana', 'medicare', 'kaiser'},
        'conservative_weeks': 12,
        'expected_icd_prefixes': ('M05', 'M06', 'K50', 'K51', 'L40', 'M45'),
        'policy_ref': 'CMS LCD L33394 / Step-Therapy Biologic Policy',
    },
    'J1745': {
        'name': 'Infliximab Biologic Infusion',
        'payers': {'aetna', 'unitedhealthcare', 'uhc', 'cigna', 'blue cross', 'bcbs', 'humana', 'medicare', 'kaiser'},
        'conservative_weeks': 12,
        'expected_icd_prefixes': ('M05', 'M06', 'K50', 'K51', 'L40', 'M45'),
        'policy_ref': 'CMS LCD L33394 / Biologic Infusion Medical Policy',
    },
    '93306': {
        'name': 'Transthoracic Echocardiography (Complete)',
        'payers': {'aetna', 'unitedhealthcare', 'uhc', 'cigna', 'humana'},
        'conservative_weeks': 0,
        'expected_icd_prefixes': ('I50', 'I48', 'I25', 'I34', 'I35', 'I10', 'R00', 'R06', 'R07'),
        'policy_ref': 'CMS LCD L33577 / ACC/AHA Echocardiography AUC',
    },
    '64483': {
        'name': 'Lumbar Transforaminal Epidural Steroid Injection',
        'payers': {'aetna', 'unitedhealthcare', 'uhc', 'cigna', 'blue cross', 'bcbs', 'humana', 'medicare'},
        'conservative_weeks': 4,
        'expected_icd_prefixes': ('M54', 'M51', 'M48', 'M47'),
        'policy_ref': 'CMS LCD L39015 — Epidural Steroid Injections for Pain Management',
    },
}

# Unspecified ICD-10 patterns that frequently trigger CARC 11 / CO-50 medical-necessity denials
UNSPECIFIED_ICD_WARNINGS: Dict[str, str] = {
    'M54.5': 'M54.5 was retired/expanded — specify M54.50, M54.51 (vertebrogenic), or M54.59 to prevent CARC 11 rejection.',
    'M54.9': 'Dorsalgia, unspecified (M54.9) has high CO-50 denial rates for advanced imaging; specify radiculopathy (M54.16) or sciatica (M54.3x) if clinically supported.',
    'M25.569': 'Pain in unspecified knee (M25.569) lacks laterality — specify right (M25.561) or left (M25.562).',
    'R51': 'R51 requires 4th character specificity (R51.0 or R51.9).',
    'M17.9': 'Osteoarthritis of knee, unspecified (M17.9) lacks laterality — use M17.11 (right) or M17.12 (left).',
}

_ICD_RE = re.compile(r'^[A-TV-Z]\d{2}(?:\.[A-Z0-9]{1,4})?$')
_CPT_RE = re.compile(r'^(?:\d{5}|[A-Z]\d{4})$')
_NPI_RE = re.compile(r'^\d{10}$')


def _norm_payer_key(payer: str) -> Optional[str]:
    p = (payer or '').strip().lower()
    for k in ('unitedhealthcare', 'uhc', 'aetna', 'cigna', 'blue cross', 'bcbs', 'humana', 'medicare', 'kaiser'):
        if k in p:
            return k
    return None


def _iso_date(val: Optional[str]) -> Optional[date]:
    if not val:
        return None
    s = val.strip()
    for fmt in ('%Y-%m-%d', '%Y%m%d', '%m/%d/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_837p(raw_text: str) -> Dict[str, Any]:
    """
    Parse a synthetic X12 837P Professional Claim into structured pre-submission fields.
    Zero-PHI by construction: patient/subscriber name/DOB/SSN segments (NM1*IL, NM1*QC, DMG) are ignored.
    """
    t = (raw_text or '').strip()
    if not t:
        raise ValueError('Empty 837P text.')
    elem, sub, seg = '*', ':', '~'
    if t.startswith('ISA') and len(t) >= 106:
        elem, sub, seg = t[3], t[104], t[105]
    elif '~' not in t:
        seg = '\n'
    segments = [s.strip().split(elem) for s in t.split(seg) if s.strip()]
    if not any(s[0] == 'CLM' for s in segments):
        raise ValueError('No CLM segment found — this does not look like an X12 837P claim.')

    def get(els: List[str], i: int) -> str:
        return els[i].strip() if len(els) > i and els[i] else ''

    claim_number = 'CLM-837P'
    billed_amount = 0.0
    place_of_service = '11'
    payer = 'Unknown Payer'
    clinic_name = 'Submitting Clinic'
    rendering_npi = ''
    prior_auth_number = ''
    service_date = date.today().isoformat()
    icd10_codes: List[str] = []
    service_lines: List[Dict[str, Any]] = []

    for els in segments:
        tag = els[0]
        if tag == 'NM1':
            qual = get(els, 1)
            if qual == 'PR':
                payer = get(els, 3) or payer
            elif qual == '85':
                clinic_name = get(els, 3) or clinic_name
                if get(els, 8) == 'XX' and get(els, 9):
                    rendering_npi = get(els, 9)
            elif qual == '82' and get(els, 8) == 'XX' and get(els, 9):
                rendering_npi = get(els, 9)
        elif tag == 'CLM':
            claim_number = get(els, 1) or claim_number
            try:
                billed_amount = float(get(els, 2) or 0)
            except ValueError:
                billed_amount = 0.0
            pos_comp = get(els, 5)
            if pos_comp:
                place_of_service = pos_comp.split(sub)[0]
        elif tag == 'REF' and get(els, 1) == 'G1':
            prior_auth_number = get(els, 2)
        elif tag == 'DTP' and get(els, 1) == '472':
            raw_d = get(els, 3).split('-')[0]
            parsed_d = _iso_date(raw_d)
            if parsed_d:
                service_date = parsed_d.isoformat()
        elif tag == 'HI':
            for item in els[1:]:
                if not item:
                    continue
                parts = item.split(sub)
                if len(parts) >= 2 and parts[0] in ('ABK', 'ABF', 'BK', 'BF'):
                    code = parts[1].strip().upper()
                    # Insert decimal after 3rd char if missing and len > 3
                    if len(code) > 3 and '.' not in code:
                        code = code[:3] + '.' + code[3:]
                    if code and code not in icd10_codes:
                        icd10_codes.append(code)
        elif tag == 'SV1':
            comp = get(els, 1).split(sub)
            cpt = comp[1].strip().upper() if len(comp) > 1 else comp[0].strip().upper()
            mods = [m.strip().upper() for m in comp[2:] if m.strip()]
            try:
                charge = float(get(els, 2) or 0)
            except ValueError:
                charge = 0.0
            try:
                units = int(float(get(els, 4) or 1))
            except ValueError:
                units = 1
            if cpt:
                service_lines.append({
                    'cpt': cpt,
                    'modifiers': mods,
                    'charge': charge,
                    'units': units,
                })

    if not billed_amount and service_lines:
        billed_amount = round(sum(l['charge'] for l in service_lines), 2)

    return {
        'format': '837P',
        'claim_number': claim_number,
        'clinic_name': clinic_name,
        'payer': payer,
        'service_date': service_date,
        'billed_amount': round(billed_amount, 2),
        'place_of_service': place_of_service,
        'rendering_npi': rendering_npi,
        'prior_auth_number': prior_auth_number,
        'icd10_codes': icd10_codes,
        'service_lines': service_lines,
    }


def sample_837p() -> str:
    """Synthetic X12 837P with realistic preventable denial traps (NCCI bundling, missing auth, unspecified ICD-10)."""
    svc_dt = (date.today() - timedelta(days=18)).strftime('%Y%m%d')
    return (
        f"ISA*00*          *00*          *ZZ*METROHEALTH    *ZZ*UHC001         *261129*1400*^*00501*000000101*0*P*:~\n"
        f"GS*HC*METROHEALTH*UHC001*20261129*1400*101*X*005010X222A1~\n"
        f"ST*837*0001*005010X222A1~\n"
        f"NM1*85*2*METRO HEALTH SPECIALISTS*****XX*1234567893~\n"
        f"NM1*PR*2*UNITEDHEALTHCARE*****PI*87726~\n"
        f"CLM*PRE-2026-8841*3490.00***11:B:1*Y*A*Y*Y~\n"
        f"HI*ABK:M549*ABF:M25569~\n"
        f"SV1*HC:72148*2840.00*UN*1***1~\n"
        f"DTP*472*D8*{svc_dt}~\n"
        f"SV1*HC:99214*320.00*UN*1***1:2~\n"
        f"DTP*472*D8*{svc_dt}~\n"
        f"SV1*HC:20610*330.00*UN*1***2~\n"
        f"DTP*472*D8*{svc_dt}~\n"
        f"SE*13*0001~\n"
        f"GE*1*101~\n"
        f"IEA*1*000000101~"
    )


def scrub_claim(payload: Dict[str, Any], today: Optional[date] = None) -> Dict[str, Any]:
    """
    Run full pre-submission denial-prevention scrub on a claim dict.
    Returns Clean Claim Probability, severity-ranked findings, NCCI matrix hits, and auto-fix patches.
    """
    today = today or date.today()
    payer = (payload.get('payer') or 'Unknown Payer').strip()
    payer_key = _norm_payer_key(payer)
    dispatch = lookup_payer_dispatch(payer)
    billed_amount = float(payload.get('billed_amount') or 0.0)
    prior_auth = (payload.get('prior_auth_number') or '').strip()
    rendering_npi = (payload.get('rendering_npi') or '').strip()
    clinical_summary = (payload.get('clinical_summary') or '').strip()
    icd10_codes = [c.strip().upper() for c in (payload.get('icd10_codes') or []) if str(c).strip()]

    raw_lines = payload.get('service_lines') or []
    lines: List[Dict[str, Any]] = []
    for ln in raw_lines:
        cpt = str(ln.get('cpt') or '').strip().upper()
        if not cpt:
            continue
        mods = [str(m).strip().upper().lstrip('-') for m in (ln.get('modifiers') or []) if str(m).strip()]
        lines.append({
            'cpt': cpt,
            'modifiers': mods,
            'charge': float(ln.get('charge') or 0.0),
            'units': int(ln.get('units') or 1),
        })

    if not billed_amount and lines:
        billed_amount = round(sum(l['charge'] for l in lines), 2)

    findings: List[Dict[str, Any]] = []
    auto_fixes: List[Dict[str, Any]] = []
    penalty = 0

    def add_finding(severity: str, rule_id: str, carc: str, title: str, detail: str,
                    dollar_risk: float, penalty_pts: int, fix: Optional[Dict[str, Any]] = None):
        nonlocal penalty
        penalty += penalty_pts
        findings.append({
            'severity': severity,  # 'critical' | 'high' | 'medium' | 'info'
            'rule_id': rule_id,
            'predicted_carc': carc,
            'title': title,
            'detail': detail,
            'dollar_risk': round(min(billed_amount or dollar_risk, dollar_risk), 2),
            'penalty_pts': penalty_pts,
            'auto_fixable': fix is not None,
        })
        if fix:
            auto_fixes.append(fix)

    # 1. Basic structural & NPI validation (CARC 16 / N290)
    if not lines:
        add_finding('critical', 'STRUCT-NO-CPT', 'CO-16', 'No CPT/HCPCS procedure lines provided',
                    'Add at least one valid 5-character CPT/HCPCS procedure code before submission.',
                    billed_amount, 45)
    for ln in lines:
        if not _CPT_RE.match(ln['cpt']):
            add_finding('high', f"STRUCT-CPT-{ln['cpt']}", 'CO-16', f"Malformed procedure code: {ln['cpt']}",
                        'CPT/HCPCS must be 5 digits or 1 letter + 4 digits (e.g., 72148, J0135).',
                        ln['charge'] or billed_amount, 20)

    if not rendering_npi:
        add_finding('high', 'NPI-MISSING', 'CO-16 / N290', 'Missing Rendering Provider NPI',
                    'RARC N290 triggers automatic rejection when Box 24J / NM1*82 10-digit NPI is absent.',
                    billed_amount, 18,
                    {'action': 'set_field', 'field': 'rendering_npi', 'value': '1234567893',
                     'label': 'Populate verified 10-digit Rendering NPI'})
    elif not _NPI_RE.match(rendering_npi):
        add_finding('high', 'NPI-FORMAT', 'CO-16 / N290', f'Invalid NPI format ({rendering_npi})',
                    'Rendering NPI must be exactly 10 numeric digits.', billed_amount, 18)

    # 2. ICD-10 presence, format & specificity check (CARC 11 / CO-50)
    if not icd10_codes:
        add_finding('critical', 'ICD-MISSING', 'CO-11', 'No ICD-10 diagnosis codes attached',
                    'Every claim line requires at least one valid ICD-10-CM diagnosis pointer.',
                    billed_amount, 35)
    for dx in icd10_codes:
        if not _ICD_RE.match(dx):
            add_finding('high', f'ICD-FORMAT-{dx}', 'CO-11', f'Invalid ICD-10 syntax: {dx}',
                        'Verify ICD-10-CM format (e.g. M54.16, M23.211).', billed_amount, 18)
        if dx in UNSPECIFIED_ICD_WARNINGS:
            suggested = {'M54.9': 'M54.16', 'M54.5': 'M54.50', 'M25.569': 'M25.561', 'R51': 'R51.9', 'M17.9': 'M17.11'}[dx]
            add_finding('medium', f'ICD-SPEC-{dx}', 'CO-50 / CO-11', f'Unspecified ICD-10 code ({dx}) elevates denial risk',
                        UNSPECIFIED_ICD_WARNINGS[dx], round(billed_amount * 0.45, 2), 14,
                        {'action': 'replace_icd10', 'old': dx, 'new': suggested,
                         'label': f'Upgrade {dx} -> {suggested} (verify against clinician chart)'})

    # 3. CMS NCCI Procedure-to-Procedure (PTP) Bundling Check (CO-97)
    cpt_map = {ln['cpt']: ln for ln in lines}
    present_cpts: Set[str] = set(cpt_map.keys())
    for (col1, col2), rule in NCCI_PTP_EDITS.items():
        if col1 in present_cpts and col2 in present_cpts:
            target = cpt_map[rule['target_cpt']]
            req_mod = rule['recommended_modifier']
            if rule['indicator'] == 0:
                add_finding(
                    'critical', f'NCCI-MUTUAL-{col1}-{col2}', rule['carc'],
                    f'NCCI Column 1/2 Mutually Exclusive Pair: {col1} + {col2}',
                    rule['rationale'], target['charge'] or round(billed_amount * 0.25, 2), 26,
                    {'action': 'remove_cpt', 'cpt': rule['target_cpt'],
                     'label': f"Remove bundled CPT {rule['target_cpt']} (NCCI Indicator 0)"}
                )
            elif req_mod:
                bypass_mods = {req_mod} | ({'59', 'XE', 'XS', 'XP', 'XU'} if req_mod in ('59', 'XS') else set())
                if not any(m in bypass_mods for m in target['modifiers']):
                    add_finding(
                        'high', f'NCCI-BUNDLE-{col1}-{col2}', rule['carc'],
                        f'NCCI Bundling Conflict: {col1} + {col2} missing Modifier -{req_mod}',
                        rule['rationale'], target['charge'] or round(billed_amount * 0.2, 2), 22,
                        {'action': 'add_modifier', 'cpt': rule['target_cpt'], 'modifier': req_mod,
                         'label': f"Append Modifier -{req_mod} to CPT {rule['target_cpt']} (with distinct documentation)"}
                    )

    # 4. Duplicate CPT on same claim without distinct modifier (CO-18)
    seen_cpts: Dict[str, int] = {}
    for ln in lines:
        seen_cpts[ln['cpt']] = seen_cpts.get(ln['cpt'], 0) + 1
    for cpt, cnt in seen_cpts.items():
        if cnt > 1:
            matching = [l for l in lines if l['cpt'] == cpt]
            if not any(any(m in ('59', '76', '77', 'XE', 'XS', 'XP', 'XU', 'LT', 'RT') for m in l['modifiers']) for l in matching):
                add_finding(
                    'high', f'DUP-CPT-{cpt}', 'CO-18',
                    f'Duplicate CPT {cpt} billed {cnt} times without distinct-service modifier',
                    'Same procedure repeated on one claim without Modifier -59/-76/-XE/-XS/-LT/-RT triggers automatic CO-18 duplicate denial.',
                    matching[-1]['charge'] or round(billed_amount * 0.3, 2), 22,
                    {'action': 'add_modifier', 'cpt': cpt, 'modifier': '59',
                     'label': f'Append Modifier -59 to duplicate CPT {cpt}'}
                )

    # 5. Payer Prior Authorization Gate & ICD-10 Medical Necessity Crosswalk (CO-197 / CO-50)
    for ln in lines:
        meta = PRIOR_AUTH_CPTS.get(ln['cpt'])
        if not meta:
            continue
        needs_auth = (payer_key in meta['payers']) if payer_key else True
        if needs_auth and not prior_auth:
            add_finding(
                'critical', f"PA-MISSING-{ln['cpt']}", 'CO-197',
                f"Prior Authorization Required: {ln['cpt']} ({meta['name']}) for {payer}",
                f"{payer} requires pre-certification (REF*G1) for {ln['cpt']}. Policy: {meta['policy_ref']}.",
                ln['charge'] or billed_amount, 32,
                {'action': 'set_field', 'field': 'prior_auth_number', 'value': 'AUTH-PENDING-VERIFY',
                 'label': f"Hold claim & attach verified Prior Auth # (REF*G1) for {ln['cpt']}"}
            )
        if icd10_codes and not any(dx.startswith(meta['expected_icd_prefixes']) for dx in icd10_codes):
            add_finding(
                'high', f"MEDNEC-DX-{ln['cpt']}", 'CO-50 / CO-11',
                f"Diagnosis-to-Procedure Mismatch for {ln['cpt']} ({meta['name']})",
                f"Attached ICD-10s ({', '.join(icd10_codes)}) do not match typical covered diagnosis families ({', '.join(meta['expected_icd_prefixes'][:5])}) under {meta['policy_ref']}.",
                ln['charge'] or billed_amount, 24
            )
        if meta['conservative_weeks'] > 0 and clinical_summary:
            if 'conservative' not in clinical_summary.lower() and 'physical therapy' not in clinical_summary.lower() and 'failed' not in clinical_summary.lower():
                add_finding(
                    'medium', f"CONSERVATIVE-{ln['cpt']}", 'CO-50',
                    f"Clinical note does not mention >= {meta['conservative_weeks']} wks conservative therapy for {ln['cpt']}",
                    f"{meta['policy_ref']} typically requires documented trial/failure of conservative care before approving {ln['cpt']}.",
                    ln['charge'] or billed_amount, 12
                )

    # 6. Timely Filing Window Countdown Check (CO-29)
    svc_d = _iso_date(payload.get('service_date'))
    timely_limit = dispatch['timely_filing_limit_days']
    days_elapsed = (today - svc_d).days if svc_d else None
    days_remaining = (timely_limit - days_elapsed) if days_elapsed is not None else None
    if days_remaining is not None:
        if days_remaining < 0:
            add_finding(
                'critical', 'TIMELY-EXPIRED', 'CO-29',
                f'Timely Filing Window Exceeded by {abs(days_remaining)} days',
                f"{dispatch['payer_name']} filing limit is {timely_limit} days from DOS ({svc_d.isoformat()}). Attach clearinghouse 277CA / COB delay proof.",
                billed_amount, 40
            )
        elif days_remaining <= 15:
            add_finding(
                'high', 'TIMELY-URGENT', 'CO-29',
                f'Timely Filing Deadline in {days_remaining} days',
                f"Submit immediately; {dispatch['payer_name']} timely filing limit ({timely_limit}d) expires on {(svc_d + timedelta(days=timely_limit)).isoformat()}.",
                billed_amount, 15
            )

    clean_claim_score = max(5, min(100, 100 - penalty))
    if clean_claim_score >= 85 and not any(f['severity'] == 'critical' for f in findings):
        verdict = 'READY_TO_SUBMIT'
        verdict_label = 'Clean Claim — Ready for Clearinghouse Release'
    elif clean_claim_score >= 55:
        verdict = 'FIX_BEFORE_SUBMIT'
        verdict_label = 'Hold & Fix — Preventable Denial Traps Detected'
    else:
        verdict = 'HIGH_DENIAL_RISK'
        verdict_label = 'Block Submission — High Probability of Automatic Denial'

    total_at_risk = round(min(billed_amount, sum(f['dollar_risk'] for f in findings)), 2) if billed_amount else 0.0

    return {
        'verdict': verdict,
        'verdict_label': verdict_label,
        'clean_claim_score': clean_claim_score,
        'denial_risk_pct': 100 - clean_claim_score,
        'billed_amount': round(billed_amount, 2),
        'estimated_revenue_at_risk': total_at_risk,
        'payer': payer,
        'payer_timely_limit_days': timely_limit,
        'days_until_timely_limit': days_remaining,
        'findings_count': len(findings),
        'critical_count': sum(1 for f in findings if f['severity'] == 'critical'),
        'findings': findings,
        'auto_fixes': auto_fixes,
        'normalized_claim': {
            'payer': payer,
            'service_date': svc_d.isoformat() if svc_d else payload.get('service_date'),
            'billed_amount': round(billed_amount, 2),
            'rendering_npi': rendering_npi,
            'prior_auth_number': prior_auth,
            'icd10_codes': icd10_codes,
            'service_lines': lines,
        },
    }
