"""SA-013 physics-guided multilayer metallisation and via co-design (docs/directives/SA-013_physics_guided_multilayer_directive.md).

Modules
  resources    WP1: per-layer / per-net resource audit of a layout, intrinsic PCell vs discretionary routing, frozen device identity
  sensitivity  WP2: exact passive sensitivities dR/dtheta of a linear resistive network (resistors, vias, layer scaling)
  allocation   WP3: analytical metal-width and via-count allocation (continuous optimum and deterministic integer allocation)
  proposals    WP3: legal proposal generation and ranking for the SA-012 single-row PS_NG family
  adjoint_ref  WP4: standalone reference adjoint for a small nonlinear (fixed-current) network

Nothing here changes the production solvers or the SA-012 generators.
"""
