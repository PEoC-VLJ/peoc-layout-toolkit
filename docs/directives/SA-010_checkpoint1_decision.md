# Scientific Assessor decision: SA-010 Checkpoint 1

Received 2026-12-04 (pasted by the user). Reviewed revision: `20a33d9` (`docs/SA-010/CHECKPOINT1.md`).

The proposed direction is approved for implementation and a bounded electrical pilot, subject to the following conditions.

## 1. Design space
- Approve the common 20-station family.
- All three methods must use identical geometry constraints, admissible starting designs, operating conditions and evaluation settings.
- Retain Eref2 as an external verified reference and, where physically admissible, as an external incumbent. Explicitly document its representational incompatibility. Do not silently exclude it or substitute an approximate representation.
- Separate improvements caused by the expanded parameterisation from improvements caused by the search algorithm.
- Revalidate the applicability of the historical drain-side capacity proof to the expanded family.

## 2. Methods and budget
Approve:
- A: common-space pattern search.
- B: physics-guided metal reallocation.
- C: physics-guided reallocation with Gaussian-process-assisted acquisition.

- Authorise one electrical pilot seed, with at most 20 new search-phase electrical evaluations per method per device size.
- Start with NG50. Proceed to NG200 if the implementation is stable and all scientific invariants hold.
- Maximum total: 120 new electrical search evaluations across both device sizes. Explicitly preregister and report the separate costs of common initialisation and fine-mesh verification.
- Failed solver calls consume budget. Report cache hits, duplicate proposals, unique geometries, actual solver calls and equivalent uncached costs separately.
- Do not launch the 12-seed full electrical campaign. Multiple seeds may be used on inexpensive analytical and offline replay benchmarks. Avoid redundant repetitions of strictly deterministic methods.
- Submit the pilot results before requesting a larger electrical campaign.

## 3. Local machine learning
- Approve scikit-learn as the preferred GP implementation, subject to the user's installation permission.
- Use an isolated, optional CPU-local environment with pinned dependency versions. Do not modify the accepted extraction runtime.
- Start with a simple Matern kernel, normalised variables and targets, bounded hyperparameter fitting, numerical regularisation and deterministic seeds.
- Avoid an unnecessarily high-dimensional ARD fit with a small training dataset.
- Compare direct R_ON prediction and physics-based residual prediction on the declared offline validation problem.
- Use uncertainty-aware acquisition with exact geometric prechecks, geometry-hash deduplication and deterministic fallback.
- No LLM, cloud inference, mandatory GPU runtime or deep-learning framework.

## 4. Numerical drift and data partition
- Provisionally approve a relative numerical drift tolerance of 1e-5 for like-for-like reproduced scalar resistance results. Document the exact metric.
- Do not substitute this tolerance for paired mesh uncertainty or exact geometric invariants.
- Approve the 60/20/20 split using seed 20261203.
- Group records by canonical physical geometry before splitting. Keep all operating points and duplicate aliases of a geometry in the same partition. Freeze the split manifest before model selection.
- Keep historical warm-start and fair cold-start experiments separate. Do not expose held-out labels to candidate acquisition or hyperparameter selection.

## 5. Pilot evidence
For each method and device size, report:
- Best verified incumbent and best newly discovered candidate.
- R_ON versus electrical evaluation count.
- R_ON versus cumulative wall time.
- Geometry, area and connectivity invariants.
- EM screening and applicable feasibility limitations.
- GP prediction, calibration, acquisition and fitting diagnostics.
- Fine-mesh comparison of distinct finalists.
- Peak memory, storage, failures and reproducibility information.

Preserve negative results. Equal performance to the manual incumbent is not sufficient evidence of ML superiority.

## 6. Release separation
- Keep rc6-config-hardening independent of SA-010. Do not merge unrelated release changes into the experimental benchmark baseline without documenting the resulting revision and verifying equivalence.
- Preserve all accepted tags and historical evidence.
- Include CHECKPOINT1.md, its supporting data, the amended preregistration and the pilot results in the next review package.

Proceed with implementation and the bounded pilot. Stop for Scientific Assessor review before expanding the electrical campaign.
