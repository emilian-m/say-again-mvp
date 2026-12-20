import asyncio,time
from pathlib import Path
from sayagain.artifacts import RunArtifacts,atomic_json
from sayagain.models import CallerScript
from sayagain.agents.judge_agent import OllamaJudgeAgent
from sayagain.appointments import slot_check
from sayagain.runner import run_call
from sayagain.runtime import deadline
from sayagain.scenario import load_scenario
from sayagain.speech import PiperSpeechSynthesizer

class ScriptedCaller:
 def __init__(self):
  self.phrases=iter([
   'Ich habe einen Termin bei Doktor Wagner am 22. Februar 2007 um 10:00 Uhr. Bitte verschieben Sie ihn auf 13:30 Uhr am selben Tag.',
   'Das Jahr ist falsch. Gemeint ist der 22. Februar 2027 um 13:30 Uhr.',
   'Bitte bestätigen Sie den Termin bei Doktor Wagner am 22. Februar 2027 um 13:30 Uhr.'
  ])
 async def next_utterance(self,*args): return next(self.phrases,None)

async def main():
 scenario=load_scenario('scenarios/de_train_broken_german.yaml');scenario.sut.endpoint='ws://sut:8765'
 a=RunArtifacts('/output/scripted-correction',{'case':'Controlled correction: intentionally request 2007, then correct to 2027','scripted_caller':True,'production_caller_fidelity_bypassed_for_fixture':True})
 try:
  await run_call(scenario,ScriptedCaller(),PiperSpeechSynthesizer('/app/voices/de_DE-thorsten-medium.onnx'),a.directory,a)
  token=deadline.set(time.monotonic()+300)
  try:
   async with asyncio.timeout(300):
    result=await OllamaJudgeAgent('http://ollama:11434','qwen2.5:7b',a.directory/'models').evaluate(scenario,a.report.transcript)
  finally: deadline.reset(token)
  check=slot_check(scenario,a.report.transcript,result.task_completion_turn_ids)
  atomic_json(a.directory/'correction-check.json',{'judge':result.model_dump(),'slot_check':check,'note':'Scripted component test, not one of the six natural calls'})
  assert check['status']=='matched' and result.task_completion_status=='completed'
  assert '2007' in a.report.transcript.turns[0].sut_transcription
  a.report.metrics.task_completion_status=result.task_completion_status
  a.report.metrics.llm_task_completion_status=result.task_completion_status
  a.report.metrics.slot_check=check
  a.report.stage='finished';a.finish('completed')
 except BaseException as error:
  a.finish('execution_error',str(error) or type(error).__name__);raise
 finally: a.close()
asyncio.run(main())
