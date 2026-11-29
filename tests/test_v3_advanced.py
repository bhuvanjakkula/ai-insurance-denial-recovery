"""
MedRecover AI v3.0 — Advanced Technology Verification Suite.
Covers Pre-Submission Claim Scrubber (X12 837P & NCCI), Payer Policy Knowledge Graph,
Statutory Prompt-Pay Interest, Physician P2P Briefings, Monte Carlo Cashflow Simulation,
CO-45/PR-2 scoring fix, and PQC-signed appeal packets.
"""
import asyncio
import os
import tempfile
from datetime import date, timedelta

import httpx
import pytest

os.environ.setdefault('DATABASE_URL', 'sqlite:///' + tempfile.mktemp(suffix='.db'))
os.environ.setdefault('DEMO_API_KEY', 'test-key')
os.environ.setdefault('MEDRECOVER_KEYDIR', tempfile.mkdtemp(prefix='mr_keys_'))

from backend.denial_intel import score_denial
from backend.policy_intel import calculate_prompt_pay_interest, generate_p2p_brief, match_policy
from backend.scrubber import parse_837p, sample_837p, scrub_claim
from backend.simulation import run_monte_carlo_forecast
from backend.main import app

HEADERS = {'X-API-Key': os.environ['DEMO_API_KEY']}


def _req(method: str, url: str, **kwargs):
    async def _go():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
            return await client.request(method, url, **kwargs)
    return asyncio.run(_go())


def test_scrubber_catches_ncci_auth_and_icd10_traps():
    raw = sample_837p()
    parsed = parse_837p(raw)
    assert parsed['format'] == '837P'
    assert parsed['payer'] == 'UNITEDHEALTHCARE'
    assert len(parsed['service_lines']) == 3

    res = scrub_claim(parsed)
    assert res['verdict'] in ('FIX_BEFORE_SUBMIT', 'HIGH_DENIAL_RISK')
    assert res['clean_claim_score'] < 60
    rule_ids = {f['rule_id'] for f in res['findings']}
    assert 'PA-MISSING-72148' in rule_ids
    assert 'NCCI-BUNDLE-20610-99214' in rule_ids
    assert any(r.startswith('ICD-SPEC-') for r in rule_ids)
    assert len(res['auto_fixes']) >= 3

    # Apply all auto-fixes and verify Clean Claim Score jumps to READY_TO_SUBMIT
    fixed = res['normalized_claim']
    for fx in res['auto_fixes']:
        if fx['action'] == 'set_field':
            fixed[fx['field']] = fx['value']
        elif fx['action'] == 'replace_icd10':
            fixed['icd10_codes'] = [fx['new'] if c == fx['old'] else c for c in fixed['icd10_codes']]
        elif fx['action'] == 'add_modifier':
            for ln in fixed['service_lines']:
                if ln['cpt'] == fx['cpt'] and fx['modifier'] not in ln['modifiers']:
                    ln['modifiers'].append(fx['modifier'])
        elif fx['action'] == 'remove_cpt':
            fixed['service_lines'] = [ln for ln in fixed['service_lines'] if ln['cpt'] != fx['cpt']]

    res2 = scrub_claim(fixed)
    assert res2['clean_claim_score'] == 100
    assert res2['verdict'] == 'READY_TO_SUBMIT'
    assert res2['findings_count'] == 0


def test_policy_graph_prompt_pay_and_p2p_brief():
    claim = {
        'id': 1,
        'claim_number': 'SYN-2026-01',
        'payer': 'Aetna Commercial',
        'service_date': (date.today() - timedelta(days=90)).isoformat(),
        'denial_code': 'CO-50',
        'denied_amount': 2840.00,
        'notes': 'Lumbar MRI denied for conservative therapy failure proof',
    }
    pol = match_policy(claim, 'Medical necessity')
    assert pol['policy_id'] == 'CMS-LCD-L34220'
    assert 'Aetna CPB' in pol['payer_specific_policy']

    pp = calculate_prompt_pay_interest(2840.0, claim['service_date'], claim['payer'])
    assert pp['overdue_days'] == 60
    assert pp['accrued_interest_usd'] > 50.0

    brief = generate_p2p_brief(claim, {'category': 'Medical necessity'})
    assert 'PEER-TO-PEER' in brief['p2p_script']['full_script_text']
    assert len(brief['escalation_ladder']) == 4


def test_monte_carlo_monotonic_bands_and_what_if_lift():
    claims = [
        {
            'id': i, 'payer': 'UnitedHealthcare' if i % 2 == 0 else 'Aetna Commercial',
            'category': 'Medical necessity' if i % 2 == 0 else 'Authorization missing',
            'denied_amount': 2500.0 + i * 300, 'recovered_amount': 0.0,
            'status': 'new', 'days': 5 + i * 3,
            'intel': {'probability': 62, 'expected_value': (2500.0 + i * 300) * 0.62, 'worth_pursuing': True},
        }
        for i in range(1, 9)
    ]
    base = run_monte_carlo_forecast(claims, n_trials=400, seed=42)
    s = base['summary']
    assert s['p10_conservative'] <= s['p50_median'] <= s['p90_optimistic']
    assert len(base['weeks']) == 12
    assert len(base['payer_scorecard']) == 2

    boosted = run_monte_carlo_forecast(
        claims, n_trials=400, seed=42,
        scenario={'velocity_boost_pct': 40, 'level2_escalation': True, 'evidence_lift_pts': 25, 'auth_gate_reduction_pct': 60},
    )
    assert boosted['summary']['p50_median'] > base['summary']['p50_median']
    assert boosted['summary']['prevented_auth_annualized'] > 0


def test_non_appealable_carcs_have_zero_expected_recovery():
    co45 = score_denial(
        category='Contractual adjustment', group_code='CO', rarcs=[],
        denied_amount=500.0, days_to_deadline=30, payer='UnitedHealthcare',
    )
    assert co45['probability'] == 0
    assert co45['expected_value'] == 0.0
    assert co45['worth_pursuing'] is False

    pr2 = score_denial(
        category='Patient responsibility', group_code='PR', rarcs=[],
        denied_amount=250.0, days_to_deadline=30, payer='Aetna Commercial',
    )
    assert pr2['probability'] == 0
    assert pr2['expected_value'] == 0.0
    assert pr2['worth_pursuing'] is False


def test_v3_api_endpoints_end_to_end():
    # 1. Seed dynamic demo claims
    r_seed = _req('POST', '/api/claims/seed-demo', headers=HEADERS)
    assert r_seed.status_code == 200
    assert r_seed.json()['total_samples'] == 10

    claims = _req('GET', '/api/claims', headers=HEADERS).json()
    assert len(claims) >= 10
    first_id = next((c['id'] for c in claims if c['claim_number'] == 'SYN-2026-01'), claims[0]['id'])

    # 2. Scrubber sample + scrub endpoint
    r_samp = _req('GET', '/api/scrubber/sample-837p')
    assert r_samp.status_code == 200
    r_scrub = _req('POST', '/api/scrubber/scrub', json={'edi_837p': r_samp.json()['sample_837p']}, headers=HEADERS)
    assert r_scrub.status_code == 200
    assert r_scrub.json()['findings_count'] >= 3

    # 3. Policy & P2P Brief endpoint
    r_pol = _req('GET', f'/api/claims/{first_id}/policy-brief', headers=HEADERS)
    assert r_pol.status_code == 200
    assert r_pol.json()['policy']['policy_id'] == 'CMS-LCD-L34220'

    # 4. PQC-Signed Clinical Appeal Packet endpoint
    r_pkt = _req('GET', f'/api/claims/{first_id}/signed-packet', headers=HEADERS)
    assert r_pkt.status_code == 200
    pkt = r_pkt.json()
    assert pkt['integrity']['pqc_algorithm'] == 'ML-DSA-65'
    assert len(pkt['integrity']['sha256']) == 64
    assert pkt['integrity']['attestation']['signature']

    # 5. Monte Carlo What-If endpoint
    r_mc = _req('POST', '/api/analytics/monte-carlo', json={
        'trials': 300, 'velocity_boost_pct': 30, 'level2_escalation': True, 'evidence_lift_pts': 20
    }, headers=HEADERS)
    assert r_mc.status_code == 200
    mc = r_mc.json()
    assert mc['summary']['p50_median'] > 0
    assert mc['delta_p50'] > 0


def test_support_email_and_forgot_reset_password_flow():
    # 1. Support email & live Stripe links
    pr = _req('GET', '/api/pricing').json()
    assert pr['support_email'] == 'contact@apolloaiglobalcompany.com'
    plans = {p['id']: p for p in pr['plans']}
    assert plans['professional']['checkout_url'] == 'https://buy.stripe.com/aFa9AL7dsfWt7D16ce2oE1l'
    assert plans['enterprise']['checkout_url'] == 'https://buy.stripe.com/fZu9AL41g9y57D1bwy2oE1k'

    # 2. Forgot/Reset pages served
    assert _req('GET', '/forgot-password').status_code == 200
    assert _req('GET', '/reset-password').status_code == 200

    # 3. Sign up a fresh user, request password reset, validate mismatch, then reset
    email = f'reset_{os.getpid()}_{date.today().isoformat()}@apollohealth.org'
    old_pw = 'OldStrongPass!2026'
    new_pw = 'NewUltraSecure#2026'

    r_up = _req('POST', '/api/auth/signup', json={
        'email': email, 'mobile': '+14155550199', 'password': old_pw, 'name': 'Dr. Test', 'clinic_name': 'Apollo Clinic'
    })
    assert r_up.status_code in (201, 409)

    r_fp = _req('POST', '/api/auth/forgot-password', json={'email': email})
    assert r_fp.status_code == 200
    fp_data = r_fp.json()
    assert fp_data['ok'] is True
    assert 'reset_url' in fp_data and 'token=' in fp_data['reset_url']
    token = fp_data['reset_url'].split('token=')[1]

    # Mismatch rejected
    r_bad = _req('POST', '/api/auth/reset-password', json={
        'token': token, 'new_password': new_pw, 'confirm_password': 'DifferentPassword!2026'
    })
    assert r_bad.status_code == 422

    # Valid reset succeeds
    r_ok = _req('POST', '/api/auth/reset-password', json={
        'token': token, 'new_password': new_pw, 'confirm_password': new_pw
    })
    assert r_ok.status_code == 200

    # Token cannot be replayed
    r_replay = _req('POST', '/api/auth/reset-password', json={
        'token': token, 'new_password': new_pw, 'confirm_password': new_pw
    })
    assert r_replay.status_code == 400

    # Old password rejected, new password accepted
    assert _req('POST', '/api/auth/signin', json={'email': email, 'password': old_pw}).status_code == 401
    assert _req('POST', '/api/auth/signin', json={'email': email, 'password': new_pw}).status_code == 200
