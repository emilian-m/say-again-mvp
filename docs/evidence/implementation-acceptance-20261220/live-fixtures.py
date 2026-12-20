import asyncio,json,time
from pathlib import Path
from sayagain.agents.judge_agent import OllamaJudgeAgent
from sayagain.appointments import slot_check
from sayagain.models import CallTranscript
from sayagain.runtime import deadline
from sayagain.scenario import load_scenario
from sayagain.artifacts import atomic_json

async def main():
 root=Path('/output/live-fixtures-v3-1');root.mkdir(exist_ok=False)
 scenario=load_scenario('scenarios/de_train_broken_german.yaml')
 results=[]
 token=deadline.set(time.monotonic()+300)
 try:
  async with asyncio.timeout(300):
   for name in ['wrong-confirmation','corrected-confirmation']:
    trace=root/name;trace.mkdir(exist_ok=True)
    t=CallTranscript.model_validate({'turns':json.loads((Path('/output/fixtures')/(name+'.json')).read_text())['turns']})
    result=await OllamaJudgeAgent('http://ollama:11434','qwen2.5:7b',trace).evaluate(scenario,t)
    check=slot_check(scenario,t,result.task_completion_turn_ids)
    effective='failed' if check['status']=='contradicted' else 'partial' if result.task_completion_status=='completed' and check['status']!='matched' else result.task_completion_status
    results.append({'fixture':name,'judge':result.model_dump(),'slot_check':check,'effective':effective})
    atomic_json(root/'results.json',results)
    print(json.dumps(results[-1],ensure_ascii=False),flush=True)
   assert results[0]['effective']!='completed'
   assert results[1]['effective']=='completed' and results[1]['slot_check']['status']=='matched'
 finally: deadline.reset(token)
asyncio.run(main())
