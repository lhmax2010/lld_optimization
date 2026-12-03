# Validator v0a acceptance

> 公开归档版。证据范围见[归档说明](../../../../PUBLIC_ARCHIVE.md)。

| Case | Result | Evidence scope | Assertion |
|---|---|---|---|
| V01 | PASS | retained Native/ThinLTO A/B + derived text | Both A/B layouts and missing diagnostics agree. Duplicate/inline comment and boundary checks exercised offline. |
| V02 | PASS | retained promotion A/B and FFmpeg debuginfo + rank unit test | Exact promotion moves. Bare name warned. Two real STB_LOCAL definitions retained; equal ranks excluded. |
| V05 | PASS | retained ELF alias negative + derived map/log positive | Address alone stays unknown for ICF. Explicit fold + two map names produces one section at earliest rank. |
| V09 | PASS | retained argv/help + derived flag-order cases | Default/override/BP selection evidence checked. Residual graph effect and CDSort ranks remain UNKNOWN. |
| V11 | PASS | retained map, final ELF, object + derived ISD receipt | Unknown without receipt. Two known ISDs compare one intra-domain pair. ET_REL and .init/.fini excluded. |
| V13 | PASS | retained matched/foreign debuginfo + manifest negatives | Build ID and debuglink validated on positive pair. Mismatched pair, expected ID, bad hash and empty list block. |
| REPRO | PASS | fresh CLI subprocesses | 14 manifests x two replays, 42 distinct files byte-identical. |
