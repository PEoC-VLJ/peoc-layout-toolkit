# Scientific Assessor decision — rc6 release verification (received 2026-12-06, recorded verbatim)

Scientific Assessor decision — rc6 release verification
The GUI hardening implementation report is provisionally accepted.
The reported G1–G12 scripted results, 108 targeted regression tests, 38 GUI tests, PSP availability and exact S1 resistance reproduction provide sufficient evidence to proceed to release verification.
The implementation remains subject to manual group acceptance and the following two targeted checks.
1. Record the assessment
Save this decision under:
docs/directives/rc6_GUI_implementation_assessment.md
The additional S1 solve exceeded D5's authorised budget. Preserve this deviation in the report. The resulting evidence is accepted, but no additional solve is authorised solely to repeat the scripted GUI campaign.
In future, cache the authorised payload before subsequent harness operations and obtain approval before exceeding an electrical evaluation budget.
2. Two targeted lifecycle checks
G12 — Optimisation shutdown
The report demonstrates termination of three stub workers, but the optimisation shutdown path uses a cancellation file.
Verify that the existing optimisation cancellation mechanism results in bounded process termination and cleanup when KLayout exits.
Use a controlled stub implementing the relevant cancellation protocol. Do not execute an optimisation campaign.
Do not terminate unrelated processes.
G6 — Deferred comparison freshness
Verify that comparison data retained after hidden or minimised completion cannot subsequently be drawn, exported or reused if the geometry, source identity, analysis inputs or technology profile have changed.
Exercise both valid and stale cases using controlled data and the existing verification mechanisms.
Preserve all fail-closed protections.
Minimal UI-only corrections are authorised if either check exposes a defect. Document any changes and run the relevant targeted tests.
Do not repeat the complete scripted G1–G12 campaign unnecessarily.
3. Non-blocking observations
The reported analysis-view label suffix is deferred.
The cross-monitor DPI resizing explanation is plausible but not independently established. Retain the observation and include multi-monitor behaviour in manual acceptance.
Removing a previous overlay when a new result replaces it while minimised is accepted, provided no new overlay is drawn and no unrelated view is modified.
4. Full release regression
After the two targeted lifecycle checks pass, execute one complete rc6 regression suite on the final implementation.
Include:

* tests/ and Testing/
* New GUI tests
* Existing rc6 configuration-hardening tests
* Existing electrical and worker regressions
* Windows installation and rollback tests
* Official PSP runtime verification

Do not introduce SA-010 tests or functionality into rc6.
Report the exact test collection, passes, subtests, failures, errors, skips, warnings, runtime and dependency provenance.
Record the tested commit and verify that the real user's KLayout configuration and historical scientific evidence remain unchanged.
Do not run an additional standalone scripted S1 solve merely to reproduce the already accepted result.
5. Prepare team testing
If all targeted checks and the complete regression pass:

* Confirm a clean working tree.
* Confirm rc6 remains independent of SA-010.
* Verify that no scientific algorithms, profiles, models or historical evidence have changed.
* Review all outgoing evidence for credentials and unnecessary private information.
* Verify the live remote baseline before publication.
* Commit the verification report and evidence with explicit staging.

A normal fast-forward push of rc6-config-hardening is then authorised for project-team testing.
Do not create a release tag, publish a GitHub Release, modify main or merge into develop.
Do not bypass any platform permission requirements.
Provide clear installation or update instructions for the three project members.
6. Manual acceptance
Use docs/rc6_hardening/GUI_MANUAL_ACCEPTANCE.md.
Each project member must independently record the actual GUI behaviour, particularly the originally reported defects.
Include:

* Clear and Close restoration
* Help and window interaction
* Minimise/maximise behaviour
* Window geometry persistence
* Multi-monitor behaviour where available
* Passive electrical extraction
* MOSFET extraction where the official PSP runtime is available
* Any crash, stale result or unexpected view modification

Manual tests must be reported separately from scripted tests. Record unavailable capabilities and unexecuted tests explicitly.
7. Deliverables
Submit:

* Results of both targeted lifecycle checks.
* Full release regression report and JUnit evidence.
* Final implementation commit hashes.
* Scope-preservation and SA-010 exclusion evidence.
* Remote rc6 branch tip after the authorised testing publication.
* Team update/install instructions.
* Manual acceptance procedure and result template.
* Any remaining limitations.

Restrictions
No official rc6 release tag or release publication.
No merge into main or develop.
No new optimisation campaign, SA-011 implementation or SA-012 implementation.
Do not retire the stale KLayout installation or delete the OneDrive archive.
Stop after preparing the verified rc6 branch for team acceptance.
