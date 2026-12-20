import asyncio,json
from pathlib import Path
from sayagain.agents.caller_agent import OllamaCallerAgent
from sayagain.models import CallTranscript,TurnEvent
from sayagain.scenario import load_scenario
from sayagain.artifacts import atomic_json
async def main():
 root=Path('/output/caller-fact-probes-v2-4');root.mkdir(exist_ok=False)
 cases=[
  ('formal-equivalent-clock','de_clear_formal.yaml','Der Termin bei DR. Schneide am 15. Januar 2027 von 9.30 Uhr wurde erfolgreich auf 15 Uhr verschoben.',True),
  ('formal-result','de_clear_formal.yaml','Ihr Termin bei Dr. Schneider am 15. Januar 2027 wird von 9.30 Uhr auf 15 Uhr verschoben.',True),
  ('rescheduling-um','de_train_broken_german.yaml','Der Termin bei Dr. Wagner vom 22. Februar 2027 um 10 Uhr wurde erfolgreich um 13:30 Uhr verschoben.',True),
  ('pending','de_train_broken_german.yaml','Ihr Termin bei Dr. Wagner am 22. Februar 2027 um 13:30 Uhr kann verschoben werden.',False),
  ('wrong-year','de_train_broken_german.yaml','Ihr Termin bei Dr. Wagner am 22. Februar 2007 um 13:30 Uhr ist bestätigt.',False),
 ]
 results=[]
 for name,filename,bot,expected in cases:
  path=root/name;path.mkdir()
  s=load_scenario('scenarios/'+filename)
  caller=f'Bitte meinen Termin bei {s.appointment.doctor} am {s.appointment.requested_date.day}. '+('Januar' if s.appointment.requested_date.month==1 else 'Februar')+f' 2027 auf {s.appointment.requested_time:%H:%M} Uhr verschieben.'
  t=CallTranscript(turns=[TurnEvent(speaker='caller',text=caller,timestamp_ms=0),TurnEvent(speaker='bot',text=bot,timestamp_ms=1)])
  value=await OllamaCallerAgent('http://ollama:11434','qwen2.5:7b',path).next_utterance(s,t)
  results.append({'case':name,'utterance':value,'done':value is None,'expected_done':expected})
  atomic_json(root/'results.json',results);print(json.dumps(results[-1],ensure_ascii=False),flush=True)
 assert all(r['done']==r['expected_done'] for r in results)
asyncio.run(main())
