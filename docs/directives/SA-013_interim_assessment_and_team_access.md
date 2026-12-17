# Scientific Assessor — SA-013 interim assessment and team access

(Recorded verbatim as received, 2026-12-11.)

The reference consistency correction is accepted on the reported evidence.
Continue the authorised SA-013 campaign without interruption and within the existing 41-attempt, six-bundle and 2.5-hour ceilings.
Additional reporting requirements:

1. Preserve the O25 Contract A FOOTPRINT_MISMATCH failures. Do not interpret them as evidence that the candidate geometries have inferior electrical performance.
2. Record a minimal reproducible mesher-conformity defect case for later investigation. Do not relax production tolerances or modify the production mesher during the current campaign.
3. Preserve the rejected lattice-aligned variants and their resource-contract violations.
4. Report Contract A and Contract B separately, including the individual and combined expansion results, interaction terms, numerical sensitivity and actual EM outcomes.
5. For the real-device adjoint, compare derivatives with respect to logarithmic Metal1 sheet-resistance scaling. With perturbations exp(±0.05), the central finite-difference denominator is 0.1. Preserve the limitations of a single perturbation bracket.
6. Retain the improved process-tree memory monitoring and complete field records.

Team software availability:
The project owner wants the other team members to use the latest accepted software while SA-013 development continues.
Perform a read-only check of the live remote branches and confirm:

* The exact current origin/develop commit.
* That the accepted SA-011 and SA-012 implementations are reachable from origin/develop.
* That the current SA-013 experimental implementation remains local.
* The current official main/release version.

Provide concise, copy-paste-ready Windows instructions for an existing collaborator to update their checkout to develop, configure PEOC_REPO, verify the KLayout macro installation and check official PSP runtime availability.
Identify any installation prerequisites or ignored runtime dependencies that are not obtained by git pull alone.
The collaborator is a software user, not an independent scientific acceptance tester. Do not impose a new manual acceptance gate.
Do not interrupt the current solver, switch the operational checkout during the campaign, push the unfinished SA-013 branch, merge into develop or modify main.
Include the remote availability confirmation and collaborator instructions in the next report.
No further approval is required to complete the currently authorised pilot.
