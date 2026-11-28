"""SA-006: constrained Metal3 shape optimisation of the PS_NG benchmark family.

analytic   1-D bus-loss optimisation (closed forms, clipped proportional-current optimum)
geometry   recognition of the comb/header structure, parameterised Metal3 generation, invariants
em_scope   topology-aware Metal3 cross-sections, scoped EM evaluation, cut-set capacity bound
search     deterministic area-preserving pattern search with feasibility-first ranking
evaluate   lean candidate evaluation (fixed-current PSP solve) with a strict cache
workflow   end-to-end optimisation run (progress file, cancellation, archive, final GDS)
"""
