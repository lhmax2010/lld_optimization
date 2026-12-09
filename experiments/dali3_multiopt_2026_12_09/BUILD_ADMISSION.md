# Dali3 Candidate build admission

The user authorized normal system authentication for the previously prepared isolated GBS build. The authentication prompt completed and `retry_candidates.sh` launched the controlled batch process. Its entry recorded UID 0 in a private user namespace and a private mount namespace; the ARM binfmt handler was restored only inside that namespace from the pinned snapshot RPM. Candidate outputs are written under the current workspace. The host's toolchain, binfmt registration and system configuration were not changed by this build entry.

No password, token or authentication transcript was saved. Local process admission evidence is retained as `authorization-evidence.json`; only this redacted statement is published. The batch paused after each RPM build for size/ABI review and then completed all three independent builds with exit status 0. The isolated build session exited after Outliner analysis; no further GBS build remains active.
