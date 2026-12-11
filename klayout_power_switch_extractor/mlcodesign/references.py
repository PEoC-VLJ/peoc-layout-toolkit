"""Audited references of the Multilayer & Via co-design workflow: identity, fixed devices, envelope / reference planes,
Contract A / Contract B budgets and the production evaluation objects (struct, reference Metal3 candidate).

Everything is read from pinned, committed records and checked byte-exactly (SHA-256) before use; a changed record makes
the reference unavailable (fail closed), it is never substituted."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..codesign.family import ROOT, sha256

REFERENCES = dict(
    O50_B=dict(label='O50_B: PS_NG50, 50 fingers, historical SA-010 Method C Metal3 (SA-012 incumbent B, exact)',
               gds='docs/SA-013/pilot/layouts/O50_B_REF.gds',
               sha256='e202a24fc2c7e881e3320e59a50021e4a791e514ab63a7a4cef6d69767872a1a',
               recorded=('docs/SA-012/pilot/fine.json', '839f998097e8af0d995f1bbf82ad349027bc82079e7d1ab4e5c1bcf3adb8771a',
                         'B_O50_hist_methodC_best'),
               cdl='Examples/sa005_benchmarks/PS_NG50.cdl'),
    O25_taper=dict(label='O25_taper: 25-finger organisation, corrected legal Metal3 taper (SA-012 CM_O25_taper, exact)',
                   gds='docs/SA-013/pilot/layouts/O25_taper_REF.gds',
                   sha256='b666aebfa576a01cbcf5f9421e747019f1c5bf9da3ea5ccd5e81f8c1feb7f8d2',
                   recorded=('docs/SA-012/corrective/fine.json', 'b576df4f05d253e414e570724f9c72abce91312ee9ed2e14ea083a25bed3789a',
                             'CM_O25_taper'),
                   cdl=None))
FROZEN_MANIFEST = ('docs/SA-013/pilot/candidates.json', 'ad2408d35e8ff6fd60f16bf9c5ada5d0b63b54463fe032a47fb52864e796bdc1')
SA010_PILOT = ('docs/SA-010/pilot/PS_NG50/pilot_PS_NG50.json', '7bd64f655166a672d8b726a0f8d49c97036251544b9c083ce93f4e39687a4fc1')
NG50_SOURCE = 'Examples/sa005_benchmarks/PS_NG50.gds'
DBU2_PER_UM2 = 1e6                             # SG13G2 database unit 1 nm


class ReferenceUnavailable(RuntimeError):
    pass


def _pinned(rel, digest):
    p = ROOT / rel
    if not p.is_file():
        raise ReferenceUnavailable(f'{rel} is missing')
    h = sha256(p)
    if h != digest:
        raise ReferenceUnavailable(f'{rel} changed (SHA-256 {h[:12]} != pinned {digest[:12]})')
    return p


def reference_gds(org):
    r = REFERENCES[org]
    return _pinned(r['gds'], r['sha256'])


@lru_cache(maxsize=None)
def frozen_manifest():
    return json.loads(_pinned(*FROZEN_MANIFEST).read_text(encoding='utf8'))


@lru_cache(maxsize=None)
def recorded_point(org):
    """The SA-012 fine reference operating point (30 mA, h 0.075 um) whose finger currents drive the frozen-current
    allocation and prediction (an existing record; no solve)."""
    rel, digest, key = REFERENCES[org]['recorded']
    return json.loads(_pinned(rel, digest).read_text(encoding='utf8'))['rows'][key]['record']['points'][0]


def contract_b_limit(org):
    """Frozen SA-013 Contract B limit per net: Metal1/2/3 in um2, Via1/Via2 in cuts (B_M1 + B_M2V2 audited increments)."""
    lim = frozen_manifest()['orgs'][org]['contract_B']['combined_limit']
    return {n: {k: (v / DBU2_PER_UM2 if k.startswith('Metal') else int(v)) for k, v in d.items()} for n, d in lim.items()}


def zero_budget():
    from .scope import AREA_LAYERS, CUT_TYPES, NETS
    return {n: {k: 0 for k in AREA_LAYERS + CUT_TYPES} for n in NETS}


@lru_cache(maxsize=None)
def identity(org):
    """Reference identity: GDS SHA-256, frozen device identity, envelope, per-net resource table, reference planes."""
    from ..multilayer import resources as R
    g = reference_gds(org)
    t = R.resource_table(g)
    nets = {n: {k: (v.get('area_um2', v.get('cuts'))) for k, v in d.items()} for n, d in t['nets'].items()}
    return dict(organisation=org, label=REFERENCES[org]['label'], gds=REFERENCES[org]['gds'], gds_sha256=REFERENCES[org]['sha256'],
                frozen_device_identity=t['frozen_device_identity'], envelope_bbox_um=t['bbox_um'], nets=nets,
                reference_planes='fixed: the reference Metal3 (pads, headers, comb stripes), D/S Metal3 pads and G/B Metal2 '
                                 'pads; G/B routing and every device layer are frozen (checked byte-for-byte per candidate)',
                model_scope='official PSP103 (mos_tt, 27 C, V_GS 1.2 V, V_BS 0), canonical SG13G2 Rev. 1.2 target profile')


_OBJ = {}


def evaluation_objects(org, workdir):
    """-> (struct, reference Metal3 candidate, check) exactly as SA-012 evaluated the reference. The reference candidate is
    written with the production generator and must reproduce the pinned reference GDS bytes (fail closed otherwise)."""
    if org in _OBJ:
        return _OBJ[org]
    from ..optimisation import geometry as G
    wd = Path(workdir) / 'reference'
    wd.mkdir(parents=True, exist_ok=True)
    if org == 'O50_B':
        from ..optimisation import sa010_methods as M
        d = json.loads(_pinned(*SA010_PILOT).read_text(encoding='utf8'))['search']['C']['best_new']
        struct = G.recognise(ROOT / NG50_SOURCE)
        cand = M.CommonSpace(struct).materialise(d['vec'], label='O50_hist_methodC_best')
    else:
        from ..codesign import designs as D
        x = D.make('O25', 'taper', wd)
        struct, cand = x['_matched'], x['_cand']
    g = wd / f'{org}_reference.gds'
    G.write_gds(struct, cand, g, provenance=dict(label=org))
    h = sha256(g)
    chk = dict(candidate_gds_sha256=h, pinned_gds_sha256=REFERENCES[org]['sha256'], equal=h == REFERENCES[org]['sha256'],
               geometry_hash=cand.geometry_hash)
    if not chk['equal']:
        raise ReferenceUnavailable(f'{org}: the regenerated reference ({h[:12]}) does not reproduce the pinned GDS '
                                   f"({REFERENCES[org]['sha256'][:12]})")
    _OBJ[org] = (struct, cand, chk)
    return _OBJ[org]
