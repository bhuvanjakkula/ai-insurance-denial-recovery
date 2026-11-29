"""
Payer Medical Policy Knowledge Graph, Statutory Prompt-Pay Calculator &
Peer-to-Peer (P2P) Clinical Briefing Engine (MedRecover AI v3.0).

Maps denied claims to structured CMS LCD/NCD & commercial payer medical policies,
calculates accrued statutory prompt-pay penalty interest, constructs multi-level
regulatory escalation ladders, and generates structured 5-minute Peer-to-Peer
physician-to-medical-director call scripts grounded in Evidence Radar findings.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from backend.engine import lookup_payer_dispatch

# --------------------------------------------------------------------------------------
# Structured Payer & CMS Medical Policy Knowledge Graph
# --------------------------------------------------------------------------------------
POLICY_GRAPH: List[Dict[str, Any]] = [
    {
        'policy_id': 'CMS-LCD-L34220',
        'title': 'Magnetic Resonance Imaging (MRI) of the Lumbar Spine',
        'authority': 'CMS Medicare LCD L34220 / ACR Appropriateness Criteria',
        'categories': ['Medical necessity'],
        'keywords': ['mri', 'lumbar', 'spine', 'back', 'radiculopathy', 'sciatica', '72148'],
        'commercial_equivalents': {
            'aetna': 'Aetna CPB 0236 — Magnetic Resonance Imaging (MRI) of the Spine',
            'unitedhealthcare': 'UHC Radiology Clinical Guideline — Spine Imaging (SP-1.1)',
            'uhc': 'UHC Radiology Clinical Guideline — Spine Imaging (SP-1.1)',
            'cigna': 'Cigna Medical Coverage Policy — Spine MRI (CMM-608)',
            'blue cross': 'BCBS Medical Policy — Advanced Spine Imaging',
            'bcbs': 'BCBS Medical Policy — Advanced Spine Imaging',
        },
        'required_criteria': [
            'Failure of >= 6 weeks of documented clinician-directed conservative therapy (PT, NSAIDs, home exercise), OR presence of neurological red flags.',
            'Objective neurological examination findings (motor deficit, dermatomal sensory loss, positive SLR, reflex asymmetry).',
            'Clear documentation of how MRI results will directly alter surgical or interventional management.',
        ],
        'top_objections': [
            {
                'objection': 'Conservative therapy duration is under 6 weeks or lacks dates/response.',
                'rebuttal': 'Cite exact start/end dates of physical therapy and pharmacologic trials, or invoke red-flag exception (progressive motor deficit / cauda equina screening).',
            },
            {
                'objection': 'No objective exam findings to corroborate subjective pain.',
                'rebuttal': 'Point directly to reproducible exam findings (e.g., positive straight-leg raise, 4/5 strength grade, diminished reflex) and functional ADL limitation.',
            },
            {
                'objection': 'Imaging will not change clinical management.',
                'rebuttal': 'Confirm patient is an active candidate for targeted epidural injection or surgical decompression contingent on anatomic localization.',
            },
        ],
    },
    {
        'policy_id': 'CMS-LCD-L35008',
        'title': 'Arthroscopy of the Knee — Meniscectomy & Internal Derangement',
        'authority': 'CMS LCD L35008 / AAOS Clinical Practice Guideline',
        'categories': ['Medical necessity', 'Authorization missing'],
        'keywords': ['knee', 'arthroscopy', 'meniscus', 'meniscectomy', '29881', 'joint'],
        'commercial_equivalents': {
            'unitedhealthcare': 'UHC Clinical Policy — Knee Arthroscopy & Meniscal Repair',
            'uhc': 'UHC Clinical Policy — Knee Arthroscopy & Meniscal Repair',
            'aetna': 'Aetna CPB 0661 — Knee Arthroscopy',
            'cigna': 'Cigna Medical Coverage Policy 0134 — Knee Surgery',
        },
        'required_criteria': [
            'Mechanical symptoms (locking, catching, acute instability) or MRI-confirmed meniscal tear.',
            'Failure of conservative management (PT, NSAIDs, activity modification) unless acute locked knee / emergent presentation.',
            'For CO-197: documented emergent/urgent clinical necessity justifying retrospective authorization exception.',
        ],
        'top_objections': [
            {
                'objection': 'Prior authorization was not obtained prior to arthroscopy.',
                'rebuttal': 'Invoke urgent/emergent clinical exception (acute mechanical locking / neurovascular risk) and submit timestamped pre-op authorization attempt log.',
            },
            {
                'objection': 'Degenerative meniscal tear does not meet surgical threshold.',
                'rebuttal': 'Highlight discrete mechanical locking/catching symptoms and failure of structured physical therapy with radiographic exclusion of end-stage OA.',
            },
        ],
    },
    {
        'policy_id': 'CMS-LCD-L33394',
        'title': 'Biologic Immunomodulator Infusions & Step-Therapy Criteria',
        'authority': 'CMS LCD L33394 / ACR & AGA Biologic Guidelines',
        'categories': ['Medical necessity', 'Non-covered charge'],
        'keywords': ['biologic', 'infusion', 'adalimumab', 'infliximab', 'j0135', 'j1745', 'rheumatoid', 'crohn'],
        'commercial_equivalents': {
            'unitedhealthcare': 'UHC Medical Benefit Drug Policy — Biologic Infusions',
            'uhc': 'UHC Medical Benefit Drug Policy — Biologic Infusions',
            'aetna': 'Aetna CPB 0655 — Targeted Immune Modulators',
            'cigna': 'Cigna Drug & Biologic Coverage Policy — Immunomodulators',
        },
        'required_criteria': [
            'Confirmed moderate-to-severe diagnosis with objective disease activity score or inflammatory biomarkers (CRP/ESR).',
            'Documented inadequate response, intolerance, or contraindication to first-line conventional DMARDs/step-therapy agents.',
            'Completed TB/Hepatitis B pre-infusion safety screening and specialist prescribing attestation.',
        ],
        'top_objections': [
            {
                'objection': 'Step-therapy prerequisite not satisfied.',
                'rebuttal': 'Present dates, dosing, and documented clinical failure or adverse event on conventional therapy (e.g., methotrexate/sulfasalazine) or cite state step-therapy override statute.',
            },
            {
                'objection': 'Site-of-care or dosing frequency exceeds policy.',
                'rebuttal': 'Cite peer-reviewed dose-escalation guidance and clinical stability risk if interrupted.',
            },
        ],
    },
    {
        'policy_id': 'CMS-NCCI-CH1',
        'title': 'NCCI Bundling & Distinct Procedural Service Modifiers (-25 / -59 / -X{EPSU})',
        'authority': 'CMS NCCI Policy Manual Chapter 1 §D & §E; AMA CPT Coding Guidelines',
        'categories': ['Bundled service', 'Duplicate claim', 'Coding error'],
        'keywords': ['bundled', '99214', 'injection', 'modifier', '59', '25', 'excision', 'bilateral', 'ncci'],
        'commercial_equivalents': {
            'medicare': 'CMS NCCI Policy Manual Ch. 1 — Modifier 25 & 59 Utilization',
            'humana': 'Humana Claims Payment Policy — Multiple & Distinct Procedures',
            'unitedhealthcare': 'UHC Reimbursement Policy — Evaluation & Management with Procedure',
        },
        'required_criteria': [
            'Clearly demarcated, separately identifiable E/M history, exam, and medical decision-making beyond the minor procedure pre/post-work (Modifier -25).',
            'Distinct anatomic site, separate lesion, or separate encounter explicitly documented in the operative note (Modifier -59 / -XS / -XE).',
            'NCCI PTP edit pair carries Modifier Indicator = 1 permitting appropriate unbundling.',
        ],
        'top_objections': [
            {
                'objection': 'E/M visit is inherent to the minor procedure performed on the same day.',
                'rebuttal': 'Demonstrate separate problem evaluation, independent MDM, and diagnostic workup distinct from the injection/procedure itself per CMS NCCI Ch. 1.',
            },
            {
                'objection': 'Duplicate charge for same CPT code.',
                'rebuttal': 'Cite operative report showing distinct anatomic sites (left vs. right / separate compartments) justifying Modifier -59/-XS.',
            },
        ],
    },
    {
        'policy_id': 'CMS-TF-42CFR424',
        'title': 'Timely Filing & Electronic Clearinghouse Proof of Submission',
        'authority': '42 C.F.R. § 424.44; State Prompt-Filing & Good-Cause Statutes',
        'categories': ['Timely filing'],
        'keywords': ['timely', 'filing', '277', '999', 'clearinghouse', 'expired', 'window'],
        'commercial_equivalents': {
            'blue cross': 'BCBS Provider Manual — Timely Filing & Proof of Timely Submission (POTS)',
            'cigna': 'Cigna Administrative Policy — Timely Filing Exception & 277CA Proof',
            'aetna': 'Aetna Provider Manual — Electronic Proof of Timely Filing',
        },
        'required_criteria': [
            'Clearinghouse EDI 277CA / 999 transmission acceptance log showing initial submission date inside the contractual window.',
            'Payer-assigned Claim Control Number (ICN/DCN) or COB primary-payer EOB proving secondary-payer delay.',
            'Contractual filing-limit arithmetic proving elapsed days <= payer window.',
        ],
        'top_objections': [
            {
                'objection': 'Resubmission date is outside the contractual filing window.',
                'rebuttal': 'Contractual timely filing is measured by the INITIAL clean submission date, verified by the attached 277CA clearinghouse acceptance receipt.',
            },
            {
                'objection': 'Internal practice billing log is not acceptable proof.',
                'rebuttal': 'Provide third-party clearinghouse EDI 277CA/999 timestamped acknowledgment with matching claim ID and billed amount.',
            },
        ],
    },
    {
        'policy_id': 'ERISA-2560-503',
        'title': 'General Commercial & Medicare Administrative Reconsideration Standards',
        'authority': 'ERISA 29 C.F.R. § 2560.503-1; HIPAA 45 C.F.R. Part 162; NAIC COB Model Reg.',
        'categories': ['Missing information', 'Missing documentation', 'Incorrect payer', 'Authorization missing', 'Other / needs review'],
        'keywords': [],
        'commercial_equivalents': {},
        'required_criteria': [
            'Complete, authenticated clinical record bearing rendering provider signature and 10-digit NPI.',
            'Exact cure of every cited CARC/RARC deficiency (e.g., operative note, auth ref #, COB primary EOB).',
            'Formal demand for the full administrative claim file and reviewer credentials under ERISA § 503 if upheld.',
        ],
        'top_objections': [
            {
                'objection': 'Required supporting documentation was not received with the original claim.',
                'rebuttal': 'Enclose the complete authenticated record indexed directly to the cited CARC/RARC and request immediate re-adjudication.',
            },
            {
                'objection': 'Coordination of benefits / eligibility mismatch.',
                'rebuttal': 'Provide verified EDI 271 eligibility trace and primary payer EOB establishing correct payer order.',
            },
        ],
    },
]

# Prompt-pay statutory APR & clean-claim window by payer archetype (illustrative US benchmarks)
PROMPT_PAY_BENCHMARKS: Dict[str, Dict[str, Any]] = {
    'medicare': {'clean_claim_days': 30, 'apr': 0.0475, 'statute': '42 U.S.C. § 1395u(c)(2) (Medicare Prompt Payment)'},
    'aetna': {'clean_claim_days': 30, 'apr': 0.12, 'statute': 'State Prompt Pay Statute (Commercial Electronic Clean Claim — 12% APR benchmark)'},
    'unitedhealthcare': {'clean_claim_days': 30, 'apr': 0.12, 'statute': 'State Prompt Pay Statute / ERISA § 503 Timeliness Rule (12% APR benchmark)'},
    'uhc': {'clean_claim_days': 30, 'apr': 0.12, 'statute': 'State Prompt Pay Statute / ERISA § 503 Timeliness Rule (12% APR benchmark)'},
    'cigna': {'clean_claim_days': 30, 'apr': 0.12, 'statute': 'State Prompt Pay Statute (Commercial Electronic Clean Claim — 12% APR benchmark)'},
    'blue cross': {'clean_claim_days': 30, 'apr': 0.12, 'statute': 'State Prompt Pay Statute (Commercial Electronic Clean Claim — 12% APR benchmark)'},
    'bcbs': {'clean_claim_days': 30, 'apr': 0.12, 'statute': 'State Prompt Pay Statute (Commercial Electronic Clean Claim — 12% APR benchmark)'},
    'humana': {'clean_claim_days': 30, 'apr': 0.10, 'statute': 'CMS Medicare Advantage / State Prompt Pay Benchmark (10% APR)'},
    'kaiser': {'clean_claim_days': 30, 'apr': 0.15, 'statute': 'CA Health & Safety Code § 1371.35 / State Prompt Pay Benchmark (15% APR)'},
}


def _payer_key(payer: str) -> Optional[str]:
    p = (payer or '').strip().lower()
    for k in ('medicare', 'unitedhealthcare', 'uhc', 'aetna', 'cigna', 'blue cross', 'bcbs', 'humana', 'kaiser'):
        if k in p:
            return k
    return None


def match_policy(claim: Dict[str, Any], category: str) -> Dict[str, Any]:
    """Match a claim to its highest-relevance CMS/Commercial medical policy node."""
    blob = f"{claim.get('notes', '')} {claim.get('denial_code', '')} {claim.get('payer', '')}".lower()
    pkey = _payer_key(claim.get('payer', ''))

    best = POLICY_GRAPH[-1]
    best_score = -1
    for node in POLICY_GRAPH:
        score = 0
        if category in node['categories']:
            score += 4
        for kw in node['keywords']:
            if kw in blob:
                score += 3
        if score > best_score:
            best_score = score
            best = node

    payer_specific = best['commercial_equivalents'].get(pkey) if pkey else None
    return {
        'policy_id': best['policy_id'],
        'title': best['title'],
        'authority': best['authority'],
        'payer_specific_policy': payer_specific or f"{claim.get('payer', 'Payer')} Provider Clinical Policy ({category})",
        'required_criteria': best['required_criteria'],
        'top_objections': best['top_objections'],
    }


def calculate_prompt_pay_interest(
    denied_amount: float,
    service_date: Optional[str],
    payer: str,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """Calculate illustrative statutory prompt-pay interest accrued past clean-claim adjudication window."""
    today = today or date.today()
    pkey = _payer_key(payer)
    cfg = PROMPT_PAY_BENCHMARKS.get(pkey or '', {
        'clean_claim_days': 30,
        'apr': 0.12,
        'statute': 'Standard State Prompt-Payment Benchmark (12% APR after 30 days)',
    })
    days_since_service = 0
    if service_date:
        try:
            d = datetime.strptime(service_date[:10], '%Y-%m-%d').date()
            days_since_service = max(0, (today - d).days)
        except ValueError:
            days_since_service = 0

    overdue_days = max(0, days_since_service - cfg['clean_claim_days'])
    accrued = round(float(denied_amount or 0) * cfg['apr'] * (overdue_days / 365.0), 2)
    return {
        'clean_claim_window_days': cfg['clean_claim_days'],
        'days_since_service': days_since_service,
        'overdue_days': overdue_days,
        'statutory_apr_pct': round(cfg['apr'] * 100, 2),
        'accrued_interest_usd': accrued,
        'total_claim_plus_interest_usd': round(float(denied_amount or 0) + accrued, 2),
        'statute_reference': cfg['statute'],
    }


def build_escalation_ladder(payer: str, category: str) -> List[Dict[str, Any]]:
    """Construct the statutory multi-tier appeal escalation ladder for the payer."""
    is_medicare = 'medicare' in (payer or '').lower() and 'advantage' not in (payer or '').lower()
    if is_medicare:
        return [
            {'level': 1, 'name': 'MAC Redetermination (Form CMS-20027)', 'window': '120 days from initial determination', 'turnaround': '60 days'},
            {'level': 2, 'name': 'QIC Reconsideration (Form CMS-20033)', 'window': '180 days from Level 1 decision', 'turnaround': '60 days'},
            {'level': 3, 'name': 'OMHA Administrative Law Judge (ALJ) Hearing', 'window': '60 days from QIC decision (min AIC threshold)', 'turnaround': '90 days'},
            {'level': 4, 'name': 'Medicare Appeals Council (MAC) Review', 'window': '60 days from ALJ decision', 'turnaround': '90 days'},
        ]
    return [
        {'level': 1, 'name': 'Formal Reconsideration & Clinical Review', 'window': '180 days (ERISA § 2560.503-1)', 'turnaround': '30–60 days'},
        {'level': 2, 'name': 'Physician Peer-to-Peer (P2P) Review', 'window': '5–14 calendar days from denial notice', 'turnaround': '24–72 hours'},
        {'level': 3, 'name': 'Senior Medical Director Level 2 Escalation + ERISA File Demand', 'window': '60 days from Level 1 uphold', 'turnaround': '30 days'},
        {'level': 4, 'name': 'External Independent Review Organization (IRO) / State DOI Complaint', 'window': '4 months from final internal denial', 'turnaround': '45 days (72h expedited)'},
    ]


def generate_p2p_brief(
    claim: Dict[str, Any],
    analysis: Dict[str, Any],
    radar: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Generate a complete Policy Intelligence & 5-Minute Physician Peer-to-Peer (P2P) Call Briefing.
    """
    category = analysis.get('category', 'Medical necessity')
    payer = claim.get('payer', 'Insurance Payer')
    policy = match_policy(claim, category)
    prompt_pay = calculate_prompt_pay_interest(
        float(claim.get('denied_amount') or 0),
        claim.get('service_date'),
        payer,
    )
    dispatch = lookup_payer_dispatch(payer)
    ladder = build_escalation_ladder(payer, category)

    met_items = [c['label'] for c in (radar.get('criteria', []) if radar else []) if c.get('status') == 'MET']
    gap_items = [g['label'] for g in (radar.get('gaps', []) if radar else [])]

    opening_hook = (
        f"Good morning, I am the attending physician reviewing Claim {claim.get('claim_number')} "
        f"(DOS {claim.get('service_date')}, ${float(claim.get('denied_amount') or 0):,.2f}) denied under "
        f"{claim.get('denial_code')} ({category}). Under {policy['payer_specific_policy']} and {policy['authority']}, "
        f"this service meets established clinical necessity criteria and warrants immediate overturn."
    )

    talking_points = [
        f"Clinical Summary: {claim.get('notes') or 'De-identified clinical presentation supporting standard-of-care intervention.'}",
        f"Policy Alignment ({policy['policy_id']}): {policy['required_criteria'][0]}",
    ]
    if met_items:
        talking_points.append(f"Verified Chart Evidence ({len(met_items)} criteria MET): " + '; '.join(met_items[:5]))
    if gap_items:
        talking_points.append(f"PREPARE BEFORE CALL — Open Documentation Gaps to Clarify Verbally: " + '; '.join(gap_items[:3]))

    closing_leverage = (
        f"If this denial is upheld, please state the reviewing physician's board specialty and license state for the record. "
        f"We will proceed immediately to Level 2 escalation with a formal ERISA 29 C.F.R. § 2560.503-1 administrative file demand"
        + (f" and statutory prompt-pay interest claim (${prompt_pay['accrued_interest_usd']:,.2f} accrued to date)."
           if prompt_pay['accrued_interest_usd'] > 0 else ".")
    )

    script_text = "\n".join([
        f"=== PEER-TO-PEER (P2P) CLINICAL CALL BRIEF — {claim.get('claim_number')} ===",
        f"Payer: {payer} | Denial: {claim.get('denial_code')} ({category}) | Exposure: ${float(claim.get('denied_amount') or 0):,.2f}",
        f"Policy Reference: {policy['payer_specific_policy']} ({policy['policy_id']})",
        f"Dispatch Portal: {dispatch['appeals_portal']} | Fax: {dispatch['appeals_fax']}",
        "",
        "1. 30-SECOND OPENING HOOK:",
        opening_hook,
        "",
        "2. CORE CLINICAL TALKING POINTS:",
        *[f"   • {pt}" for pt in talking_points],
        "",
        "3. PAYER OBJECTION REBUTTAL MATRIX:",
        *[f"   • If reviewer says: \"{o['objection']}\"\n     → Rebuttal: {o['rebuttal']}" for o in policy['top_objections']],
        "",
        "4. CLOSING ESCALATION & RECORD REQUEST:",
        closing_leverage,
    ])

    return {
        'claim_id': claim.get('id'),
        'claim_number': claim.get('claim_number'),
        'category': category,
        'policy': policy,
        'prompt_pay': prompt_pay,
        'escalation_ladder': ladder,
        'p2p_script': {
            'opening_hook': opening_hook,
            'talking_points': talking_points,
            'rebuttals': policy['top_objections'],
            'closing_leverage': closing_leverage,
            'full_script_text': script_text,
        },
        'evidence_coverage': radar.get('coverage') if radar else None,
    }
