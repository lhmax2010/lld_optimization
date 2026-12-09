# Dali3 Candidate build admission

The user authorized normal system authentication for the previously prepared isolated GBS build. The authentication prompt completed and `retry_candidates.sh` launched the controlled batch process. Its entry recorded UID 0 in a private user namespace and a private mount namespace; the ARM binfmt handler was restored only inside that namespace from the pinned snapshot RPM. Candidate outputs are written under the current workspace. The host's toolchain, binfmt registration and system configuration were not changed by this build entry.

No password, token or authentication transcript was saved. Local process admission evidence is retained as `authorization-evidence.json`; only this redacted statement is published. The batch pauses after each RPM build so that its ABI and size results can be reviewed before the next independent Candidate starts.
