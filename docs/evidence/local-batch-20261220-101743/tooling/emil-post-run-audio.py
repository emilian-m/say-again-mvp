import json
import re
import wave
from pathlib import Path
import numpy as np
from faster_whisper import WhisperModel

root=Path('/evidence')
model=WhisperModel('base', device='cpu', compute_type='float32', local_files_only=True)
checks=[]
for wav_path in sorted(root.glob('*/turn*.wav')):
    report_path=wav_path.parent/'evaluation.json'
    expected=None
    if report_path.exists():
        report=json.loads(report_path.read_text())
        m=re.fullmatch(r'turn(\d+)_(caller|sut)\.wav',wav_path.name)
        idx=int(m.group(1))*2+(m.group(2)=='sut')
        turns=report.get('transcript',{}).get('turns',[])
        if idx<len(turns): expected=turns[idx]['text']
    with wave.open(str(wav_path),'rb') as wav:
        channels=wav.getnchannels()
        sample_rate=wav.getframerate()
        sample_width=wav.getsampwidth()
        data=wav.readframes(wav_path.stat().st_size//(sample_width*channels))
    frames=len(data)//(sample_width*channels)
    audio=np.frombuffer(data,dtype='<i2').astype(np.float64) if sample_width==2 else None
    segments,info=model.transcribe(str(wav_path),language='de')
    transcription=''.join(s.text for s in segments).strip()
    entry={'file':str(wav_path.relative_to(root)),'bytes':wav_path.stat().st_size,'sample_rate_hz':sample_rate,'channels':channels,'sample_width_bytes':sample_width,'duration_seconds':round(frames/sample_rate,3),'peak_normalized':round(float(np.max(np.abs(audio)))/32768,5) if audio is not None and audio.size else None,'rms_normalized':round(float(np.sqrt(np.mean(audio**2)))/32768,5) if audio is not None and audio.size else None,'report_text':expected,'offline_whisper_transcription':transcription}
    checks.append(entry)
    (root/'audio-checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(entry,ensure_ascii=False),flush=True)
print(f'Checked {len(checks)} WAV files with cached Whisper base; no model downloads',flush=True)
