import json
import shutil
import subprocess
import re
from pathlib import Path
ROOT=Path(Path('/private/tmp/emil-full-cycle-dir.txt').read_text())
REPO=Path('/Users/stefanrossmeier/repos/emil/say-again-mvp')

def collect(args, filename):
 p=subprocess.run(args,cwd=REPO,text=True,capture_output=True,timeout=60)
 (ROOT/filename).write_text(p.stdout+p.stderr)
 return p.returncode

collect(['docker','compose','images','--format','json'],'service-images.json')
collect(['docker','image','inspect','say-again-mvp-evaluator:latest','say-again-mvp-sut:latest','ollama/ollama:latest','--format','{{json .}}'],'image-inspect.jsonl')
collect(['docker','compose','exec','-T','sut','python','-m','pip','freeze'],'sut-dependencies.txt')
collect(['docker','compose','run','--rm','--no-deps','--entrypoint','python','evaluator','-m','pip','freeze'],'evaluator-dependencies.txt')
collect(['docker','compose','exec','-T','ollama','ollama','--version'],'ollama-version.txt')
collect(['docker','compose','exec','-T','ollama','ollama','show','qwen2.5:7b'],'ollama-model.txt')
collect(['docker','compose','logs','--no-color','--timestamps','--since','2026-12-20T09:17:43Z','ollama'],'ollama-inference.log')
manifest=json.loads((ROOT/'run-info.json').read_text())
manifest.pop('scenario',None)
manifest['scenarios']=['de_clear_formal_reschedule','de_train_broken_german_reschedule']
manifest['machine']={'chip':'Apple M4 Pro','physical_memory_gib':48,'docker_memory_bytes':8321150976,'architecture':'arm64','macos':'15.7.4'}
manifest['resource_observation']={'during':'first call','ollama_memory_gib':4.824,'sut_memory_mib':829.4,'ollama_cpu_percent':1363.35,'note':'One observed sample, not peak memory or a benchmark'}
manifest['git_status']={}
for label,repo in [('evaluator',REPO),('sut',REPO.parent/'say-again-sut-mvp')]:
 manifest['git_status'][label]=subprocess.run(['git','status','--short'],cwd=repo,text=True,capture_output=True,check=True).stdout
(ROOT/'run-info.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
scenario_dir=ROOT/'scenarios'
scenario_dir.mkdir(exist_ok=True)
for name in ['de_clear_formal.yaml','de_train_broken_german.yaml']:
 shutil.copy2(REPO/'scenarios'/name,scenario_dir/name)
for run in sorted(ROOT.glob('[0-9][0-9]-*')):
 if not run.is_dir(): continue
 turns=[]
 for line in (run/'evaluator.log').read_text().splitlines():
  m=re.match(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d+) INFO (Client said|SUT said): (.*)',line)
  if m: turns.append({'timestamp_utc':m.group(1),'speaker':'caller' if m.group(2)=='Client said' else 'bot','text':m.group(3)})
 (run/'observed-turns.json').write_text(json.dumps({'source':'Reconstructed from evaluator.log; not a replacement for evaluation.json','turns':turns},ensure_ascii=False,indent=2)+'\n')
print('Collected runtime metadata, dependency versions, model identity, scenario snapshots and observed turns')
