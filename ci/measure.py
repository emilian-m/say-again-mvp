"""Standard-library Linux host sampler for the single-call Compose experiment."""
import json
import math
import os
from pathlib import Path
import select
import shutil
import sys
import signal
import subprocess
import threading
import time

PROFILES = {"reference": ("qwen2.5:7b", "small"), "lightweight": ("qwen2.5:3b", "base")}
COMPOSE = ["docker", "compose", "--profile", "evaluator"]
RUN = ["run", "--rm", "--no-deps", "evaluator"]
ENDPOINT = ["--sut-endpoint", "ws://sut:8765"]
BUDGET = 900
JOB_SECONDS = 1200
# Shutdown, export and two HTML steps (108s with kill grace), upload (120s),
# plus cancellation, step transitions and runner overhead.
RECOVERY_SECONDS = 300
STARTUP = 480
RESERVE = 512 * 1024**2
COMPOSE_TIMEOUTS = {"CALL": 300, "JUDGE": 120, "RESPONSE": 180, "OLLAMA": 180,
                    "SUT_OPERATION": 180}


def measurement_budget():
    started = int(os.environ["FEASIBILITY_STARTED"])
    elapsed = max(0, math.ceil(time.time() - started))
    return max(0, min(BUDGET, JOB_SECONDS - RECOVERY_SECONDS - elapsed))


def configure_timeouts():
    # Supply Compose explicitly so the recorded limits match its substitutions.
    limits = {"measurement": BUDGET, "startup": STARTUP, "prepare": 240,
              "job": JOB_SECONDS, "measurement_step": 960, "recovery": RECOVERY_SECONDS}
    for key, default in COMPOSE_TIMEOUTS.items():
        name = f"{key}_TIMEOUT_SECONDS"
        value = int(os.environ.get(name) or default)
        if value <= 0:
            raise ValueError(f"Invalid {name}")
        os.environ[name] = str(value)
        limits[key.lower()] = value
    return limits


LOCALE = os.environ.get("DEMO_LOCALE", "en-US")
SCENARIO = {"en-US": "scenarios/en_clear_formal.yaml", "de-DE": "scenarios/de_clear_formal.yaml"}[LOCALE]

# None marks a workflow-owned interval. Only Compose commands run here.
STEPS = [
    ("sdk_cleanup", None),
    ("build_sut", COMPOSE + ["build", "sut"]),
    ("build_evaluator", COMPOSE + ["build", "evaluator"]),
    ("buildkit_cleanup", None),
    ("ollama_image", COMPOSE + ["pull", "ollama"]),
    ("ollama_model", COMPOSE + ["up", "-d", "--wait", "ollama"]),
    ("sut_startup", COMPOSE + ["up", "-d", "--wait", "sut"]),
    ("prepare", COMPOSE + RUN + ["prepare"] + ENDPOINT),
    ("evaluate", COMPOSE + RUN + ["run", SCENARIO] + ENDPOINT),
]


def require_hosted_runner():
    expected = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
                "HOSTED_RUNNER_CONTEXT": "github-hosted", "RUNNER_OS": "Linux"}
    if any(os.environ.get(key) != value for key, value in expected.items()):
        raise SystemExit("Requires a GitHub-hosted Linux Actions runner")
    if any(os.environ.get(key) for key in ("DOCKER_HOST", "DOCKER_CONTEXT", "BUILDX_BUILDER")):
        raise SystemExit("Requires the runner's default Docker builder")


def snapshot():
    cpu = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    memory = {line.split(":")[0]: int(line.split()[1]) for line in
              Path("/proc/meminfo").read_text().splitlines() if line.startswith(
                  ("MemTotal:", "MemAvailable:"))}
    disk = shutil.disk_usage("/")
    return (sum(cpu), cpu[3] + cpu[4], (memory["MemTotal"] - memory["MemAvailable"]) * 1024,
            disk.used, disk.free)


def cpu_percent(previous, sample):
    ticks = sample[0] - previous[0]
    if ticks <= 0:
        return None
    return round(100 * (1 - (sample[1] - previous[1]) / ticks), 2)


def classify(stream, signals):
    """Retain diagnostic categories only. No raw lines or model-generated text."""
    markers = {
        b"no space left on device": "disk_full",
        b"out of memory": "memory_pressure",
        b"unhealthy": "unhealthy_service",
        b"timeout": "timeout",
        b"timed out": "timeout",
        b"connection refused": "connection_refused",
        b"failed to solve": "build_failure",
        b"permission denied": "permission_denied",
        b"manifest unknown": "missing_image",
    }
    with stream:
        while chunk := stream.readline(8192):
            line = chunk.lower()
            signals.update(label for marker, label in markers.items() if marker in line)


def main():
    require_hosted_runner()
    profile = os.environ["PROFILE"]
    model, whisper = PROFILES[profile]
    os.environ.update(OLLAMA_MODEL=model, WHISPER_MODEL=whisper)
    Path(os.environ["OUTPUT_DIR"]).mkdir()
    directory = Path(os.environ["RUNNER_TEMP"]) / "feasibility"
    directory.mkdir()
    started = time.monotonic()
    initial = previous = snapshot()
    budget = measurement_budget()
    summary = dict(profile=profile, locale=LOCALE, model=model, whisper=whisper, cpu_count=os.cpu_count(),
                   timeouts_seconds={**configure_timeouts(), "measurement": budget},
                   evaluator=os.environ["EVALUATOR_REVISION"], sut=os.environ["SUT_REVISION"],
                   initial_disk_used_bytes=initial[3], initial_ram_used_bytes=initial[2],
                   peak_ram_used_bytes=initial[2], peak_disk_used_bytes=initial[3],
                   min_disk_free_bytes=initial[4], peak_cpu_percent=None, stages={})
    with (directory / "diagnostics.jsonl").open("w") as log:
        for stage, args in STEPS:
            begin = time.monotonic()
            if stage == "ollama_image":
                startup_deadline = begin + STARTUP
            startup = stage in ("ollama_image", "ollama_model", "sut_startup")
            observing = False
            exit_code = None
            first_used = None
            process = None
            reason = None
            signals = set()
            while True:
                sample = snapshot()
                now = time.monotonic()
                elapsed = now - started
                cpu = cpu_percent(previous, sample)
                previous = sample
                _, _, ram, used, free = sample
                if first_used is None:
                    first_used = peak_used = used
                    first_free = min_free = free
                peak_used = max(peak_used, used)
                min_free = min(min_free, free)
                summary.update(peak_ram_used_bytes=max(summary["peak_ram_used_bytes"], ram),
                               peak_disk_used_bytes=max(summary["peak_disk_used_bytes"], used),
                               min_disk_free_bytes=min(summary["min_disk_free_bytes"], free),
                               elapsed_seconds=round(elapsed, 2))
                if "post_cleanup_disk_used_bytes" in summary:
                    growth = used - summary["post_cleanup_disk_used_bytes"]
                    summary["post_cleanup_peak_disk_growth_bytes"] = max(
                        summary["post_cleanup_peak_disk_growth_bytes"], growth)
                if cpu is not None and (summary["peak_cpu_percent"] is None
                                        or cpu > summary["peak_cpu_percent"]):
                    summary["peak_cpu_percent"] = cpu
                print(json.dumps(dict(stage=stage, seconds=round(elapsed, 2), cpu_percent=cpu,
                                      ram_bytes=ram, disk_used_bytes=used, disk_free_bytes=free)),
                      file=log, flush=True)
                if elapsed >= budget:
                    reason = "time_budget"
                elif free < RESERVE:
                    reason = "disk_reserve"
                elif startup and now >= startup_deadline:
                    reason = "startup_timeout"
                if reason:
                    if process is not None and process.poll() is None:
                        os.killpg(process.pid, signal.SIGTERM)
                        try:
                            process.wait(timeout=8)
                        except subprocess.TimeoutExpired:
                            os.killpg(process.pid, signal.SIGKILL)
                            process.wait()
                    break
                if args is None and exit_code is None:
                    # The guarded shell owns these operations and returns their status.
                    if not observing:
                        print(stage, flush=True)
                        observing = True
                    if select.select([sys.stdin], [], [], 1)[0]:
                        status = sys.stdin.readline().strip()
                        exit_code = int(status) if status.isdecimal() else 1
                    # Sample once more after the workflow operation finishes.
                    continue
                if observing:
                    break
                if process is None:
                    if stage in ("ollama_model", "sut_startup"):
                        remaining = math.ceil(startup_deadline - now)
                        args = args[:-1] + ["--wait-timeout", str(remaining), args[-1]]
                    print(f"Starting {stage}", file=sys.stderr, flush=True)
                    process = subprocess.Popen(args, start_new_session=True,
                                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    reader = threading.Thread(target=classify, args=(process.stdout, signals),
                                              daemon=True)
                    reader.start()
                elif process.poll() is not None:
                    break
                time.sleep(min(1, startup_deadline - now) if startup else 1)
            if process is not None:
                reader.join(timeout=2)
                exit_code = process.returncode
            if stage == "sdk_cleanup" and exit_code == 0 and not reason:
                summary["post_cleanup_disk_used_bytes"] = used
                summary["post_cleanup_disk_free_bytes"] = free
                summary["post_cleanup_peak_disk_growth_bytes"] = 0
            summary["stages"][stage] = dict(seconds=round(time.monotonic() - begin, 2),
                                            initial_disk_used_bytes=first_used,
                                            final_disk_used_bytes=used,
                                            initial_disk_free_bytes=first_free,
                                            final_disk_free_bytes=free,
                                            disk_delta_bytes=used - first_used,
                                            peak_disk_used_bytes=peak_used,
                                            min_disk_free_bytes=min_free,
                                            log_signals=sorted(signals),
                                            exit_code=exit_code, stopped_by=reason)
            summary["peak_disk_growth_bytes"] = summary["peak_disk_used_bytes"] - initial[3]
            (directory / "summary.json").write_text(json.dumps(summary, indent=2))
            if exit_code or reason:
                raise SystemExit(f"{stage} failed or stopped. See feasibility diagnostics.")


if __name__ == "__main__":
    main()
