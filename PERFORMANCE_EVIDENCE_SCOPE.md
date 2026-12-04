# Performance evidence scope

This candidate contains the approved aggregate scope in [the PoC report](POC_REPORT.md), [the workflow comparison](GOOGLE_VS_OUR_WORKFLOW.md), and the H.264 and MPEG-2 summary tables linked from the PoC report. The historical observations and per-run receipts remain in their original controlled release records.

| Evidence set | Available here | Reproduction |
| --- | --- | --- |
| Original three-arm FFmpeg H.264 comparison | Approved aggregate timings, memory, placement and validation results | Historical raw samples remain internal. The two workflows can be rebuilt from source and compared on a newly authorized board. |
| Five-arm H.264 collector/generator comparison | Approved aggregate effects, confidence intervals and limitations in the reports | Internal summary evidence only. The original board records, detailed analysis, artifact receipts, Orderfiles and experiment media remain internal. |
| Earlier MPEG-2 comparison | Approved aggregate static and performance findings, including regressions | Historical raw samples and receipts remain internal. |
| Local candidate smoke validation | A summary of the completed validation | Its raw samples, generated binaries and receipts remain internal. |
| Public candidate workflows | Complete source, synthetic input fixtures and offline unit tests | Rebuild from empty GBS directories as documented. Analyze a newly collected run with `benchmark/dual-h264.py analyze --output <run-directory>`. The analysis command can run offline with the three required files produced by that run. |

An independently captured run measures its own environment and profiles. The package has no raw observations for byte-for-byte recomputation of the historical performance comparisons. See the [intranet execution guide](INTRANET_EXECUTION_GUIDE.md) for the live workflow and offline analysis commands.
