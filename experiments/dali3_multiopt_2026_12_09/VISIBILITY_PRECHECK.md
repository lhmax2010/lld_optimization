# Dali3 default visibility Candidate: stopped before build

**NOT_APPLICABLE for the prepared `-fvisibility=hidden` Candidate.** The actual saved Baseline Clang `execve` trace has 454 project object compile invocations across the core, GLES, Vulkan, application, and plugin targets. All 454 already include `-fvisibility=hidden`; none lack it. A representative core command has `-fvisibility-inlines-hidden` followed by `-fvisibility=hidden` supplied by the existing build. The prepared spec diff would add another copy of the same option, so it does not test a new visibility optimization.

The redundant Candidate will not be built or counted as a failed optimization. The spec diff is retained as the audit trail. More selective changes to public exports would require a separate ABI design and consumer check; this task does not make them. `object_visibility/results.json` and `run.py` contain the bounded command-count evidence. Full build argv remain local.
