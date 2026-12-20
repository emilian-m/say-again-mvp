"""Verify recorded acceptance reports without repeating calls or model judgments."""
import hashlib
import json
from pathlib import Path
from sayagain.models import EvalReport
from sayagain.appointments import facts

root = Path(__file__).resolve().parent
batches = ['batch-20261220T103542Z-e9011315', 'batch-20261220T130203Z-3bd811ad']
results = []
for name in batches:
    directory = root / name
    summary = json.loads((directory / 'batch.json').read_text())
    assert summary['status'] == 'completed' and len(summary['runs']) == 6
    for entry in summary['runs']:
        folder = directory / entry['directory']
        report = EvalReport.model_validate_json((folder / 'evaluation.json').read_text())
        assert report.status == 'completed' and report.metrics.task_completion_status is not None
        assert len({t.id for t in report.transcript.turns}) == len(report.transcript.turns)
        for turn in report.transcript.turns:
            assert turn.audio_file and (folder / turn.audio_file).is_file()
        assert len(list(folder.glob('*.wav'))) == len(report.transcript.turns)
        assert len(list(folder.glob('models/judge-*.json'))) >= 1
        check = report.metrics.slot_check
        assert report.metrics.task_completion_status != 'completed' or check['status'] == 'matched'
        initial = report.transcript.turns[0]
        observed = facts(initial.sut_transcription or '')
        scenario = json.loads((folder / 'scenario.json').read_text())
        appointment = scenario['appointment']
        dates = [d.isoformat() for d in observed.dates]
        times = [t.strftime('%H:%M') for t in observed.times]
        record = {
            'run_id': report.run_id,
            'task': report.metrics.task_completion_status,
            'initial_sut_date_preserved': appointment['requested_date'] in dates,
            'initial_sut_target_time_preserved': appointment['requested_time'][:5] in times,
            'audio_files': len(report.transcript.turns),
            'model_statistics': report.model_statistics,
        }
        assert record['initial_sut_date_preserved'] and record['initial_sut_target_time_preserved']
        results.append(record)
baseline = root.parent / 'local-batch-20261220-101743'
if not baseline.is_dir():
    baseline = root.parents[1] / 'docs/evidence/local-batch-20261220-101743'
checked = 0
for line in (baseline / 'checksums.sha256').read_text().splitlines():
    expected, relative = line.split('  ', 1)
    assert hashlib.sha256((baseline / relative).read_bytes()).hexdigest() == expected
    checked += 1
output = {'verified_reports': len(results), 'unchanged_baseline_files': checked, 'runs': results}
(root / 'verification.json').write_text(json.dumps(output, indent=2) + '\n')
print(json.dumps(output, indent=2))
