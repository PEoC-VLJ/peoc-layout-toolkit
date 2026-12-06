# rc6 configuration hardening (release conditions of SA-009_final_acceptance.md)

Branch `rc6-config-hardening` from `6959fc6`. No numerical solver, PSP or optimiser code changed. No tag, no RC, no push.

| # | Condition | Fix | Verdict | Evidence |
|---|---|---|---|---|
| 1 | Huge JSON integers raise OverflowError in `_config_problems.num` | `settings_validation.finite_number` / `check_number`; integer fields via `check_int_range` | PASS: 10**400 in mesh, current, segments, vmax refused with a problem line, no exception, controls unchanged | tests (8 cases), session step 2 |
| 2 | Profile import during validation (not transactional) | `Registry.stage_file` (validate + build check, no registration) and `commit`; `import_file` = stage + commit. Settings loading stages; `load_config` commits only after the whole file passed | PASS: unregistered profile + invalid mode, + 10**400 mesh: refused, registry, selector and controls unchanged; valid file: registered then, selected `user:baecd1619d6e:nominal`, R = 2.385190 ohm | tests, session step 4 |
| 3 | Nested source metadata untyped | `source_problems`: path/sha256/cell/geometry_snapshot text or null, digests 64 lowercase hex, unsaved_edits bool or null | PASS: int path, list path, bad digest, text unsaved_edits refused before `Path(...)` | tests (12 cases), session step 3 |
| 4 | Export freshness not re-checked after the modal file dialog | Probe JSON export and raw / EM / image field exports check again after the dialog returns: same result/field object, then the same guard (`verify_current`; Compare exemption retained) | PASS: geometry edited inside the dialog, all four exports refused, nothing written, result cleared; control without edit writes R = 1.962863 ohm | session steps 5-6 |

- Targeted tests: `tests/test_rc6_settings_validation.py` 30 passed; affected SA-008/SA-009 profile, worker, reporting, GUI-logic tests 125 passed.
- Session: `tools/rc6/gui_session_rc6.py` in KLayout (scripted, not mouse-driven; the save dialog is replaced by a stub that edits the
  layout), `session/session.json`; source layout and profile hashes unchanged. Synthetic baseline R = 1.962863 ohm, identical to C1.

**Not done:** complete regression (needed only before a public rc6), hands-on user acceptance on copies. The Compare exemption
path after the dialog is covered by code (same guard), not exercised in the session.

## GUI hardening (GUI-01..06, assessor decision of 2026-12-06)

Implemented on this branch (local commits, not pushed): see `GUI_HARDENING.md` (report, G1-G12 all PASS in scripted
KLayout sessions), evidence in `gui_session/`, manual procedure in `GUI_MANUAL_ACCEPTANCE.md` (**manual acceptance by the
three project members still PENDING**). Full release regression not run (mandatory at the release gate).
