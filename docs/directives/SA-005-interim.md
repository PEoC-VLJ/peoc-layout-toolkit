# Scientific Assessor — SA-005 Interim Directive

Status: Continue current milestone. Final acceptance pending. Do not initiate SA-006 yet.

1. Numerical backend verification: complete Test C with all metrics (finger-current errors, local terminal-voltage
   errors, layer-integrated power, resolved region-averaged fields); record finite-difference Jacobian perturbations
   and show numerical stability with a small sensitivity study; record actual ngspice tolerances (RELTOL, ABSTOL,
   VNTOL); confirm the final nonlinear residual uses actual PSP terminal currents; check local current conservation,
   not only aggregate terminal balance. No replacement semiconductor surrogate is required.
2. Mesh robustness: verify the near-duplicate fallback does not alter physical boundaries, holes, constrained edges,
   probe footprints, via landings, contact footprints or connectivity; report whether it modifies only seed points or
   also constrained vertices; preserve the minimal regression fixture; complete the larger-layout mesh study.
3. Performance reporting: distinguish dense reference / sparse elimination with coupled ngspice / partitioned Newton;
   resolve the PS_NG200 dense ambiguity; report each attempted run separately (limits, status, runtime, peak tree
   memory); never classify refused or timed-out runs as successful; separate measured values from extrapolations.
4. Physical scaling: identical or identified operating points; distributed R, equipotential reference, width-normalised
   R, R-area FOM, energy-equivalent layer contributions, local VGS/VDS distributions, current sharing, max resolved EM.
   Do not equate excess resistance with BEOL dissipation. Explain the PS_NG1000 EM utilisation 10.0 and establish
   whether it comes from a resolved, applicable cross-section or via check.
5. Fixed-current operation: complete matched-current comparisons; confirm the supported external and local bias domain
   and the validity of the upper VDS endpoint; check the setpoint residual independently; record TARGET_UNREACHABLE
   separately from convergence failure; compare conduction loss and EM at matched current.
6. Optimisation benchmark selection: per uniform/taper pair report modified-layer area, active footprint, terminal
   footprints, XOR of non-modified layers, via count/geometry, DRC/LVS, R_DS(on), Metal3 energy-equivalent resistance,
   matched-current loss, EM utilisation and unresolved regions, numerical uncertainty; decide whether Metal3 shape
   changes address a physically meaningful bottleneck; recommend one primary benchmark (preferably PS_NG50 or
   PS_NG200); keep PS_NG1000 as large-scale validation.
7. Final deliverables: full regression suite, SA-005 report with PASS / PARTIAL PASS / FAIL / NOT RUN for Tests A-L,
   raw evidence, commit identifiers, final tag. No further architectural redesign to improve satisfactory timings.
   No automated layout optimisation before the assessor reviews SA-005.
