#!/usr/bin/env python3
"""
Stage: build a capture surface for projects with no UI of their own.

CLI tools and libraries have nothing to film. This generates a self-contained
HTML page — a terminal, or an editor pane beside an output pane — that replays
*real* command output with typing animation, and writes it to
<workspace>/surface/index.html. record.mjs then films it like any other page,
so zoom, captions, cursor and assembly all work unchanged.

The output is real. This runs the commands, captures stdout/stderr, and embeds
what actually happened. It is a presentation layer over genuine output, not a
mock-up — if a command fails, you see the failure and can fix the plan rather
than shipping a fiction.

Each beat is played by loading `index.html?beat=<id>`. The page animates that
beat's steps and then sets `data-state="done"` on <body>, which the beat's plan
waits on. That keeps timing inside the page (smooth, frame-accurate) instead of
being driven over CDP one keystroke at a time.

Usage:
    surface.py --plan demo.json --workspace <ws> [--dry-run]
"""

from __future__ import annotations

import html
import json
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import Workspace, base_parser, load_plan, require_plan_workspace  # noqa: E402

DEFAULT_THEME = {
    "bg": "#0F1115", "panel": "#161A21", "line": "#252B36",
    "text": "#E6E9EF", "dim": "#8A93A3", "accent": "#7AA2F7",
    "ok": "#9ECE6A", "err": "#F7768E", "warn": "#E0AF68", "prompt": "#7AA2F7",
}

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>surface</title><style>
* { margin:0; padding:0; box-sizing:border-box; }
html,body { width:__VW__px; height:__VH__px; background:var(--bg); overflow:hidden; }
:root {
  --bg:__BG__; --panel:__PANEL__; --line:__LINE__; --text:__TEXT__;
  --dim:__DIM__; --accent:__ACCENT__; --ok:__OK__; --err:__ERR__; --warn:__WARN__;
  --prompt:__PROMPT__;
}
body { font-family:__MONO__; color:var(--text); display:flex; align-items:center;
       justify-content:center; padding:64px; }
.window { width:100%; height:100%; background:var(--panel); border:1px solid var(--line);
          border-radius:14px; box-shadow:0 24px 70px rgba(0,0,0,.45); display:flex;
          flex-direction:column; overflow:hidden; }
.titlebar { height:52px; flex:0 0 52px; display:flex; align-items:center; gap:10px;
            padding:0 20px; border-bottom:1px solid var(--line); }
.dot { width:12px; height:12px; border-radius:50%; }
.title { margin-left:12px; font-size:19px; color:var(--dim); letter-spacing:.01em; }
.panes { flex:1; display:flex; min-height:0; }
.pane { flex:1; min-width:0; overflow:hidden; padding:28px 32px; font-size:__FONTSIZE__px;
        line-height:1.62; white-space:pre-wrap; word-break:break-word; }
.pane + .pane { border-left:1px solid var(--line); background:rgba(0,0,0,.18); }
.label { font-size:15px; color:var(--dim); text-transform:uppercase; letter-spacing:.12em;
         margin-bottom:16px; }
.prompt { color:var(--prompt); }
.cmd { color:var(--text); }
.out { color:var(--dim); }
.out.ok { color:var(--ok); }
.out.err { color:var(--err); }
.out .ok { color:var(--ok); }
.out .err { color:var(--err); }
.out .warn { color:var(--warn); }
.caret { display:inline-block; width:11px; height:1.05em; background:var(--accent);
         vertical-align:-0.18em; animation:blink 1.05s steps(1) infinite; }
@keyframes blink { 50% { opacity:0 } }
</style></head>
<body data-state="loading">
  <div class="window">
    <div class="titlebar">
      <span class="dot" style="background:#F7768E"></span>
      <span class="dot" style="background:#E0AF68"></span>
      <span class="dot" style="background:#9ECE6A"></span>
      <span class="title">__TITLE__</span>
    </div>
    <div class="panes" id="panes"></div>
  </div>
<script>
const BEATS = __DATA__;
const params = new URLSearchParams(location.search);
const beat = BEATS[params.get('beat')] || Object.values(BEATS)[0];
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

function pane(label) {
  const el = document.createElement('div');
  el.className = 'pane';
  if (label) { const l = document.createElement('div'); l.className = 'label'; l.textContent = label; el.appendChild(l); }
  document.getElementById('panes').appendChild(el);
  return el;
}

async function typeInto(el, text, cps) {
  const span = document.createElement('span');
  span.className = 'cmd';
  el.appendChild(span);
  const caret = document.createElement('span');
  caret.className = 'caret';
  el.appendChild(caret);
  // Typing is animated in-page rather than keystroke-by-keystroke over the
  // debugger protocol: it is smoother, and the pace is reproducible.
  for (const ch of text) {
    span.textContent += ch;
    await sleep(1000 / cps);
  }
  caret.remove();
}

// Real CLI output arrives with ANSI colour codes in it. Render the common SGR
// colours as spans and drop every other escape sequence: stripping colour
// entirely would lose the pass/fail signal that makes CLI output legible, and
// leaving the codes in prints literal `[32m` on screen. DOM nodes only — the
// output is a captured program's, and must never be parsed as HTML.
const SGR = { '31':'err', '91':'err', '32':'ok', '92':'ok', '33':'warn', '93':'warn' };
function append(el, text, cls) {
  const line = document.createElement('span');
  line.className = 'out' + (cls ? ' ' + cls : '');
  text = text.replace(/\\u001b\\[[0-9;]*[A-LN-Zln-z]/g, '');   // non-colour escapes
  let tone = null;
  for (const part of text.split(/(\\u001b\\[[0-9;]*m)/)) {
    const m = part.match(/^\\u001b\\[([0-9;]*)m$/);
    if (m) {
      tone = null;
      for (const code of m[1].split(';')) if (SGR[code]) tone = SGR[code];
      continue;
    }
    if (!part) continue;
    if (tone) {
      const s = document.createElement('span');
      s.className = tone;
      s.textContent = part;
      line.appendChild(s);
    } else {
      line.appendChild(document.createTextNode(part));
    }
  }
  line.appendChild(document.createTextNode('\\n'));
  el.appendChild(line);
}

(async () => {
  const panes = (beat.panes || ['']).map(pane);
  await sleep(400);
  // Trailing pauses run after the idle caret appears, not before: a pause on a
  // caret-less finished pane is a frozen frame, which reads as a stall.
  const steps = [...(beat.steps || [])];
  const trailing = [];
  while (steps.length && steps[steps.length - 1].pause &&
         !steps[steps.length - 1].type && !steps[steps.length - 1].output) {
    trailing.unshift(steps.pop());
  }
  for (const step of steps) {
    const target = panes[step.pane || 0];
    if (step.prompt !== undefined) {
      const p = document.createElement('span');
      p.className = 'prompt';
      p.textContent = step.prompt + ' ';
      target.appendChild(p);
    }
    if (step.type) await typeInto(target, step.type, step.cps || 26);
    if (step.type) { target.appendChild(document.createTextNode('\\n')); await sleep(step.think || 320); }
    if (step.output) {
      // Reveal output a line at a time so it reads as a program running,
      // not as a wall of text appearing at once.
      for (const line of String(step.output).split('\\n')) {
        append(target, line, step.tone);
        await sleep(step.lineDelay ?? 45);
      }
    }
    if (step.pause) await sleep(step.pause);
  }
  // A finished terminal shows a fresh prompt with a blinking caret. It also
  // keeps the beat alive on film: a tail of byte-identical frames reads as the
  // video having stalled, and the caret's blink is exactly enough motion.
  const promptCh = [...(beat.steps || [])].reverse().find(s => s.prompt !== undefined)?.prompt ?? '$';
  const tail = document.createElement('span');
  tail.className = 'prompt';
  tail.textContent = promptCh + ' ';
  panes[0].appendChild(tail);
  // JS-driven blink: a compositor-only CSS opacity animation never reaches the
  // screencast in headless capture, so mutate the DOM instead — that is what
  // typing does, and typing reliably produces frames.
  const idle = document.createElement('span');
  idle.textContent = '\u258d';
  idle.style.color = 'var(--accent)';
  panes[0].appendChild(idle);
  setInterval(() => { idle.textContent = idle.textContent ? '' : '\u258d'; }, 500);
  for (const t of trailing) await sleep(t.pause);
  await sleep(300);
  document.body.dataset.state = 'done';
})();
</script></body></html>
"""


def run_command(cmd: str, cwd: Path, timeout: int = 120) -> tuple[str, int]:
    """Execute one demo command in the repo and capture what it really printed.

    shell=True is deliberate. These are demonstration commands written into the
    plan — `pytest -q`, `npm run build | tail -5`, `curl … | jq .` — and pipes
    and redirection are the point; splitting them into argv lists would break
    the very commands a CLI demo needs to show.

    What makes that acceptable here: the commands come only from the plan file,
    which the workflow requires the user to read and approve before this stage
    runs. Nothing from the network, the repo's contents, or any model output
    reaches this function un-reviewed. Every command is echoed before it runs,
    so an unexpected one is visible rather than silent. Treat a plan from an
    untrusted source the way you would treat a shell script from one: read it
    before approving it.
    """
    print(f"    $ {cmd}")
    try:
        proc = subprocess.run(cmd, shell=True, cwd=str(cwd), capture_output=True,
                              text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return f"(timed out after {timeout}s)", 124
    out = (proc.stdout or "") + (proc.stderr or "")
    return out.rstrip("\n"), proc.returncode


def main() -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--dry-run", action="store_true",
                    help="do not execute commands; use `output` already in the plan")
    args = ap.parse_args()
    require_plan_workspace(args)

    plan = load_plan(args.plan)
    ws = Workspace(args.workspace)
    cfg = plan.get("config", {})
    surface_cfg = cfg.get("surface", {})
    repo_root = Path(plan.get("repo", {}).get("root", ".")).expanduser()

    theme = {**DEFAULT_THEME, **surface_cfg.get("theme", {})}
    data: dict[str, dict] = {}

    print("Building capture surface:")
    for beat in plan["beats"]:
        spec = beat.get("surface")
        if not spec:
            continue
        steps = []
        for step in spec.get("steps", []):
            entry = dict(step)
            cmd = step.get("run")
            if cmd and not args.dry_run:
                output, code = run_command(cmd, repo_root, step.get("timeout", 120))
                entry["output"] = output
                entry["tone"] = "err" if code else step.get("tone")
                entry.setdefault("type", cmd)
                entry.setdefault("prompt", surface_cfg.get("prompt", "$"))
                status = "\033[31mexit " + str(code) + "\033[0m" if code else "\033[32mok\033[0m"
                print(f"  {beat['id']:16} {shlex.split(cmd)[0]:<14} {status}  {len(output)} bytes")
            elif cmd:
                entry.setdefault("type", cmd)
                entry.setdefault("prompt", surface_cfg.get("prompt", "$"))
            entry.pop("run", None)
            steps.append(entry)
        data[beat["id"]] = {"panes": spec.get("panes", [""]), "steps": steps}

    if not data:
        print("  no beats declare a `surface` block — nothing to build.")
        return 0

    page = (PAGE
            .replace("__DATA__", json.dumps(data))
            .replace("__TITLE__", html.escape(surface_cfg.get("title", plan.get("repo", {}).get("name", ""))))
            .replace("__MONO__", surface_cfg.get("font", "ui-monospace, Menlo, monospace"))
            .replace("__FONTSIZE__", str(surface_cfg.get("fontSize", 25)))
            .replace("__VW__", str(cfg.get("viewport", {}).get("width", 1920)))
            .replace("__VH__", str(cfg.get("viewport", {}).get("height", 1080))))
    for key, value in theme.items():
        page = page.replace(f"__{key.upper()}__", value)

    out = ws.dir("surface") / "index.html"
    out.write_text(page)
    print(f"\nSurface: {out}")
    print("Point each beat at it with:")
    print(f'  {{"do":"goto","url":"file://{out}?beat=<id>"}}')
    print('  {"do":"waitFor","selector":"body[data-state=done]"}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
