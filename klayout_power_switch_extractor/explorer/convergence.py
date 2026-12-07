"""Empirical Richardson extrapolation for fixed-footprint mesh sequences (SA-011, corrected after the final passive
acceptance decision, s.2).

For three levels with a constant refinement ratio r (h, h/r, h/r^2) and resistances R_coarse, R_medium, R_fine:

    p     = log(|(R_coarse - R_medium) / (R_medium - R_fine)|) / log(r)
    R_inf = R_fine + (R_fine - R_medium) / (r**p - 1)

The result is an empirical estimate, not an error bound. A sequence that is non-monotone or does not contract is
returned as UNRESOLVED (no extrapolated value).

Erratum: tools/sa011/cp3_campaign.py (commits 0e21694 .. 3291133) added (R_medium - R_fine) / (r**p - 1) instead,
i.e. the correction with the wrong sign. See docs/SA-011/ERRATA.md."""
import math

FORMULA = 'p = log(|(R_c - R_m)/(R_m - R_f)|)/log(r); R_inf = R_f + (R_f - R_m)/(r**p - 1)'


def richardson(levels, ratio=None):
    """levels: [(h, R), ...] ordered coarse to fine, at least three; the last three are used. The ratio defaults to
    h_coarse / h_medium and must equal h_medium / h_fine (to 1e-9 relative)."""
    if len(levels) < 3:
        return dict(status='UNRESOLVED', reason='fewer than three levels', formula=FORMULA)
    (h1, r1), (h2, r2), (h3, r3) = levels[-3:]
    q = ratio if ratio is not None else h1 / h2
    if abs((h2 / h3) - q) > 1e-9 * q or q <= 1:
        return dict(status='UNRESOLVED', reason=f'refinement ratio not constant ({h1 / h2:.6g}, {h2 / h3:.6g})', formula=FORMULA)
    d1, d2 = r1 - r2, r2 - r3
    if d1 == 0 or d2 == 0 or d1 * d2 <= 0 or abs(d2) >= abs(d1):
        return dict(status='UNRESOLVED', reason='non-monotone or non-contracting sequence', differences=[d1, d2],
                    formula=FORMULA)
    p = math.log(abs(d1 / d2)) / math.log(q)
    rinf = r3 + (r3 - r2) / (q ** p - 1)
    return dict(status='EXTRAPOLATED', observed_order=p, R_extrapolated=rinf, ratio=q, differences=[d1, d2],
                formula=FORMULA, note='empirical Richardson estimate from three fixed-footprint levels; not a proven error bound')
