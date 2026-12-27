#!/usr/bin/env python3
"""Code and WebSocket wiring checks, plus production-operations signals. Reads source; never runs it.

Works on Python (AST) and JavaScript/TypeScript (text rules). Looks for what breaks between the
phone provider and the model: unauthenticated or unencrypted media sockets, missing barge-in "clear",
call state shared between callers, blocking calls on the audio loop, missing disconnect cleanup,
settings the installed framework ignores, hard-coded secrets (never printed).

Writes <out>/modules/wiring.static.json and <out>/modules/operations.static.json.
Rules are leads for a reviewer, not verdicts. Provider facts and sources: references/providers/.

Usage: check_wiring.py PROJECT_DIR [--scan evals/project_scan.json] [--out evals]
"""
import argparse
import ast
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ev, finding, module_result, write_module  # noqa: E402
from scan_project import MAX_BYTES, SECRET_FILE, SKIP_DIRS, scan  # noqa: E402

CODE = (".py", ".js", ".ts", ".mjs", ".cjs", ".jsx", ".tsx")
MARKUP = (".xml", ".html", ".j2", ".jinja")
CONFIG = (".yaml", ".yml", ".toml", ".cfg", ".ini", ".json")
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|spec|examples?)/|(^|/)test_[^/]*$|[._](test|spec)\.\w+$", re.I)

AUTH = re.compile(r"twilio-signature|RequestValidator|validateRequest|plivo-signature|validate_v3_signature|validateV3Signature|"
                  r"telnyx-signature|construct_?event|jwt\.(decode|verify)|compare_digest|timingSafeEqual|verify_?(signature|token|jwt|auth)|"
                  r"validate_?(signature|token|auth)|WS_1008|\b1008\b|retell-signature|vapi-secret|"
                  r"headers(\.get\(|\[)\s*[\"']authorization", re.I)
SECRET_ASSIGN = re.compile(r"""\b([\w.]*(?:api_?key|auth_?token|secret|access_?token|password)\w*)["']?\s*[:=]\s*["']([^"'\s]{16,})["']""", re.I)
SECRET_SHAPE = re.compile(r"\b(sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|xox[bp]-[\w-]{20,}|AKIA[0-9A-Z]{16})\b")
PLACEHOLDER = re.compile(r"your|xxx|example|changeme|placeholder|dummy|test|fake|<|\$\{|\{\{|\.\.\.|os\.|process\.env", re.I)
STATE_NAME = re.compile(r"(^|_)(messages|history|transcripts?|context|conversation|call_?(id|sid|data|state)|stream_?(id|sid)|current_\w+)$", re.I)
BLOCKING = {("time", "sleep"), ("requests", "get"), ("requests", "post"), ("requests", "put"), ("requests", "patch"),
            ("requests", "delete"), ("requests", "request"), ("subprocess", "run"), ("subprocess", "check_output"), ("request", "urlopen")}

OPS = [  # id, what proves it, title, severity, impact, fix
    ("no-metrics", r"sentry|opentelemetry|\botel\b|langfuse|datadog|ddtrace|prometheus|enable_metrics|metrics_collected|cloudwatch|newrelic|honeycomb|posthog",
     "No metrics, tracing or error reporting found", "medium",
     "When calls go wrong in production nobody is told, and there is no per-turn latency to look at.",
     "Record per-turn stage timings, tool errors and end reasons under one call id, and alert on them."),
    ("no-max-duration", r"max_?(call_?)?duration|time_?limit|max_?call_?(length|seconds|minutes|time)|call_?timeout|hangup_?after",
     "No maximum call duration found", "medium",
     "A stuck call, a voicemail box or a caller who leaves the phone off the hook keeps billing until something else ends it.",
     "Set a hard limit in the provider or the bot, with a spoken wrap-up before it."),
    ("no-concurrency-limit", r"semaphore|concurren|max_?(calls|sessions|workers|instances|connections)|load_?threshold|maxScale|HorizontalPodAutoscaler|rate_?limit",
     "No concurrency or capacity limit found", "low",
     "A campaign or traffic spike can start more calls than the machine or the model quota can carry, and every live call degrades together.",
     "Decide the number of calls one instance carries, refuse or queue beyond it, and load-test at that number."),
    ("no-fallback", r"fall_?back|ServiceSwitcher|secondary_|backup_(provider|model|voice)|circuit_?breaker",
     "No fallback for a failing STT, LLM or TTS provider found", "low",
     "One provider outage turns every call into silence.",
     "Add a second provider, or at least a recorded apology line followed by hang-up or transfer."),
    ("no-shutdown", r"SIGTERM|graceful|\bdrain|lifespan|on_?shutdown|terminationGracePeriod",
     "No graceful shutdown found", "low",
     "A deploy or scale-down cuts off everyone who is on the phone at that moment.",
     "On SIGTERM stop taking new calls and let live ones finish; give the platform a long enough grace period."),
]


def load_sources(root):
    files = {}
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".venv")]
        for n in names:
            p = Path(d) / n
            if SECRET_FILE.search(n) or p.suffix not in CODE + MARKUP + CONFIG or n in ("package-lock.json",):
                continue
            try:
                if p.stat().st_size <= MAX_BYTES:
                    files[p.relative_to(root).as_posix()] = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
    return files


def line(text, pos):
    return text.count("\n", 0, pos) + 1


def quote(text, pos):
    s = text.rfind("\n", 0, pos) + 1
    e = text.find("\n", pos)
    return text[s:e if e != -1 else len(text)].strip()[:160]


def dotted(node):
    f = node.func
    if isinstance(f, ast.Attribute):
        base = f.value
        return (base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else "", f.attr)
    return ("", f.id) if isinstance(f, ast.Name) else ("", "")


def own_nodes(fn):
    """Nodes of a function body, not of functions nested in it."""
    stack = list(fn.body)
    while stack:
        n = stack.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            stack.extend(ast.iter_child_nodes(n))


def python_rules(rel, src, hits):
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return
    lines = src.splitlines()

    def hit(kind, node):
        hits.setdefault(kind, []).append(ev(f"{rel}:{node.lineno}", quote=lines[node.lineno - 1].strip()[:160]))

    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for fn in funcs:
        for n in own_nodes(fn):
            if isinstance(n, ast.Call):
                base, attr = dotted(n)
                if isinstance(fn, ast.AsyncFunctionDef) and (base, attr) in BLOCKING:
                    hit("blocking", n)
                if base == "requests" and attr in ("get", "post", "put", "patch", "delete", "request") and not any(k.arg == "timeout" for k in n.keywords):
                    hit("no-timeout", n)
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and dotted(n.value)[1] in ("create_task", "ensure_future") \
                    and dotted(n.value)[0] in ("asyncio", "loop", ""):
                hit("lost-task", n)
            if isinstance(n, ast.ExceptHandler) and all(isinstance(b, ast.Pass) for b in n.body) and \
                    (n.type is None or (isinstance(n.type, ast.Name) and n.type.id in ("Exception", "BaseException"))):
                hit("swallowed", n)
    # state at module level that a call handler changes: shared by every caller
    top = {}
    for n in tree.body:
        targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AnnAssign) and n.value else []
        for t in targets:
            if isinstance(t, ast.Name) and STATE_NAME.search(t.id):
                top[t.id] = n
    for name, node in top.items():
        for fn in funcs:
            changed = False
            for n in own_nodes(fn):
                if isinstance(n, ast.Global) and name in n.names:
                    changed = True
                if isinstance(n, ast.Call) and dotted(n) in ((name, "append"), (name, "extend"), (name, "insert"), (name, "add_message")):
                    changed = True
            if changed:
                hit("shared-state", node)
                break


def check(root, sc):
    files = load_sources(root)
    code = {r: t for r, t in files.items() if r.endswith(CODE) and not TEST_FILE.search(r)}
    markup = {r: t for r, t in files.items() if r.endswith(MARKUP) and not TEST_FILE.search(r)}
    if not code:
        why = "No Python or JavaScript/TypeScript code found."
        return [module_result(m, [], status="not_applicable", summary=why) for m in ("wiring", "operations")]
    allcode = "\n".join(code.values())
    everything = "\n".join(files.values())
    F, hits = [], {}
    searched = f"searched {len(code)} code file(s); nothing matching was found"
    frameworks = [f["name"] for f in sc["frameworks"]]
    providers = [t["name"] for t in sc["telephony"]]
    managed = any(f in frameworks for f in ("pipecat", "livekit-agents"))

    def add(fid, title, sev, evidence, impact, fix, confidence="medium", module="wiring"):
        F.append(finding(module, fid, title, sev, evidence=evidence, impact=impact, fix=fix, confidence=confidence))

    for rel, src in code.items():
        if rel.endswith(".py"):
            python_rules(rel, src, hits)

    # --- media WebSocket
    sockets = []
    for rel, src in code.items():
        for m in re.finditer(r"@\w+\.websocket\(|websockets\.serve\(|WebSocketServer\(|WebSocket\.Server\(|\.ws\(\s*[\"']/|@\w+\.WebSocketGateway|\bwebsocket:\s*true", src):
            sockets.append((rel, src, m.start()))
    if sockets and not AUTH.search(allcode):
        rel, src, pos = sockets[0]
        add("ws-no-auth", "The media WebSocket accepts connections without checking who is calling", "high",
            [ev(f"{rel}:{line(src, pos)}", quote=quote(src, pos)), ev("project", quote="no signature, token or JWT check found in the code")],
            "Anyone who learns the URL can open sessions on your model and TTS account, or feed audio into the agent as a caller.",
            "Verify the provider's handshake signature or a short-lived per-call token before accepting. Per-provider method: references/providers/telephony.md. "
            "Dismiss if a proxy or network rule does this.")
    if sockets and not re.search(r"WebSocketDisconnect|ConnectionClosed|on_client_disconnected|on_disconnect|\bfinally\b|\.on\(\s*[\"']close[\"']|\.onclose|addEventListener\(\s*[\"']close", allcode):
        rel, src, pos = sockets[0]
        add("no-disconnect-cleanup", "Nothing handles the caller hanging up (socket close)", "high" if not managed else "medium",
            [ev(f"{rel}:{line(src, pos)}", quote=quote(src, pos)), ev("project", quote="no disconnect handler or finally block found")],
            "Model, STT and TTS sessions stay open after the caller is gone: cost, leaked memory, and post-call work that never runs.",
            "On close or error, cancel the pipeline, close every upstream session and still run post-call processing (Pipecat: on_client_disconnected).")
    for rel, src in {**code, **markup}.items():
        for m in re.finditer(r"[\"'`]ws://(?!localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])[^\"'`\s]+", src):
            add("ws-plain", "Unencrypted ws:// media URL", "high", [ev(f"{rel}:{line(src, m.start())}", quote=quote(src, m.start()))],
                "Call audio and call ids cross the network in the clear, and providers that require TLS refuse to connect.", "Use wss:// with a valid certificate.")
            break
        if re.search("twilio", src, re.I) or (providers == ["twilio"] and "<Stream" in src):
            m = re.search(r"(?:<Stream[^>]*url=|\.stream\([^)]*url\s*[=:]\s*)[\\\"'`f]*wss://[^\"'`<>\s]*\?", src)
            if m:
                add("twilio-stream-query", "Twilio <Stream> URL carries query parameters, which Twilio does not support", "high",
                    [ev(f"{rel}:{line(src, m.start())}", quote=quote(src, m.start()))],
                    "The bot never receives the values (caller id, campaign, language), so the call starts without its context.",
                    "Pass them as <Parameter> elements and read start.customParameters. Source: twilio.com/docs/voice/twiml/stream", "high")
    if sockets and providers and not managed and re.search(r"playAudio|[\"']?event[\"']?\s*[:=]\s*[\"']media[\"']", allcode) \
            and not re.search(r"clearAudio|[\"'](event|action)[\"']?\s*[:=]\s*[\"']clear[\"']|(event|action)\s*:\s*[\"']clear[\"']", allcode):
        m = next((r, t, x.start()) for r, t in code.items() for x in [re.search(r"playAudio|[\"']?event[\"']?\s*[:=]\s*[\"']media[\"']", t)] if x)
        add("no-barge-in-clear", "Audio is sent to the provider but its playback buffer is never cleared", "high",
            [ev(f"{m[0]}:{line(m[1], m[2])}", quote=quote(m[1], m[2])), ev("project", quote="no clear / clearAudio message found")],
            "The provider has already queued the agent's speech, so it keeps talking over a caller who interrupts even though your code stopped generating.",
            "On barge-in send the provider's clear message, and cut the model's history to what was actually played (track with mark/checkpoint).")

    # --- framework settings that the installed version ignores
    major = sc.get("pipecat_major")
    pinned = [d for d in sc["deps"] if re.match(r"pipecat-ai|livekit-agents", d["spec"])]
    old = [(c, k) for c in sc["calls"] for k in ("vad_analyzer", "turn_analyzer", "allow_interruptions")
           if k in c["args"] and re.search(r"(Transport|Websocket|Daily|Pipeline)Params$|^PipelineParams$", c["name"])]
    if "pipecat" in frameworks and old:
        e = [ev(f"{c['file']}:{c['line']}", quote=f"{c['name']}({k}=...)") for c, k in old[:4]]
        if major and major >= 1:
            add("pipecat-ignored-params", "Pipecat 1.x silently ignores " + ", ".join(sorted({k for _, k in old})) + " set here", "high", e,
                "These settings were removed from transport and pipeline params. No error is raised, so turn-taking runs on defaults nobody chose.",
                "Move them to LLMUserAggregatorParams (vad_analyzer, user_turn_strategies, user_mute_strategies). Source: docs.pipecat.ai/pipecat/migration/migration-1.0", "high")
        elif major is None:
            add("pipecat-version-unknown", "Pipecat version is not pinned, and this code relies on settings that 1.x ignores", "medium", e,
                "The next fresh install can change turn-taking without any error.", "Pin the version you tested. Before moving to 1.x, follow its migration guide.")
        else:
            add("pipecat-upgrade-risk", "Upgrading to Pipecat 1.x would silently drop these turn-taking settings", "info", e,
                "They work on the pinned version and stop working, without an error, on 1.x.", "Note it for the upgrade: docs.pipecat.ai/pipecat/migration/migration-1.0", "high")
    if re.search(r"\bUserIdleProcessor\b", allcode) and major and major >= 1:
        add("pipecat-idle-removed", "UserIdleProcessor was removed in Pipecat 1.x", "high", [ev("project", quote="UserIdleProcessor used with pipecat-ai 1.x")],
            "Silence handling does not run.", "Use user_idle_timeout on LLMUserAggregatorParams.", "high")
    for d in pinned:
        if not re.search(r"==|~=", d["spec"]) and not sc["lock_files"]:
            add("unpinned-framework", f"Voice framework is not pinned ({d['spec']})", "medium", [ev(d["file"], quote=d["spec"])],
                "Defaults for turn detection and interruptions change between releases, so a rebuild can change how the agent behaves on calls.", "Pin the exact version and re-run the evals on upgrade.")
            break

    # --- code patterns
    def grouped(kind, fid, title, sev, impact, fix, confidence="high"):
        if hits.get(kind):
            n = len(hits[kind])
            add(fid, title + (f" ({n} places)" if n > 1 else ""), sev, hits[kind][:4], impact, fix, confidence)
    grouped("blocking", "blocking-call", "Blocking call inside async code", "high",
            "One event loop carries the audio of every live call on this process. While this runs, all of them go silent.",
            "Use an async client (httpx, aiohttp), asyncio.sleep, or asyncio.to_thread.")
    grouped("shared-state", "shared-call-state", "Call state is stored in a module-level variable", "high",
            "Two simultaneous callers share it: one can hear or be recorded under the other's details. It never shows up when testing one call at a time.",
            "Create the state inside the call handler, or key it by call id and delete it when the call ends.", "medium")
    grouped("no-timeout", "http-no-timeout", "HTTP request without a timeout", "medium",
            "If the CRM or booking API hangs, the caller waits in silence with it.", "Set a 2-5 s timeout and give the model a result it can speak ('I couldn't check that just now').")
    grouped("lost-task", "untracked-task", "Background task created without keeping a reference", "low",
            "Its exceptions are lost and Python may garbage-collect it before it finishes, e.g. a post-call save.", "Keep the task, add a done callback, and await or cancel it on hang-up.", "medium")
    grouped("swallowed", "swallowed-error", "Errors are caught and ignored", "low",
            "A failed tool or audio step looks like success, and the agent tells the caller it worked.", "Log it with the call id and return a failure the model can act on.")

    secrets = []
    for rel, src in {**code, **{r: t for r, t in files.items() if r.endswith(CONFIG)}}.items():
        if TEST_FILE.search(rel):
            continue
        for m in list(SECRET_ASSIGN.finditer(src)) + list(SECRET_SHAPE.finditer(src)):
            value = m.group(m.lastindex)
            if not PLACEHOLDER.search(value) and re.search(r"\d", value) and re.search(r"[A-Za-z]", value):
                name = m.group(1) if m.lastindex > 1 else "key-shaped string"
                secrets.append(ev(f"{rel}:{line(src, m.start())}", quote=f"{name} = [value hidden]"))
    if secrets:
        add("hardcoded-secret", "A credential appears to be hard-coded", "high", secrets[:4],
            "Anyone with repository access can place calls or run models on the account.", "Move it to a secret store and rotate it; removing it from the file does not remove it from git history.")
    for rel, src in code.items():
        m = re.search(r"(print|console\.\w+|logg?(er|ing)?\.\w+)\([^)\n]*\b\w*(auth_?token|api_?key|password|secret)\w*\b(?![\"' ]*(is|not|missing))[^)\n]*\)", src, re.I)
        if m and re.search(r"[{%,+]", m.group(0)):
            add("logs-secret", "A credential may be written to logs", "medium", [ev(f"{rel}:{line(src, m.start())}", quote=f"{m.group(1)}(... credential variable ...)")],
                "Logs are read and shipped more widely than secrets should be.", "Log only whether it is set.", "low")
            break

    wiring = module_result("wiring", F, metrics={"code_files": len(code), "media_sockets": [f"{r}:{line(s, p)}" for r, s, p in sockets],
                                                 "providers": providers, "frameworks": frameworks, "pipecat_major": major},
                           inputs=[str(root)], summary=f"{len(code)} code file(s), {len(sockets)} WebSocket endpoint(s) found. "
                                                       "Static rules only: the reviewer still has to trace one call through the code (references/modules/wiring.md).")
    # --- operations
    voice = bool(providers or frameworks or sockets or sc["calls"])
    if not voice:
        return [wiring, module_result("operations", [], status="skipped", summary="No voice service code recognised.")]
    F = []
    present = []
    for fid, rx, title, sev, impact, fix in OPS:
        if re.search(rx, everything, re.I):
            present.append(fid[3:])
        else:
            F.append(finding("operations", fid, title, sev, confidence="low", evidence=[ev("project", quote=searched)], impact=impact,
                             fix=fix + " Dismiss if this is handled outside the repository."))
    ops = module_result("operations", F, metrics={"signals_found": present}, status="partial", inputs=[str(root)],
                        summary=f"Signals in the code: {', '.join(present) or 'none'}. Most of this module can only be answered by the team (references/modules/operations.md).")
    return [wiring, ops]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--scan", help="project_scan.json; the project is scanned if omitted")
    ap.add_argument("--out", default="evals")
    args = ap.parse_args()
    if not Path(args.project).is_dir():
        sys.exit(f"error: {args.project} is not a directory")
    sc = json.loads(Path(args.scan).read_text(encoding="utf-8")) if args.scan else scan(args.project)
    for r in check(Path(args.project).resolve(), sc):
        write_module(args.out, r)
        sev = {}
        for f in r["findings"]:
            sev[f["severity"]] = sev.get(f["severity"], 0) + 1
        print(f"  {r['module']:<10} {r['status']:<15} {', '.join(f'{k}:{v}' for k, v in sev.items()) or 'no findings'}")


if __name__ == "__main__":
    main()
