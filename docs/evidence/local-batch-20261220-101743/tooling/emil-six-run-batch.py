import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path('/Users/stefanrossmeier/repos/emil/say-again-mvp')
ROOT = Path(Path('/private/tmp/emil-full-cycle-dir.txt').read_text())
DC = ['docker', 'compose']

def command(args, timeout=60):
    p = subprocess.run(args, cwd=REPO, text=True, capture_output=True, timeout=timeout)
    return {'exit_code': p.returncode, 'stdout': p.stdout, 'stderr': p.stderr}

def now():
    return datetime.now(timezone.utc).isoformat()

def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')

ROOT.mkdir(parents=True, exist_ok=True)
manifest = json.loads((ROOT/'run-info.json').read_text())
manifest.update({'purpose':'Six sequential full-cycle local evaluations', 'batch_started_at':now(), 'planned_runs':6, 'max_attempts_per_case':1, 'warmup':'Whisper/voice/FFmpeg prepared; first Qwen request may include model load'})
manifest['images'] = command(DC + ['images', '--format', 'json'])
manifest['models'] = command(DC + ['exec', '-T', 'ollama', 'ollama', 'list'])
save(ROOT/'run-info.json', manifest)
plan = [('clear-formal', 'scenarios/de_clear_formal.yaml'), ('broken-german', 'scenarios/de_train_broken_german.yaml')] * 3
results=[]
for number, (label, scenario) in enumerate(plan, 1):
    run = ROOT / f'{number:02d}-{label}'
    run.mkdir(exist_ok=False)
    started=now()
    name=f'sayagain-batch-{ROOT.name.split("-")[1]}-{number:02d}'
    env=os.environ.copy()
    env.update(OUTPUT_DIR=str(run),CALL_TIMEOUT_SECONDS='900',JUDGE_TIMEOUT_SECONDS='300')
    args=DC + ['--profile','evaluator','run','--rm','--no-deps','--name',name,'evaluator',scenario,'--sut-endpoint','ws://sut:8765','--output-dir','/output']
    save(run/'invocation.json', {'started_at':started,'scenario':scenario,'command':args,'environment_overrides':{k:env[k] for k in ['OUTPUT_DIR','CALL_TIMEOUT_SECONDS','JUDGE_TIMEOUT_SECONDS']}})
    print(f'BEGIN {number}/6 {label}: {run}',flush=True)
    t=time.monotonic()
    watchdog=False
    offset=0
    with (run/'evaluator.log').open('w') as log:
        proc=subprocess.Popen(args,cwd=REPO,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,text=True)
        while proc.poll() is None:
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                pass
            with (run/'evaluator.log').open() as progress:
                progress.seek(offset)
                fresh=progress.read()
                offset=progress.tell()
            if fresh.strip():
                print(f'RUN {number} ({time.monotonic()-t:.0f}s)\n{fresh[-7000:]}',flush=True)
            if time.monotonic()-t > 1500 and proc.poll() is None:
                watchdog=True
                print(f'WATCHDOG stopping {name}',flush=True)
                command(['docker','stop','--time','10',name],timeout=45)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                break
    with (run/'evaluator.log').open() as progress:
        progress.seek(offset)
        fresh=progress.read()
    if fresh.strip():
        print(fresh[-7000:],flush=True)
    report=None
    if (run/'evaluation.json').exists():
        report=json.loads((run/'evaluation.json').read_text())
    result={'run':run.name,'scenario':scenario,'started_at':started,'ended_at':now(),'process_wall_seconds':round(time.monotonic()-t,3),'exit_code':proc.returncode,'watchdog_triggered':watchdog,'report_status':report.get('status') if report else None,'metrics':report.get('metrics') if report else None,'wav_files':sorted(p.name for p in run.glob('*.wav'))}
    save(run/'execution-result.json',result)
    logs=command(DC + ['logs','--no-color','--timestamps','--since',started,'sut'])
    (run/'sut.log').write_text(logs['stdout']+logs['stderr'])
    results.append(result)
    save(ROOT/'batch-results.json',results)
    print('END '+json.dumps(result,ensure_ascii=False),flush=True)
manifest['batch_ended_at']=now()
manifest['finished_runs']=len(results)
save(ROOT/'run-info.json',manifest)
print(f'BATCH FINISHED: {ROOT}',flush=True)
