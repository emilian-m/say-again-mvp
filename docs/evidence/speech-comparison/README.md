# Date/time speech comparison

Six frozen initial caller utterances from the baseline were synthesized again with German spoken-out date/time normalization. `corpus.json` preserves both text forms. `comparison-base.json` and `comparison-small.json` preserve all 24 transcriptions.

Numeric dates lost the year with both models in all six cases. Normalized speech plus Whisper base preserved all six dates/target times but missed one original time. Normalized speech plus Whisper small preserved the explicit dates and all times in six of six cases, so the selected configuration is normalization plus small. These are ASR-supported checks, not human listening or a broad reliability estimate. Original run 02 says 13:00; it is correctly compared to its actual synthesized text rather than silently relabeled to the scenario goal of 13:30.

Source-time ordering in the fact parser was corrected while analyzing the saved base transcriptions, without repeating inference. Baseline recordings remain unchanged.
