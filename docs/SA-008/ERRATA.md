# SA-008 errata (final academic delivery)

These are corrections to SA-008 documents raised in the Scientific Assessor's acceptance review.
- **Unchanged:** the accepted report `docs/SA-008/REPORT.md` and the evidence files. Both stay as reviewed, at tag
  `sa008-implementation` (`38763aa`).
- **Corrected directly:** the current user documents. Each is listed here.

| # | Location | As delivered | Correction | Effect on results |
|---|---|---|---|---|
| E1 | `REPORT.md` s.4 ("15 raw grabs") | 15 | **14** raw screenshots: `00`–`12` plus `10b`. The earlier `07_footprint_mismatch.png` was replaced by `07_footprint_conformity.png` after addendum A3 and is no longer in the tagged tree. | none |
| E2 | `evidence/test_b_cross_section_after.json`, field `P2.note` | "the annulus terminals fail the footprint gate, so the field is a labelled diagnostic-only solution" | Outdated after addendum A2. The annulus terminals **conform** at all three mesh levels (`extraction_status` OK in the same file; `test_c_footprint_after.json` worst symmetric difference ≤ 1.3e-6), so the P2 field is a release-valid solution. The JSON is kept unchanged as evidence; the generator text is corrected (`tools/sa008/fc1_cross_section.py`). | none: the P2 numbers are unchanged (finest partial-chord error 0.095 %) |
| E3 | `RELEASE_NOTES.md`, F-C1 bullets | "Every interval ends on the conductor boundary **and the cut separates the conductor**"; "PARTIAL **or NOT_SEPARATING** cut" | Corrected to the accepted rule (addendum A2, implemented code). COMPLETE: every interval ends on the conductor boundary and coverage equals the chord; separation is not required and is reported as `separating`. PARTIAL: a ruler end inside the metal. The status NOT_SEPARATING does not exist. F-C2 root-cause and contraction-group text completed. | none: documentation only |
| E4 | `USER_GUIDE.md` s.0 | `powershell ... -File tools\sa008resh_launch.ps1` (a form-feed character had replaced `\f`) | `powershell -ExecutionPolicy Bypass -File tools\sa008\fresh_launch.ps1 -Interactive` | none |
| E5 | `DEMO_GUIDE.md` | references checked one by one (`evidence/demo_reference_check.json`) | Corrected references are listed in that record. | none |
| E6 | commit `fa4ce51` (final-delivery work, after the tag) | 11 raw screenshots in that commit were corrupted by a line-ending helper that treated PNG files as text | The helper now skips binary files (`tools/sa008/fix_eol.py`); the screenshots were regenerated from the real GUI in the next commit and verified (PNG signature and IEND chunk). The tagged `sa008-implementation` screenshots were never affected. | none |

Revision distinctions are unchanged:
- `sa008-implementation` = accepted SA-008 implementation (`38763aa`);
- `sa007-implementation` = `cfe2f4f`;
- `sa006-implementation` = `4d60c3b`.

The final-delivery commits come after `38763aa` on branch `sa008-release`. Their revision is given in `docs/DELIVERY.md`.
