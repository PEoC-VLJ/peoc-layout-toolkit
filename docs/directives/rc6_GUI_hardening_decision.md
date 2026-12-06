# Scientific Assessor decision — rc6 GUI hardening implementation (received 2026-12-06, recorded verbatim)

The focused GUI_HARDENING_PLAN.md is accepted with the mandatory amendments below.
Implementation is authorised exclusively on rc6-config-hardening, starting from local commit a299294, whose parent is 0b4017f.
1. Decisions
D1 — Keep extraction jobs running after closing the extractor window. Continue polling active jobs safely, but do not draw overlays, hide layers, activate another view or reopen the window when a job completes while the window is closed or minimised.
D2 — Ignore Esc in the main extractor window. Close and title-bar X must still work. Do not disable normal Esc behaviour in auxiliary dialogs.
D3 — Retain ownership by the KLayout main window, with a non-modal window and normal minimise, maximise and close controls. No independent taskbar entry or docking architecture is required for rc6.
D4 — Store versioned window geometry in KLayout's native configuration.
D5 — One real passive S1 reference extraction is authorised in the scripted GUI test.
2. Mandatory lifecycle corrections
Distinguish Clear, Close and Minimise:

* Clear: remove overlays and highlights and restore layout properties without deleting valid results or settings.
* Close/X: release graphical state, restore layout properties, stop idle layout monitoring and hide the window. Preserve valid results and running jobs.
* Minimise: preserve existing settings, results and overlays.
* Reopen: resume layout monitoring and perform full result-validity verification before allowing reuse.
* Do not automatically redraw released overlays on reopen. The user can explicitly request Draw.

The assessor inspected the 0b4017f implementation and identified an additional risk: ProbeResistanceDialog.apply_payload() calls draw_overlay() unconditionally, while watch_layout() returns early when the window is invisible.
Guard all automatic drawing paths against closed or minimised window states. Account for re-entrant event processing during result application.
Preserve all existing SA-009-C1 geometry snapshot, source identity, profile digest and analysis-input checks. Results must fail closed when validity cannot be established.
A successful background completion must not present stale data as current.
Also inspect OptimiserPanel.poll_compare_job(), which currently calls compare() automatically on completion. A narrowly scoped UI-only modification to optimiser_panel.py is authorised if needed to prevent hidden comparison completion from drawing overlays or activating another layout.
No optimisation campaign is authorised. Test these cases using controlled stub jobs.
Check shutdown safety when KLayout itself exits. Do not leave orphan workers, active timers on destroyed views or graphical resources attached to invalid objects.
3. Layer restoration
Implement the proposed layer-state helper.
Restoration must be scoped to the exact originating view and unambiguous layer-property entries.
GDS layer/datatype and positional index alone must not cause incorrect restoration when entries are duplicated or reordered.
Do not modify unrelated or newly added entries. Report ambiguous matches, unmatched entries and failed restoration explicitly.
Cover layer-list reordering, insertion, deletion, duplicate identities, destroyed views, source-view changes, analysis-view changes and repeated release operations.
Do not change any layout geometry or source GDS.
4. Help and window behaviour
Remove the nonfunctional title-bar context-help button.
Provide the proposed single-instance, non-modal Help / model scope window, preserving the existing scientific text.
Retain modal file dialogs and existing post-dialog freshness checks.
Verify actual minimise, maximise, restore, Close and X behaviour in KLayout 0.30.12, rather than relying only on flag inspection.
The close lifecycle must work with the actual pya/Qt event dispatch mechanism. Do not assume that overriding reject() is sufficient, especially when Esc is handled differently.
5. Geometry persistence
Use KLayout's configuration.
Persist normal window geometry and the appropriate maximised state, never a minimised geometry.
Validate the schema, types, integer bounds, dimensions and screen accessibility.
Use a safe default for malformed settings or unavailable monitors.
Include a test that verifies restoration across new KLayout processes using a disposable KLayout home. Recreating a dialog within one process alone does not demonstrate persistent storage.
Do not modify the real user's KLayout configuration during scripted tests.
6. Acceptance tests
Implement and document the following gates:
G1 Both Clear buttons restore original layer properties.
G2 Close and X restore layers, remove overlays and stop idle layout monitoring.
G3 Repeated Clear, Close and reopen operations remain safe.
G4 Esc leaves the extractor open.
G5 Hidden extraction completion has no graphical or view-selection side effects.
G6 Reopened valid results remain usable; stale results are rejected.
G7 Reordered layers, duplicate entries, analysis views and destroyed views are handled safely.
G8 Help is non-modal and single-instance.
G9 Minimise/maximise/restore preserve settings and valid results.
G10 Geometry persists across KLayout restarts and handles unavailable monitors and malformed settings.
G11 Existing extraction results and rc6 validation protections remain unchanged.
G12 Hidden comparison completion and application shutdown have no unsafe side effects.
Use headless tests and scripted KLayout sessions on copied layouts.
The authorised real S1 extraction uses:

* Examples/sa002_demo/drain_bus_probes.gds
* IHP SG13G2 Rev. 1.2, target
* Probe A 9000/0 on Metal2
* Probe B 9001/0 on Metal1
* h = 0.1 um
* Excitation = 10 mA
* Reference R = 8.171074335595675 ohm
* Relative reproduction tolerance = 1e-5

Use the resulting field data to exercise the real overlay lifecycle without repeating the solve unnecessarily.
Run the existing 108-test rc6 targeted regression set, all new GUI tests and PSP runtime verification.
Do not execute the full release regression yet. It remains mandatory at the subsequent release gate.
7. Documentation and commits
Commit the original implementation plan, this assessor decision and the diagnostic probe with relevant sanitised evidence.
Local commits for the authorised GUI implementation, tests and documentation are permitted, with explicit file staging.
Document the original collaborator feedback as assessor-reported requirements, distinguishing confirmed defects, hypotheses and subsequently verified behaviours.
Keep scientific and numerical source files byte-identical outside the approved UI scope.
Preserve the accepted technology profiles, PSP runtime, extraction algorithms, worker protocol, optimisation methods, prior rc6 settings hardening and historical evidence.
Commit a299294 is accepted as a documentation-only change. Do not push it separately.
8. Deliverables
Submit:

* GUI hardening implementation report.
* Before/after reproduction evidence for GUI-01 through GUI-06.
* G1–G12 acceptance results.
* New and existing targeted test results.
* S1 extraction result and overlay lifecycle evidence.
* PSP runtime status.
* Changed-file inventory and scope-preservation checks.
* Exact local commit hashes and working-tree status.
* A practical manual GUI acceptance procedure for all three project members.

Report any unverified requirement or failed test explicitly.
Scripted interaction is not manual GUI acceptance.
Restrictions
No GitHub push, release tag, release publication, merge into main or develop, new branch, SA-010 integration, SA-011 implementation or SA-012 implementation.
No additional optimisation campaign or numerical-model change.
Do not retire the stale KLayout installation or delete the OneDrive archive.
Stop after submitting the implementation and verification evidence for Scientific Assessor review.
