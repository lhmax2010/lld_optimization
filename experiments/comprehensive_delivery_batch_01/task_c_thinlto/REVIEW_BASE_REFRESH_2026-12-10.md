# ThinLTO default-off review base refresh — 2026-12-10

**PASS for local review-base compatibility; no upstream change submitted.** Read-only Gerrit `scm/meta/qb` master moved from `17ee556f21f4eaa86b5c4917e95b7dd03d4e1d47` to `998eedd77ef12a315d51681a5329a6f332045065`. The intervening 12 changed paths are candidate snapshots, snapshot metadata and manifests; neither Base nor Unified `project_config` changed.

| Config | SHA-256 at new HEAD | Relative to prior reviewed content |
|---|---|---|
| `TIZEN/Tizen/Tizen-Base-Toolchain/project_config` | `fe00ccfb48579b473a9995d6d83682700b6b750029ac4bcb31cd26d9190ffc35` | Identical |
| `TIZEN/Tizen/Tizen-Unified-Toolchain/project_config` | `a5abe9c7a6dcf2909799e6bbc6cca6349c2fe94d9cf74132db74eebc30f34086` | Identical |

The saved `base-default-off.patch` SHA-256 remains `2e5448d68465ad8bbf8c7c683d0ef838f00fadfccf2d2fe3d19a02e9ba9a21cf`. `git apply --check` succeeded against a detached worktree at the new master; after application, `git diff --check` also succeeded. The existing `validate_macros.py` was run against that patched Base config and the unchanged Unified config using the previously admitted read-only GBS root: **16/16 macro combinations passed**. The original script and old evidence were not changed; its refreshed raw matrix is retained in the local workspace, while the public result is [the 16-case summary](REVIEW_BASE_REFRESH_16_CASES.json).

Commands used, with local checkout paths omitted:

```sh
GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=5' git ls-remote ssh://review.tizen.org:29418/scm/meta/qb refs/heads/master
git fetch gerrit refs/heads/master
git diff --name-only 17ee556f21f4eaa86b5c4917e95b7dd03d4e1d47 FETCH_HEAD
git apply --check base-default-off.patch
git apply base-default-off.patch
git diff --check
```

The Base default-off review may be refreshed to this master after owner inspection. Unified experiment enablement remains separately blocked by package opt-outs and ABI gates; no QuickBuild was started. No RPM byte identity or product ABI claim follows from the macro matrix.
