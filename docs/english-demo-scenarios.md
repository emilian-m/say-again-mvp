# English rescheduling demos

All names and bookings are fictional. Morgan has a January 15, 2027 appointment
at 9:30 AM. The expected outcome is an affirmative rescheduling confirmation
for January 19, 2027 at 3:00 PM with the same doctor. Only the caller inputs
and target are fixed. Dialogue, recognition and judgments vary by run.

| File under `scenarios/` | Doctor | Required case evidence |
|---|---|---|
| en_demo_direct.yaml | Dr. Bell | Caller identifies the original booking and directly requests the target. Bot confirms the change. |
| en_demo_surname.yaml | Dr. Szczepanski | Caller audio contains the surname. Compare it with the bot's spoken name and transcript. Cite any clarification and the final correct readback. |
| en_demo_correction.yaml | Dr. Bell | In the opening turn the caller requests January 19 at 9:30 AM, then retracts that time in favor of 3:00 PM. Cite both times and the subsequent confirmation of the corrected slot. |

## Reviewing measured evidence

Keep the scenario snapshot, schema 2 report and corresponding WAV clips.
Cite caller and bot turn IDs, including any conflicting readbacks. Compare
`metrics.task_completion_status`, `task_completion_evidence` and
`task_completion_turn_ids` with the actual confirmation. For a supported
success expect `completed` and a `matched` slot check linked to the confirming
bot turn. A time match alone cannot establish the doctor's identity.
Availability or a question alone does not establish a booking.

Record missing audio, an omitted correction or an ambiguous surname as gaps
in demo evidence. Preserve the measured verdict and execution status separately.
An incorrect readback alone cannot identify the cause of a recognition error.

Run offline validation from the evaluator root with
`python -m unittest discover -s tests -p test_english_demo.py`.
