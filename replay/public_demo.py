"""Build an offline four-call site from approved exports or labeled fixtures."""
import argparse
import base64
from pathlib import Path
from string import Template
from tempfile import TemporaryDirectory

from ci.export import _export
from replay.__main__ import THEME_INIT, is_scripted, read_report
from replay.bundle import ROOT, bundle

CARDS = (
    ("en_demo_direct", "A simple change", "Move an appointment with Dr. Bell to another day."),
    ("en_demo_surname", "A tricky name", "Listen for how the receptionist handles Dr. Szczepanski’s name."),
    ("en_demo_correction", "Date and time change",
     "Morgan moves an appointment with Dr. Bell from March 8 at 9:30 AM to April 6 at 3:00 PM."),
    ("en_train_hesitant_english_reschedule", "A hesitant caller",
     "Follow a caller searching for the words to change an appointment with Dr. Wagner."),
)

# File URLs may have isolated storage. Carry only the palette across pages.
PALETTE = THEME_INIT + """
<script>
const palette = new URLSearchParams(location.search).get('theme');
if (palette === 'light' || palette === 'dark')
  document.documentElement.classList.toggle('dark', palette === 'dark');
function syncLinks() {
  const dark = document.documentElement.classList.contains('dark');
  for (const link of document.querySelectorAll('a[data-page]'))
    link.search = dark ? '?theme=dark' : '?theme=light';
  document.getElementById('mode')?.setAttribute('aria-pressed', String(dark));
}
addEventListener('theme-change', syncLinks);
addEventListener('DOMContentLoaded', syncLinks);
</script>"""

NAV = """
<style>
body {padding-top:44px}
#replay {top:44px;height:calc(100% - 44px)}
.app aside,.app header {top:44px}
#selector {position:fixed;inset:0 0 auto;z-index:10;height:44px;display:flex;
align-items:center;gap:16px;padding:0 4%;background:var(--tint);color:var(--accent)}
#selector a {color:inherit;font-weight:650;white-space:nowrap}
#selector span {overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
</style>
<nav id="selector"><a data-page href="index.html">← All conversations</a><span>LABEL</span></nav>
<script>
const player = document.getElementById('replay');
function alignPlayer() {
  if (!player.contentDocument?.documentElement) return;
  player.contentDocument.documentElement.classList.toggle('dark',
    document.documentElement.classList.contains('dark'));
  dispatchEvent(new Event('theme-change'));
}
player.addEventListener('load', alignPlayer);
alignPlayer();
</script>"""


def conversation(directory, title):
    page = bundle(directory)
    # Insert after the frame, outside both the player and React mount point.
    marker = "</iframe>"
    if marker not in page or THEME_INIT not in page:
        raise ValueError("Unexpected replay layout")
    return page.replace(THEME_INIT, PALETTE, 1).replace(
        marker, marker + NAV.replace("LABEL", title), 1)


def generate(source, output, *, from_raw=False):
    if output.exists():
        raise FileExistsError(output)
    if from_raw:
        # Keep raw data and intermediate exports outside the publishable site.
        with TemporaryDirectory() as temp:
            sanitized = Path(temp)
            for name, _, _ in CARDS:
                directory = source / name
                target = sanitized / name
                target.mkdir()
                if directory.is_symlink() or not _export(
                    directory, target, (name,), measured_only=True
                ):
                    raise ValueError(f"Incomplete or unsafe evaluation for {name}")
            return _package(sanitized, output)
    return _package(source, output)


def _package(source, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    cards = []
    run_ids = set()
    with TemporaryDirectory(dir=output.parent) as temp:
        site = Path(temp)
        for number, (name, title, description) in enumerate(CARDS, 1):
            directory = source / name
            report = read_report(directory)
            if report.scenario_name != name or not report.transcript.turns:
                raise ValueError(f"Missing or mismatched conversation in {name}")
            run_id = report.run_id.strip()
            if not run_id or run_id in run_ids:
                raise ValueError(f"Missing or duplicate run ID for {name}")
            run_ids.add(run_id)
            scripted = is_scripted(report)
            if scripted and report.configuration.get("locale") != "en-US":
                raise ValueError("Expected an English fixture")
            label = "Scripted · Simulated results" if scripted else "Measured run"
            filename = f"{name}.html"
            (site / filename).write_text(conversation(directory, title), encoding="utf-8")
            cards.append(f"""<a data-page href="{filename}">
<small>CALL 0{number} · {label}</small><h2>{title}</h2><p>{description}</p>
<strong>Replay &amp; results <span aria-hidden="true">→</span></strong></a>""")
        template = Template(Path(__file__).with_name("selector.html").read_text(encoding="utf-8"))
        logo = (ROOT / "assets/branding/say-again-logo.png").read_bytes()
        index = template.substitute(
            palette=PALETTE, theme=(ROOT / "dashboard/src/theme.css").read_text(encoding="utf-8"),
            logo=base64.b64encode(logo).decode(), cards="\n".join(cards))
        (site / "index.html").write_text(index, encoding="utf-8")
        site.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Parent of four scenario-named export directories")
    parser.add_argument("--from-raw", action="store_true",
                        help="Sanitize a single raw measured run per scenario before packaging")
    parser.add_argument("--output", type=Path, default=Path(".artifacts/public-demo"))
    args = parser.parse_args()
    try:
        generate(args.source, args.output, from_raw=args.from_raw)
    except (OSError, ValueError, RecursionError):
        parser.error("Check the four approved exports, offline build and unused output path")
