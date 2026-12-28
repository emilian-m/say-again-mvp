"""Build before SUT checkout, without giving npm or Vite the runner workspace."""
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import time

from ci.measure import RESERVE, require_hosted_runner

# Only the listed output files are writable on disk. npm, Vite and all
# temporary files live on a bounded tmpfs, including the npm download cache.
FILE_LIMIT = 32 * 1024**2
ASSETS = ("dashboard.js", "dashboard.css", "third-party-licenses.txt")
BUILD = f"""
set -eu
mkdir /tmp/dashboard
cd /tmp/dashboard
cp -R /input/. .
timeout -k 2s 35s node /npm/bin/npm-cli.js ci --include=dev --ignore-scripts --no-audit --no-fund
./node_modules/.bin/vite build --config vite.offline.ts
for asset in {" ".join(ASSETS)}; do
    cat "/tmp/.artifacts/offline/$asset" > "/output/$asset"
done
"""


def check_space():
    if shutil.disk_usage(".").free < RESERVE + len(ASSETS) * FILE_LIMIT:
        raise SystemExit("Insufficient dashboard build space. Keeping the evidence reserve.")


def command(image, output, node, npm):
    args = ["docker", "run", "--rm", "--pull", "never", "--read-only",
            "--log-driver", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--user", f"{os.getuid()}:{os.getgid()}", "--tmpfs", "/tmp:exec,size=512m,mode=1777",
            "--ulimit", f"fsize={FILE_LIMIT}:{FILE_LIMIT}",
            "-e", "HOME=/tmp", "-e", "PATH=/runtime:/bin:/usr/bin"]

    def bind(source, target, mode="ro"):
        args.extend(["-v", f"{Path(source).absolute()}:{target}:{mode}"])

    # Use the hosted Ubuntu runtime, without mounting /home, /etc, the Docker
    # socket, Actions command files, runner temp or any checkout as a whole.
    for path in ("/bin", "/usr/bin", "/lib", "/lib64", "/usr/lib"):
        bind(path, path)
    bind(node, "/runtime/node")
    bind(npm, "/npm")
    for name in ("package.json", "package-lock.json", "vite.offline.ts", "tsconfig.json", "src"):
        bind(Path("dashboard") / name, "/input/" + name)
    for name in ASSETS:
        bind(output / name, "/output/" + name, "rw")
    return [*args, image, "/bin/sh", "-c", BUILD]


def run_build(args, cidfile):
    deadline = time.monotonic() + 55
    with subprocess.Popen([*args[:2], "--cidfile", str(cidfile), *args[2:]],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        try:
            while proc.poll() is None:
                check_space()
                if time.monotonic() >= deadline:
                    raise SystemExit("Dashboard build timed out.")
                time.sleep(0.25)
            if proc.returncode:
                raise SystemExit("Isolated dashboard build failed.")
        finally:
            if proc.poll() is None:
                proc.kill()
                if cidfile.is_file():
                    subprocess.run(["docker", "rm", "-f", cidfile.read_text().strip()], check=False)


def build():
    require_hosted_runner()
    check_space()
    node = Path(shutil.which("node")).resolve()
    npm = Path(shutil.which("npm")).resolve().parents[1]
    if not (npm / "bin/npm-cli.js").is_file():
        raise SystemExit("Expected the hosted Node.js and npm installation.")
    # A local filesystem containing only public CA roots. No new base image pull.
    roots = io.BytesIO()
    with tarfile.open(fileobj=roots, mode="w") as archive:
        archive.add("/etc/ssl/certs/ca-certificates.crt", "etc/ssl/certs/ca-certificates.crt")
    image = subprocess.check_output(["docker", "import", "-"], input=roots.getvalue()).decode().strip()
    try:
        base = Path(".artifacts")
        base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as scratch:
            output = Path(scratch) / "offline"
            output.mkdir()
            for name in ASSETS:
                (output / name).touch(mode=0o600)
            check_space()
            # Do not interpret dependency output as Actions workflow commands.
            run_build(command(image, output, node, npm), Path(scratch) / "cid")
            check_space()
            for name in ASSETS:
                if not (output / name).stat().st_size:
                    raise SystemExit("Empty dashboard asset.")
                (output / name).chmod(0o644)
            output.rename(base / "offline")
    finally:
        subprocess.run(["docker", "image", "rm", image], check=True)


if __name__ == "__main__":
    build()
