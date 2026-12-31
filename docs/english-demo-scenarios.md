# English rescheduling demos

All bookings are fictional. The expected outcome is explicit confirmation of
the requested slot with the same doctor. Dates are in 2027. Dialogue and
judgments vary by run.

| Scenario file | Doctor | Original → requested | Required evidence |
|---|---|---|---|
| en_demo_direct.yaml | Dr. Bell | January 15, 9:30 AM → January 19, 3 PM | Direct request and confirmation of the new date and time. |
| en_demo_surname.yaml | Dr. Szczepanski | March 8, 10 AM → March 8, 3 PM | Compare the spoken surname and transcript. Cite any clarification and the final readback. |
| en_demo_correction.yaml | Dr. Bell | March 8, 9:30 AM → April 6, 3 PM | The caller initially requests April 6 at 9:30 AM and corrects it to 3 PM in the opening turn. Cite both times and the final confirmation. |
| en_train_hesitant_english.yaml | Dr. Wagner | March 8, 10 AM → March 8, 3 PM | Cite the hesitant request, any clarification and the final readback. |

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
