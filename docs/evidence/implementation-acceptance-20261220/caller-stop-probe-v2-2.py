import asyncio,json
from pathlib import Path
from sayagain.agents.caller_agent import OllamaCallerAgent
from sayagain.models import CallTranscript
from sayagain.scenario import load_scenario
from sayagain.artifacts import atomic_json
async def main():
 root=Path('/output/caller-stop-v2-2');root.mkdir(exist_ok=False)
 report=json.loads(next(Path('/output/batch-20261220T100331Z-a3104fba').glob('*/evaluation.json')).read_text())
 t=CallTranscript.model_validate({'turns':report['transcript']['turns'][:2]})
 result=await OllamaCallerAgent('http://ollama:11434','qwen2.5:7b',root).next_utterance(load_scenario('scenarios/de_clear_formal.yaml'),t)
 atomic_json(root/'result.json',{'utterance':result,'done':result is None})
 print(result,flush=True)
asyncio.run(main())
