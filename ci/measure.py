"""Standard-library Linux host sampler for the single-call Compose experiment."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import threading
import time

PROFILES = {"reference": ("qwen2.5:7b", "small"), "lightweight": ("qwen2.5:3b", "base")}
COMPOSE = ["docker", "compose", "--profile", "evaluator"]
RUN = ["run", "--rm", "--no-deps", "evaluator"]
ENDPOINT = ["--sut-endpoint", "ws://sut:8765"]
BUDGET = 900
STARTUP = 480
RESERVE = 512 * 1024**2
COMPOSE_TIMEOUTS = {"CALL": 300, "JUDGE": 120, "RESPONSE": 180, "OLLAMA": 180,
                    "SUT_OPERATION": 180}


def configure_timeouts():
    # Supply Compose explicitly so the recorded limits match its substitutions.
    limits = {"measurement": BUDGET, "startup": STARTUP, "prepare": 240,
              "job": 1200, "measurement_step": 960}
    for key, default in COMPOSE_TIMEOUTS.items():
        name = f"{key}_TIMEOUT_SECONDS"
        value = int(os.environ.get(name) or default)
        if value <= 0:
            raise ValueError(f"Invalid {name}")
        os.environ[name] = str(value)
        limits[key.lower()] = value
    return limits


STEPS = [
    ("build", ["build", "sut", "evaluator"]),
    ("startup", ["up", "-d", "--wait", "--wait-timeout", str(STARTUP), "sut"]),
    ("prepare", RUN + ["prepare"] + ENDPOINT),
    ("evaluate", RUN + ["run", "scenarios/de_clear_formal.yaml"] + ENDPOINT),
]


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
    profile = os.environ["PROFILE"]
    model, whisper = PROFILES[profile]
    os.environ.update(OLLAMA_MODEL=model, WHISPER_MODEL=whisper)
    Path(os.environ["OUTPUT_DIR"]).mkdir()
    directory = Path(os.environ["RUNNER_TEMP"]) / "feasibility"
    directory.mkdir()
    started = time.monotonic()
    initial = previous = snapshot()
    summary = dict(profile=profile, model=model, whisper=whisper, cpu_count=os.cpu_count(),
                   timeouts_seconds=configure_timeouts(),
                   evaluator=os.environ["EVALUATOR_REVISION"], sut=os.environ["SUT_REVISION"],
                   initial_disk_used_bytes=initial[3], initial_ram_used_bytes=initial[2],
                   peak_ram_used_bytes=initial[2], peak_disk_used_bytes=initial[3],
                   min_disk_free_bytes=initial[4], peak_cpu_percent=None, stages={})
    with (directory / "diagnostics.jsonl").open("w") as log:
        for stage, args in STEPS:
            begin = time.monotonic()
            process = None
            reason = None
            signals = set()
            while True:
                sample = snapshot()
                elapsed = time.monotonic() - started
                cpu = cpu_percent(previous, sample)
                previous = sample
                _, _, ram, used, free = sample
                summary.update(peak_ram_used_bytes=max(summary["peak_ram_used_bytes"], ram),
                               peak_disk_used_bytes=max(summary["peak_disk_used_bytes"], used),
                               min_disk_free_bytes=min(summary["min_disk_free_bytes"], free),
                               elapsed_seconds=round(elapsed, 2))
                if cpu is not None and (summary["peak_cpu_percent"] is None
                                        or cpu > summary["peak_cpu_percent"]):
                    summary["peak_cpu_percent"] = cpu
                print(json.dumps(dict(stage=stage, seconds=round(elapsed, 2), cpu_percent=cpu,
                                      ram_bytes=ram, disk_used_bytes=used, disk_free_bytes=free)),
                      file=log, flush=True)
                if elapsed >= BUDGET or free < RESERVE:
                    reason = "time_budget" if elapsed >= BUDGET else "disk_reserve"
                    if process is not None and process.poll() is None:
                        os.killpg(process.pid, signal.SIGTERM)
                        try:
                            process.wait(timeout=8)
                        except subprocess.TimeoutExpired:
                            os.killpg(process.pid, signal.SIGKILL)
                            process.wait()
                    break
                if process is None:
                    print(f"Starting {stage}", flush=True)
                    process = subprocess.Popen(COMPOSE + args, start_new_session=True,
                                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    reader = threading.Thread(target=classify, args=(process.stdout, signals),
                                              daemon=True)
                    reader.start()
                elif process.poll() is not None:
                    break
                time.sleep(1)
            if process is not None:
                reader.join(timeout=2)
            exit_code = process.returncode if process is not None else None
            summary["stages"][stage] = dict(seconds=round(time.monotonic() - begin, 2),
                                            log_signals=sorted(signals),
                                            exit_code=exit_code, stopped_by=reason)
            summary["peak_disk_growth_bytes"] = summary["peak_disk_used_bytes"] - initial[3]
            (directory / "summary.json").write_text(json.dumps(summary, indent=2))
            if exit_code or reason:
                raise SystemExit(f"{stage} failed or stopped. See feasibility diagnostics.")


if __name__ == "__main__":
    main()
