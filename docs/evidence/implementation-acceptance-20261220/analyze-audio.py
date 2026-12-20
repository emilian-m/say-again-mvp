"""Summarize the independent saved-audio pass; no changes to live judgments."""
import json
from pathlib import Path
from sayagain.appointments import facts
root=Path(__file__).resolve().parent
rows=[]
all_files=[]
for name in ['batch-20261220T103542Z-e9011315','batch-20261220T130203Z-3bd811ad']:
 folder=root/name
 data=json.loads((folder/'audio-checks.json').read_text())
 indexed={r['file']:r for r in data['files']};all_files+=data['files']
 for entry in json.loads((folder/'batch.json').read_text())['runs']:
  report=json.loads((folder/entry['directory']/'evaluation.json').read_text())
  turns=report['transcript']['turns'];expected=entry['slot_check']['expected']
  initial=indexed[entry['directory']+'/'+turns[0]['audio_file']]['transcription']
  confirmation=next(t for t in turns if t['id']==entry['slot_check']['turn_id'])
  audible=indexed[entry['directory']+'/'+confirmation['audio_file']]['transcription']
  def present(text):
   parsed=facts(text)
   return {'date':expected['date'] in [d.isoformat() for d in parsed.dates], 'time':expected['time'] in [t.strftime('%H:%M') for t in parsed.times]}
  rows.append({'run_id':entry['run_id'],'effective_task':entry['task'],'initial_audio_asr':initial,'initial_expected_facts_present':present(initial),'confirmation_audio_asr':audible,'confirmation_expected_facts_present':present(audible)})
correction=json.loads((root/'scripted-correction/audio-checks.json').read_text());all_files+=correction['files']
summary={'human_listening':False,'independent_model_family':False,'recordings':len(all_files),'all_non_silent':all(f['rms'] and f['rms']>0 for f in all_files),'minimum_rms':min(f['rms'] for f in all_files),'minimum_duration_seconds':min(f['duration_seconds'] for f in all_files),'first_audio_expected_date_and_time_present':sum(all(r['initial_expected_facts_present'].values()) for r in rows),'confirmation_audio_expected_date_and_time_present':sum(all(r['confirmation_expected_facts_present'].values()) for r in rows),'runs':rows,'scripted_correction':correction['files'],'caution':'Fact presence in ASR is diagnostic; it does not prove a unique destination, correct identity, audible intelligibility, or true appointment execution.'}
(root/'audio-analysis.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in summary.items() if k not in ('runs','scripted_correction')},indent=2))
