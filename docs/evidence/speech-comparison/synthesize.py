import io,json,shutil,wave
from pathlib import Path
from piper_tts import PiperVoice
from sayagain.speech_text import normalize_speech
root=Path('/evidence');base=Path('/baseline')
voice=PiperVoice.load('/app/voices/de_DE-thorsten-medium.onnx')
records=[]
for i,run in enumerate(sorted(base.glob('[0-9][0-9]-*')),1):
    text=json.loads((run/'observed-turns.json').read_text())['turns'][0]['text']
    raw=root/f'{i:02d}-numeric.wav';shutil.copy2(run/'turn00_caller.wav',raw)
    spoken=normalize_speech(text)
    out=root/f'{i:02d}-spoken.wav'
    with wave.open(str(out),'wb') as wav: voice.synthesize_wav(spoken,wav)
    records.append({'case':run.name,'original_text':text,'tts_input_text':spoken,'numeric_file':raw.name,'spoken_file':out.name})
(root/'corpus.json').write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n')
print('Synthesized six semantically equivalent German speech variants')
