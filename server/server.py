#!/usr/bin/env python3
"""claude-image-mcp - local MCP server (stdio) + command line tool.

Makes images with ChatGPT's image model through the Codex CLI ($imagegen),
on the user's ChatGPT plan (no OpenAI API key).

Built to keep Claude's usage low:
  * Claude sends a SHORT brief. Codex (ChatGPT quota) writes the detailed prompt.
  * Presets store characters, styles and reference images once.
  * Several images per call, long waits, short replies, images open on the
    computer so Claude never has to download or look at them.

Command line (zero Claude usage):
  python3 server.py "an old farmer leaning on a shovel at a barn" -p farmer \
      -t "HELLO WORLD" -r 4:5 -n 2

Standard library only.
"""

import argparse
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid

SERVER_NAME = "image-gen-for-claude"
SERVER_VERSION = "1.0.0"
PROTOCOL_VERSION = "2024-11-05"

OUTPUT_DIR = os.path.expanduser(os.environ.get("IMAGE_OUTPUT_DIR", "~/codex-images"))
PRESETS_FILE = os.path.join(OUTPUT_DIR, "presets.json")
REF_DIR = os.path.join(OUTPUT_DIR, "references")
CODEX_TIMEOUT = int(os.environ.get("CODEX_TIMEOUT_SECONDS", "600"))
OPEN_IMAGES = os.environ.get("OPEN_IMAGES", "1") == "1"
MAX_PARALLEL = int(os.environ.get("MAX_PARALLEL", "2"))
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
MAX_WAIT = 55

JOBS = {}
JOBS_LOCK = threading.Lock()
SLOTS = threading.Semaphore(MAX_PARALLEL)

DEFAULT_PRESETS = {}  # see examples/presets.example.json


# ---------------------------------------------------------------- helpers

def log(msg):
    print(f"[{SERVER_NAME}] {msg}", file=sys.stderr, flush=True)


def find_codex():
    env_bin = os.environ.get("CODEX_BIN")
    if env_bin and os.path.exists(os.path.expanduser(env_bin)):
        return os.path.expanduser(env_bin)
    found = shutil.which("codex")
    if found:
        return found
    home = os.path.expanduser("~")
    candidates = ["/opt/homebrew/bin/codex", "/usr/local/bin/codex",
                  f"{home}/.npm-global/bin/codex", f"{home}/.local/bin/codex",
                  f"{home}/.bun/bin/codex", f"{home}/.volta/bin/codex"]
    candidates += sorted(glob.glob(f"{home}/.nvm/versions/node/*/bin/codex"), reverse=True)
    return next((c for c in candidates if os.path.exists(c)), None)


def codex_env(codex_path):
    env = dict(os.environ)
    extra = [os.path.dirname(codex_path), "/opt/homebrew/bin", "/usr/local/bin"]
    env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "/usr/bin:/bin")])
    return env


def slugify(text, limit=40):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return s[:limit].strip("-") or "image"


def resolve_path(p):
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        p = os.path.join(OUTPUT_DIR, p)
    return os.path.abspath(p)


def newest_images_since(start_time, folders):
    found = []
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        for root, _dirs, files in os.walk(folder):
            for name in files:
                if name.lower().endswith(IMAGE_EXTS):
                    path = os.path.join(root, name)
                    try:
                        if os.path.getmtime(path) >= start_time - 1:
                            found.append(path)
                    except OSError:
                        pass
    return sorted(found, key=os.path.getmtime)


def open_on_computer(paths):
    if not OPEN_IMAGES or not paths:
        return
    opener = "open" if platform.system() == "Darwin" else shutil.which("xdg-open")
    if opener:
        try:
            subprocess.Popen([opener] + list(paths), stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except OSError:
            pass


# ---------------------------------------------------------------- presets

def load_presets():
    os.makedirs(REF_DIR, exist_ok=True)
    if not os.path.exists(PRESETS_FILE):
        with open(PRESETS_FILE, "w") as f:
            json.dump(DEFAULT_PRESETS, f, indent=2)
    try:
        with open(PRESETS_FILE) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def save_presets(presets):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(PRESETS_FILE, "w") as f:
        json.dump(presets, f, indent=2)


# ---------------------------------------------------------------- prompt

def build_instruction(brief, text, ratio, preset, has_refs, target):
    """Codex's own model turns the short brief into a strong image prompt,
    so Claude does not have to write one."""
    parts = [
        "$imagegen You are an expert AI image prompt writer and art director.",
        "Step 1: Silently expand the BRIEF below into one detailed, high-quality image "
        "prompt (subject, pose, expression, setting, lighting, composition, camera/framing, "
        "style, color palette, fine details). Keep everything the brief and character say.",
        "Step 2: Generate exactly ONE image from that prompt with the built-in image tool.",
        f"Step 3: Save the final image as a PNG at this exact path: {target}",
        "Do not write any other files. Do not ask questions. Reply only 'done'.",
        "",
        f"BRIEF: {brief}",
    ]
    if preset.get("character"):
        parts.append(f"CHARACTER (must match exactly): {preset['character']}")
    if preset.get("style"):
        parts.append(f"STYLE: {preset['style']}")
    if has_refs:
        parts.append("REFERENCE: the attached image(s) show the character/style. Match the "
                     "face, hair, beard, clothing and colors exactly; change only what the brief asks.")
    if text:
        parts.append(
            "TEXT IN IMAGE: render this text exactly, letter for letter, in a clean, bold, "
            "highly readable layout (e.g. a comic speech bubble or caption box if it fits). "
            f'No other text. Check the spelling. Text: "{text}"')
    else:
        parts.append("Do not add any text, letters, watermarks or logos.")
    if ratio:
        parts.append(f"ASPECT RATIO: {ratio}")
    return "\n".join(parts)


# ---------------------------------------------------------------- jobs

def run_one(job, index):
    codex = find_codex()
    if not codex:
        return None, ("Codex CLI not found. Install it (npm i -g @openai/codex), run "
                      "'codex login' with ChatGPT, or set CODEX_BIN.")
    suffix = f"-{index + 1}" if job["count"] > 1 else ""
    target = os.path.join(OUTPUT_DIR, f"{job['name']}-{job['stamp']}{suffix}.png")
    instruction = build_instruction(job["brief"], job["text"], job["ratio"], job["preset"],
                                    bool(job["refs"]), target)
    cmd = [codex, "exec", "--skip-git-repo-check", "--sandbox", "workspace-write",
           "-C", OUTPUT_DIR]
    for ref in job["refs"]:
        cmd += ["-i", ref]
    cmd.append(instruction)

    with SLOTS:
        start = time.time()
        try:
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                  text=True, timeout=CODEX_TIMEOUT, env=codex_env(codex),
                                  cwd=OUTPUT_DIR)
        except subprocess.TimeoutExpired:
            return None, f"timed out after {CODEX_TIMEOUT}s"
        except Exception as exc:  # noqa: BLE001
            return None, f"could not run Codex: {exc}"

    if os.path.exists(target):
        return target, None
    # Fallback: Codex saved the image somewhere else.
    images = [p for p in newest_images_since(start, [os.path.expanduser("~/.codex")])]
    if images:
        try:
            shutil.copy2(images[-1], target)
            return target, None
        except OSError:
            return images[-1], None
    tail = (proc.stderr or proc.stdout or "").strip()[-600:]
    return None, f"no image produced (exit {proc.returncode}). {tail}"


def run_job(job_id):
    job = JOBS[job_id]
    threads = []

    def worker(i):
        path, err = run_one(job, i)
        with JOBS_LOCK:
            if path:
                job["paths"].append(path)
            else:
                job["errors"].append(err)

    for i in range(job["count"]):
        t = threading.Thread(target=worker, args=(i,), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()
    job["paths"].sort()
    job["status"] = "done" if job["paths"] else "error"
    open_on_computer(job["paths"])


def job_result(job_id):
    job = JOBS.get(job_id)
    if not job:
        return f"No job {job_id} (lost if Claude restarted). Use list_images."
    if job["status"] == "running":
        return f"Still generating. job_id: {job_id} -> call check_image."
    lines = []
    if job["paths"]:
        lines.append("Done" + (" (opened on the computer)" if OPEN_IMAGES else "") + ":")
        lines += job["paths"]
    if job["errors"]:
        lines.append("Failed: " + " | ".join(e for e in job["errors"] if e))
    return "\n".join(lines)


def wait_for(job_id, wait_seconds):
    end = time.time() + max(0, min(int(wait_seconds or MAX_WAIT), MAX_WAIT))
    while time.time() < end and JOBS[job_id]["status"] == "running":
        time.sleep(1)
    return job_result(job_id)


def start_job(args):
    brief = (args.get("brief") or args.get("prompt") or "").strip()
    if not brief:
        raise ValueError("brief is required")
    preset = {}
    preset_name = (args.get("preset") or "").strip()
    if preset_name:
        presets = load_presets()
        if preset_name not in presets:
            raise ValueError(f"Unknown preset '{preset_name}'. Presets: {', '.join(presets) or 'none'}")
        preset = presets[preset_name]

    refs = []
    for r in list(preset.get("reference_images") or []) + list(args.get("reference_images") or []):
        p = resolve_path(r)
        if not os.path.isfile(p):
            raise ValueError(f"Reference image not found: {p}")
        if p not in refs:
            refs.append(p)

    count = max(1, min(int(args.get("count") or 1), 4))
    job_id = uuid.uuid4().hex[:8]
    job = {
        "status": "running", "brief": brief, "text": (args.get("text") or "").strip(),
        "ratio": (args.get("aspect_ratio") or preset.get("aspect_ratio") or "").strip(),
        "preset": preset, "refs": refs, "count": count,
        "name": slugify(args.get("filename") or (
            brief if preset_name.lower() in brief.lower() else f"{preset_name} {brief}").strip()),
        "stamp": time.strftime("%Y%m%d-%H%M%S"), "paths": [], "errors": [],
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
    threading.Thread(target=run_job, args=(job_id,), daemon=True).start()
    return job_id


# ---------------------------------------------------------------- tools

def tool_generate_image(args):
    job_id = start_job(args)
    return wait_for(job_id, args.get("wait_seconds", MAX_WAIT))


def tool_check_image(args):
    job_id = args.get("job_id") or ""
    if job_id not in JOBS:
        return f"No job {job_id} (lost if Claude restarted). Use list_images."
    return wait_for(job_id, args.get("wait_seconds", MAX_WAIT))


def tool_list_images(args):
    limit = max(1, min(int(args.get("limit") or 5), 50))
    if not os.path.isdir(OUTPUT_DIR):
        return "(no images yet)"
    files = [os.path.join(OUTPUT_DIR, f) for f in os.listdir(OUTPUT_DIR)
             if f.lower().endswith(IMAGE_EXTS)]
    files.sort(key=os.path.getmtime, reverse=True)
    return "\n".join(files[:limit]) or "(no images yet)"


def tool_list_presets(_args):
    presets = load_presets()
    if not presets:
        return "(no presets)"
    lines = []
    for name, p in presets.items():
        refs = p.get("reference_images") or []
        missing = [r for r in refs if not os.path.isfile(resolve_path(r))]
        flag = f" [missing ref: {', '.join(missing)}]" if missing else ""
        lines.append(f"{name}: {(p.get('character') or p.get('style') or '')[:70]}...{flag}")
    return "\n".join(lines)


def tool_save_preset(args):
    name = slugify(args.get("name") or "", 30)
    if not args.get("name"):
        raise ValueError("name is required")
    presets = load_presets()
    preset = presets.get(name, {})
    for key in ("character", "style", "aspect_ratio"):
        if args.get(key):
            preset[key] = args[key].strip()
    refs = []
    for r in args.get("reference_images") or []:
        src = resolve_path(r)
        if not os.path.isfile(src):
            raise ValueError(f"Reference image not found: {src}")
        # Keep a copy inside references/ so the preset keeps working.
        os.makedirs(REF_DIR, exist_ok=True)
        dest = os.path.join(REF_DIR, f"{name}-{len(refs) + 1}{os.path.splitext(src)[1].lower()}")
        if os.path.abspath(src) != os.path.abspath(dest):
            shutil.copy2(src, dest)
        refs.append(os.path.relpath(dest, OUTPUT_DIR))
    if refs:
        preset["reference_images"] = refs
    presets[name] = preset
    save_presets(presets)
    return f"Saved preset '{name}'."


TOOLS = [
    {
        "name": "generate_image",
        "description": (
            "Default image tool: make or edit images with ChatGPT image generation on the "
            "user's ChatGPT plan (no API cost). Send a SHORT brief (one or two sentences); "
            "ChatGPT writes the detailed prompt itself. Use preset for saved characters/styles "
            "(reference images are attached automatically). Images open on the user's computer; "
            "only file paths come back, so do not download or view them unless asked."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "brief": {"type": "string", "description": "Short idea: scene + mood. Do not restate preset details."},
                "preset": {"type": "string", "description": "Saved preset name. See list_presets."},
                "text": {"type": "string", "description": "Exact text to show in the image, if any."},
                "aspect_ratio": {"type": "string", "description": "'1:1', '4:5', '9:16', '16:9'. Preset default if empty."},
                "count": {"type": "integer", "description": "Variants, 1-4. Default 1."},
                "reference_images": {"type": "array", "items": {"type": "string"}, "description": "Extra image paths on the computer."},
                "filename": {"type": "string"},
            },
            "required": ["brief"],
        },
    },
    {
        "name": "check_image",
        "description": "Wait for a job that said 'Still generating'.",
        "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}},
                        "required": ["job_id"]},
    },
    {
        "name": "list_images",
        "description": "Newest generated image paths.",
        "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}},
    },
    {
        "name": "list_presets",
        "description": "Saved characters/styles for generate_image.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "save_preset",
        "description": "Save or update a reusable character/style preset (once), so later calls only need preset + short brief.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "character": {"type": "string"},
                "style": {"type": "string"},
                "aspect_ratio": {"type": "string"},
                "reference_images": {"type": "array", "items": {"type": "string"}, "description": "Image paths on the computer; copied into the preset."},
            },
            "required": ["name"],
        },
    },
]

HANDLERS = {
    "generate_image": tool_generate_image,
    "check_image": tool_check_image,
    "list_images": tool_list_images,
    "list_presets": tool_list_presets,
    "save_preset": tool_save_preset,
}


# ---------------------------------------------------------------- MCP stdio

def send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def handle(req):
    method, req_id = req.get("method"), req.get("id")
    if req_id is None:
        return
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": req_id, "result": {
            "protocolVersion": (req.get("params") or {}).get("protocolVersion") or PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": ("ChatGPT image generation on the user's ChatGPT plan. For any image "
                             "request call generate_image with a short brief (and a preset if one fits)."),
        }})
    elif method == "ping":
        send({"jsonrpc": "2.0", "id": req_id, "result": {}})
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
    elif method == "tools/call":
        params = req.get("params") or {}
        fn = HANDLERS.get(params.get("name"))
        if not fn:
            send({"jsonrpc": "2.0", "id": req_id,
                  "error": {"code": -32602, "message": f"Unknown tool: {params.get('name')}"}})
            return
        try:
            text, err = fn(params.get("arguments") or {}), False
        except Exception as exc:  # noqa: BLE001
            text, err = f"Error: {exc}", True
        send({"jsonrpc": "2.0", "id": req_id,
              "result": {"content": [{"type": "text", "text": text}], "isError": err}})
    else:
        send({"jsonrpc": "2.0", "id": req_id,
              "error": {"code": -32601, "message": f"Method not found: {method}"}})


def serve():
    log(f"started, output folder {OUTPUT_DIR}")
    load_presets()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        threading.Thread(target=handle, args=(req,), daemon=True).start()


# ---------------------------------------------------------------- CLI

def cli():
    ap = argparse.ArgumentParser(prog="image-gen-for-claude", description="Make images with ChatGPT image generation via the Codex CLI. No Claude needed.")
    ap.add_argument("brief", nargs="?", help="short idea for the image")
    ap.add_argument("--preset", "-p")
    ap.add_argument("--text", "-t", help="exact text to show in the image")
    ap.add_argument("--ratio", "-r", help="1:1, 4:5, 9:16, 16:9")
    ap.add_argument("--count", "-n", type=int, default=1)
    ap.add_argument("--ref", action="append", default=[], help="reference image path (repeatable)")
    ap.add_argument("--name", help="file name")
    ap.add_argument("--presets", action="store_true", help="list presets and exit")
    a = ap.parse_args()
    if a.presets:
        print(tool_list_presets({}))
        return
    if not a.brief:
        ap.error("brief is required")
    try:
        job_id = start_job({"brief": a.brief, "preset": a.preset, "text": a.text,
                            "aspect_ratio": a.ratio, "count": a.count,
                            "reference_images": a.ref, "filename": a.name})
    except ValueError as exc:
        sys.exit(f"Error: {exc}")
    print("Generating... (about 1 minute per image)")
    while JOBS[job_id]["status"] == "running":
        time.sleep(2)
    print(job_result(job_id))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        cli()
    else:
        serve()
