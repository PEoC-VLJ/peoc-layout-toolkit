"""SA-011 port/contact contract and candidate schema (Checkpoint 1).

Quantities (SA-011 s.2; never mixed in one ranking):
    PASSIVE_EFFECTIVE        (V_a - V_b) / I for the declared port semantics, all conductive paths active.
    ROUTE_RESISTANCE         sum of positive resistor-edge values along one declared path of an explicit resistor
                             network. Not the effective resistance; not defined for a continuum FEM sheet.
    SLICE_LOSS_CONTRIBUTION  P_s / I^2 of one spatial partition for ONE global excitation; not an intrinsic,
                             reusable slice resistance.
    MOS_STATIC_RON           (V_D - V_S) / I_D at a prescribed operating point (PSP). Not produced by the
                             explorer in Checkpoint 1; nonlinear, never linearly rescaled.

Port semantics (decision s.4):
    FIXED_MULTIPORT          fixed node ports of one fixed operator; inactive ports carry zero net current (open);
                             R_ab = Z_aa + Z_bb - Z_ab - Z_ba for that operator only.
    WEIGHTED_INJECTION       prescribed normalised current weights w_a, w_b on footprint nodes, energy-conjugate
                             weighted voltage w^T v; R = (w_a - w_b)^T G^+ (w_a - w_b). Screening quantity only.
    PAIR_EQUIPOTENTIAL       only the selected A and B footprints are ideal equipotential patches (V_A = 1, V_B = 0);
                             every other candidate footprint stays an ordinary set of free nodes. This is the
                             manual-probe semantics (probe_extraction: ElectrodeGroup patches, Dirichlet solve).

Contact footprint versus contact interface resistance: a candidate's footprint is a finite region held
equipotential (an ideal patch); its interface resistance is a separate property, UNKNOWN unless a profile value
with a source exists. An ideal patch does not imply a known physical contact resistance.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
import hashlib
import json
import math

QUANTITIES = ('PASSIVE_EFFECTIVE', 'ROUTE_RESISTANCE', 'SLICE_LOSS_CONTRIBUTION', 'MOS_STATIC_RON')
SEMANTICS = ('FIXED_MULTIPORT', 'WEIGHTED_INJECTION', 'PAIR_EQUIPOTENTIAL')
ORIGINS = ('MANUAL', 'LABEL', 'PAD', 'ACCESS_MASK', 'GRID', 'USER')
VERIFICATION = ('CANDIDATE', 'CONFIRMED', 'REJECTED', 'UNSEARCHED', 'EVALUATED')
PAIR_CLASSES = ('VALID_DISTINCT', 'OVERLAPPING', 'ELECTRICALLY_EQUIVALENT', 'DISCONNECTED', 'INACCESSIBLE', 'INVALID')
# status of a pair query; only VALID_DISTINCT pairs carry a finite resistance
PAIR_STATUS = dict(VALID_DISTINCT='OK', OVERLAPPING='REFUSED_OVERLAP', ELECTRICALLY_EQUIVALENT='TRIVIAL_ZERO',
                   DISCONNECTED='OPEN', INACCESSIBLE='REFUSED_INACCESSIBLE', INVALID='REFUSED_INVALID')


class ContractError(ValueError):
    """A request that would mix quantities, rescale a nonlinear quantity or misuse a port semantics."""


def _canon(x):
    if isinstance(x, float):
        return round(x, 9)
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    if isinstance(x, dict):
        return {k: _canon(v) for k, v in sorted(x.items())}
    return x


@dataclass(frozen=True)
class ContactModel:
    """Boundary condition of a candidate footprint. The footprint is an ideal equipotential patch (the accepted
    electrode convention); interface_resistance_ohm stays None (UNKNOWN) unless a sourced value is given."""
    convention: str = 'IDEAL_EQUIPOTENTIAL_PATCH'
    interface_resistance_ohm: float | None = None
    interface_source: str | None = None

    @property
    def interface_state(self):
        return 'KNOWN' if self.interface_resistance_ohm is not None and self.interface_source else 'UNKNOWN'


@dataclass(frozen=True)
class Candidate:
    """One finite candidate terminal footprint (SA-011 s.3 schema)."""
    layer: tuple                       # canonical (layer, datatype) integers
    footprint: tuple                   # ((x, y), ...) outer ring in top-cell um, counter-clockwise, no holes in CP1
    origin: str                        # one of ORIGINS
    cell: str = 'TOP'
    source_revision: str | None = None # GDS SHA-256 or snapshot digest of the analysed source
    transform: tuple = (0, False, 1.0, 0.0, 0.0)   # (rotation deg in 90 steps, mirror_x, mag, dx, dy) applied to footprint
    access_set: str | None = None      # 'A', 'B' or None (admissible role-restricted sets; NOT a semiconductor role)
    component: int | None = None       # electrical connected component, when established
    logical_net: str | None = None     # only when a label/LVS establishes it; never inferred from passive overlap
    semiconductor_role: None = None    # Checkpoint 1: always None (no MOS connectivity inference)
    contact: ContactModel = field(default_factory=ContactModel)
    accessible: bool = True
    verification: str = 'CANDIDATE'
    notes: tuple = ()

    def __post_init__(self):
        if self.origin not in ORIGINS:
            raise ContractError(f'unknown candidate origin {self.origin!r}')
        if self.verification not in VERIFICATION:
            raise ContractError(f'unknown verification state {self.verification!r}')
        if self.semiconductor_role is not None:
            raise ContractError('semiconductor roles are not inferred by the passive explorer')
        if len(self.footprint) < 3 or self.area_um2 <= 0:
            raise ContractError('a candidate needs a finite footprint of positive area (physical units)')

    @property
    def area_um2(self):
        r = self.footprint
        return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]))) / 2

    @property
    def bbox(self):
        xs = [p[0] for p in self.footprint]; ys = [p[1] for p in self.footprint]
        return min(xs), min(ys), max(xs), max(ys)

    @property
    def stable_id(self):
        """Identity from physical content only (cell, revision, layer, footprint, contact convention). Independent of
        generation order; the origin is excluded so a manual and a generated candidate of identical geometry and
        contact coincide (and are deduplicated, keeping the manual record)."""
        key = dict(cell=self.cell, rev=self.source_revision, layer=list(self.layer),
                   fp=_canon([list(p) for p in self.footprint]), contact=self.contact.convention)
        return 'c' + hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]

    def record(self):
        d = asdict(self)
        d.update(stable_id=self.stable_id, area_um2=self.area_um2,
                 contact_interface=self.contact.interface_state)
        return d


@dataclass
class QuantityResult:
    """A computed value with its quantity, semantics and identity. Mixing and rescaling are guarded."""
    quantity: str
    semantics: str | None
    value: float | None
    status: str
    pair: tuple | None = None
    excitation: dict | None = None
    residuals: dict = field(default_factory=dict)
    identity: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.quantity not in QUANTITIES:
            raise ContractError(f'unknown quantity {self.quantity!r}')
        if self.semantics is not None and self.semantics not in SEMANTICS:
            raise ContractError(f'unknown semantics {self.semantics!r}')
        if self.status == 'OK' and (self.value is None or not math.isfinite(self.value)):
            raise ContractError('an OK result needs a finite value')
        if self.status != 'OK' and self.value is not None and self.status != 'TRIVIAL_ZERO':
            raise ContractError(f'status {self.status} must not carry a value (no finite OPEN resistance)')

    def scaled_fields(self, factor):
        """Linear passive model: voltages and currents scale with the excitation, power with its square; the
        resistance is unchanged. Refused for the nonlinear MOS quantity."""
        if self.quantity == 'MOS_STATIC_RON':
            raise ContractError('MOS static R_ON is nonlinear: re-solve at the new operating point, never rescale')
        return dict(voltage_factor=factor, current_factor=factor, power_factor=factor * factor,
                    resistance=self.value)


def comparable(a: QuantityResult, b: QuantityResult):
    """Two results may be ranked together only if quantity, semantics and contact identity agree."""
    if a.quantity != b.quantity:
        raise ContractError(f'cannot compare {a.quantity} with {b.quantity}')
    if a.semantics != b.semantics:
        raise ContractError(f'cannot compare {a.semantics} with {b.semantics} semantics')
    if a.identity.get('contact') != b.identity.get('contact') or a.identity.get('operator') != b.identity.get('operator'):
        raise ContractError('different contact convention or operator identity')
    return True


def rank(results):
    """Rank OK results of one comparable family; OPEN/refused/trivial pairs are listed separately, never coerced."""
    ok = [r for r in results if r.status == 'OK']
    for r in ok[1:]:
        comparable(ok[0], r)
    return dict(ranked=sorted(ok, key=lambda r: r.value),
                not_ranked={s: [r.pair for r in results if r.status == s] for s in sorted({r.status for r in results} - {'OK'})})
