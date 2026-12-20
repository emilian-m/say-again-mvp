import json,sys
from pathlib import Path
from faster_whisper import WhisperModel
from sayagain.appointments import facts
root=Path('/evidence');size=sys.argv[1] if len(sys.argv)>1 else 'base'
model=WhisperModel(size,device='cpu',compute_type='float32',local_files_only=size=='base')
results=[]
for record in json.loads((root/'corpus.json').read_text()):
    expected=facts(record['original_text'])
    for variant in ['numeric','spoken']:
        segments,_=model.transcribe(str(root/record[variant+'_file']),language='de')
        text=''.join(s.text for s in segments).strip()
        actual=facts(text)
        result={'case':record['case'],'variant':variant,'model':size,'transcription':text,
                'dates_match':actual.dates==expected.dates,'times_match':actual.times==expected.times,
                'uncertain':actual.uncertain}
        results.append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
(root/f'comparison-{size}.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
