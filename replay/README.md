# Say-again conversation replay

From the repository root with the project environment active, choose a new output file.

```sh
python -m replay path/to/run --output replay.html
```

Open the file locally and press Play. Select a transcript turn to jump to it.
The HTML contains speech and text. Treat it as sensitive whenever the input is sensitive.

The standalone tool validates evaluation.json against the evaluator's schema v2.
Playback concatenates available mono PCM16 WAV clips in transcript order using
frame counts and sample rates. Browser transitions may add small gaps.
The playback clock excludes inference time. Evaluation timestamps are shown separately.
Captions prefer the synthesis input. The transcript preserves the original text
and delivery state, including generated turns that may never have been sent.
Waveforms show peak amplitudes per clip. Highlighting is per turn.

Only direct, non-symlink WAV filenames using letters, digits, underscores and hyphens
are accepted. Missing, invalid or over-budget clips stay in the transcript.
Limits for local rendering are 500 turns, a 4 MiB report, 32 MiB of PCM, and
8–48 kHz sample rates. No audio paths are fetched.

## Fictional demo and checks

The scripted demo uses Norman and Kristin by default. Pass `--locale de-DE`
for Thorsten and Kerstin. Place the verified caller files in `voices/` and the
receptionist files in `../say-again-sut-mvp/` or specify `--sut-voices DIRECTORY`.
Both model and JSON digests are checked locally. There are no automatic downloads.
Use `--output-dir DIRECTORY` to keep separate demos. Timestamps are synthetic.
The demo performs no evaluation.
The report records scripted provenance. **Scripted Demo** uses scripted times
and indicates that no evaluation ran. **Measured Evaluation** shows recorded
execution status, task outcome and evaluation timestamps, even for partial runs.

The persistent **Synthetic Conversation** label identifies fictional dialogue
in both scripted demos and measured feasibility artifacts. Ordinary local reports
without synthetic provenance do not receive that label. Generated files named
`replay.html` are ignored by Git at any depth. Choose an ignored directory such
as `.artifacts/` for other filenames.
The optional `--demo` flag remains available for other scripted fixtures.
The generator refuses to overwrite an existing HTML file.

```sh
python -m replay.demo
python -m replay .artifacts/replay-demo --output .artifacts/demo.html
python -m unittest discover -s tests -p test_replay.py
node replay/player.test.cjs
```

The optional player test uses the dashboard's installed jsdom with simulated media.
It reads the player template and supplies fictional turns in memory. It runs
independently of the demo files, Piper and any previous HTML export.
For manual verification open the demo offline, start playback, seek across turns,
change speed, pause, restart and confirm that the highlighted speaker and transcript
caption follow the audible clip through the final turn. With a long transcript,
activate a turn using the keyboard and check that focus stays visible as playback
advances. Check for unwanted clock announcements with a screen reader.

## Offline replay and dashboard

Use a sanitized synthetic feasibility export containing `evaluation.json` and
its approved WAVs, or generate the scripted fixture above. The packager reads
the report automatically. It does not sanitize arbitrary recordings or text.
From the repository root with the existing Python and dashboard environments:

```sh
(cd dashboard && npm run build && ./node_modules/.bin/vite build --config vite.offline.ts)
python -m replay.bundle .artifacts/replay-demo --output .artifacts/say-again-demo.html
```

Replace the input directory with the sanitized export for measured results.
Choose a new output filename each time. Open the HTML directly, play through
the last clip or choose **View results**, then use **Back to replay**.
The file contains the dialogue and speech. Share only approved demo material.

Hybrid shows supported task judgments, positive terminal timers and effort
counts. A reported bot turn counts as a verified exchange only when it follows
a sent caller turn and the received pairs reconcile with the reported total.
A judged zero misunderstandings remains zero. Placeholder-only evidence cannot
establish task completion. Missing judgments and failed evaluations remain visible. Illustrations
for unmapped metrics use a separate 250-call cohort. Run filters hide these
illustrations. Measured only excludes that cohort. Simulated only explores it
independently. Scripted playback has no measured evaluation.
The normal dashboard build retains its GitHub Pages base path.
