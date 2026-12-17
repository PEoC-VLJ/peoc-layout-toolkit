"""Backend boundary of the Multilayer & Via co-design workflow (SA-013 WP6, decision s.6/s.7).

Every worker request is checked here BEFORE any generation or evaluation. Accepted: the two audited references, the audited
recipes, Contract A (fixed resources) or Contract B (expanded resources, per-net per-layer budgets within the frozen SA-013
Contract B limit), the canonical SG13G2 Rev. 1.2 'target' profile, drain currents 30 mA / 3.75 mA, meshes h = 0.15 / 0.075 um,
a time limit in [60, 1800] s. Anything else is refused with its reasons; a supported configuration is never substituted for
a different requested one."""
from __future__ import annotations

from ..codesign.scope import PROFILE_ID, VALUE_SET, canonical_profile, _close

REFERENCE_ORGS = ('O50_B', 'O25_taper')
CONTRACTS = ('A', 'B')
CURRENTS_A = (0.030, 0.00375)
MESHES_UM = (0.15, 0.075)
TIMEOUT_S = (60.0, 1800.0)
EVALUATORS = ('fem_psp', 'stub')              # 'stub' only with PEOC_CODESIGN_ALLOW_STUB=1 (tests, lifecycle verification)
NETS = ('S', 'D')
AREA_LAYERS = ('Metal1', 'Metal2', 'Metal3')
CUT_TYPES = ('Via1', 'Via2')


class RequestRefused(ValueError):
    def __init__(self, reasons):
        super().__init__('; '.join(reasons))
        self.reasons = list(reasons)


def check_profile(job):
    why = []
    prof = job.get('profile') or {}
    can = canonical_profile()
    if prof.get('profile_id', PROFILE_ID) != PROFILE_ID:
        why.append(f"profile {prof.get('profile_id')!r} is not supported: the workflow is bound to {PROFILE_ID}")
    if prof.get('value_set', VALUE_SET) != VALUE_SET:
        why.append(f"value set {prof.get('value_set')!r} is not supported: only the '{VALUE_SET}' values of {PROFILE_ID}")
    if can['digest'] is None:
        why.append('the canonical SG13G2 profile could not be read (digest unavailable)')
    elif prof.get('digest') is not None and prof['digest'] != can['digest']:
        why.append('the requested profile digest differs from the canonical SG13G2 target profile')
    return why


def check_budgets(contract, budgets, limit):
    """budgets: {net: {Metal1|Metal2|Metal3: um2, Via1|Via2: cuts}} increments over the reference. Contract A: all zero.
    Contract B: 0 <= budget <= frozen combined limit (per net, layer and cut type; no cross-net transfer)."""
    why = []
    for n in NETS:
        b = (budgets or {}).get(n) or {}
        for k in AREA_LAYERS + CUT_TYPES:
            v = b.get(k, 0)
            try:
                v = float(v)
            except (TypeError, ValueError):
                why.append(f'budget {n} {k} {v!r} is not a number'); continue
            if v < 0:
                why.append(f'budget {n} {k} = {v:g} is negative (resources are never removed below the reference)')
            if contract == 'A' and v != 0:
                why.append(f'Contract A keeps every per-net resource fixed: budget {n} {k} must be 0, not {v:g}')
            if contract == 'B':
                lim = ((limit or {}).get(n) or {}).get(k)
                if lim is None:
                    why.append(f'no frozen Contract B limit for {n} {k}')
                elif v > lim + 1e-9:
                    why.append(f'budget {n} {k} = {v:g} exceeds the frozen Contract B limit {lim:g} '
                               f"({'um2' if k in AREA_LAYERS else 'cuts'})")
    return why


def check_prepare(job):
    from .recipes import RECIPES
    from .references import contract_b_limit
    why = check_profile(job)
    org = job.get('organisation')
    if org not in REFERENCE_ORGS:
        why.append(f'reference {org!r} not supported: only the audited references {list(REFERENCE_ORGS)}')
    c = job.get('contract')
    if c not in CONTRACTS:
        why.append(f'contract {c!r} unknown (A = fixed resources, B = expanded resources)')
    rs = job.get('recipes') or []
    if not rs:
        why.append('no recipe requested')
    for r in rs:
        if r not in RECIPES:
            why.append(f'recipe {r!r} is not an audited recipe ({sorted(RECIPES)})')
        elif c in CONTRACTS and RECIPES[r]['contract'] != c:
            why.append(f"recipe {r!r} belongs to Contract {RECIPES[r]['contract']}, not to the requested Contract {c}")
    if org in REFERENCE_ORGS and c in CONTRACTS:
        why += check_budgets(c, job.get('budgets'), contract_b_limit(org) if c == 'B' else None)
    return why


def check_evaluate(job, allow_stub=False):
    why = check_profile(job)
    cur = job.get('currents_a') or []
    if not cur:
        why.append('no drain current requested')
    for i in cur:
        if not any(_close(i, c, 1e-15) for c in CURRENTS_A):
            why.append(f'drain current {i!r} A not supported: only {[c * 1e3 for c in CURRENTS_A]} mA')
    h = job.get('h_um')
    if not any(_close(h, m) for m in MESHES_UM):
        why.append(f'mesh h {h!r} um not supported: only {list(MESHES_UM)} um')
    t = job.get('timeout_s', TIMEOUT_S[1])
    try:
        if not TIMEOUT_S[0] <= float(t) <= TIMEOUT_S[1]:
            why.append(f'time limit {t!r} s outside [{TIMEOUT_S[0]:g}, {TIMEOUT_S[1]:g}] s')
    except (TypeError, ValueError):
        why.append(f'time limit {t!r} is not a number')
    cfg = job.get('config') or {}
    if cfg.get('organisation') not in REFERENCE_ORGS:
        why.append(f"reference {cfg.get('organisation')!r} not supported")
    ds = job.get('candidates') or {}
    names = job.get('names') or []
    if not names:
        why.append('no candidate requested')
    for n in names:
        d = ds.get(n)
        if d is None:
            why.append(f'candidate {n!r} is not among the prepared candidates'); continue
        if not d.get('evaluable'):
            why.append(f"candidate {n!r} is not evaluable ({d.get('status')}: {'; '.join(d.get('reasons') or []) or '-'})")
    ev = job.get('evaluator', 'fem_psp')
    if ev not in EVALUATORS:
        why.append(f'evaluator {ev!r} unknown')
    elif ev == 'stub' and not allow_stub:
        why.append('the stub evaluator is a test facility (PEOC_CODESIGN_ALLOW_STUB=1 is not set)')
    if job.get('accounting', 'operational') not in ('operational', 'scientific_verification'):
        why.append(f"accounting mode {job.get('accounting')!r} unknown")
    return why


def check(job, allow_stub=False):
    """-> list of refusal reasons (empty = the request is inside the supported scope)."""
    k = job.get('kind')
    if k == 'prepare':
        return check_prepare(job)
    if k == 'evaluate':
        return check_evaluate(job, allow_stub)
    return [f'unknown job kind {k!r}']
