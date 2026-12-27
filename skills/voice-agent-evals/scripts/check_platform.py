#!/usr/bin/env python3
"""Check exported assistant/agent JSON from hosted voice platforms: Vapi, Retell, ElevenLabs Agents.

Finds the settings that decide how calls behave (who may call the webhook, how a silent or endless
call ends, whether callers can interrupt) and extracts the system prompt for the prompt checks.
Defaults quoted here were read from the platforms' docs in December 2026 and do change: the sources
are in references/providers/platforms.md. Secrets in the export are reported but never printed.

Usage: check_platform.py CONFIG.json | PROJECT_DIR [--prompt-out FILE] [--out evals]
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ev, finding, module_result, write_module  # noqa: E402
from scan_project import MAX_BYTES, SECRET_FILE, SKIP_DIRS  # noqa: E402


def get(d, path, default=None):
    for k in path.split("."):
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def kind(d):
    if not isinstance(d, dict):
        return None
    if isinstance(d.get("conversation_config"), dict):
        return "elevenlabs"
    if "response_engine" in d or "interruption_sensitivity" in d or ("voice_id" in d and "agent_name" in d):
        return "retell"
    if "general_prompt" in d or ("general_tools" in d and "states" in d):
        return "retell-llm"
    if isinstance(d.get("model"), dict) and ({"transcriber", "voice", "firstMessage", "startSpeakingPlan", "stopSpeakingPlan"} & set(d)):
        return "vapi"
    return None


def candidates(path):
    if path.is_file():
        return [path]
    out = []
    for d, dirs, names in os.walk(path):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        out += [Path(d) / n for n in names if n.endswith(".json") and not SECRET_FILE.search(n)]
    return [p for p in out if p.stat().st_size <= MAX_BYTES]


def agents_in(data):
    """The config itself, a wrapper ({"assistant": {...}}) or a list of them."""
    pool = data if isinstance(data, list) else [data] + [v for v in data.values() if isinstance(v, (dict, list))] if isinstance(data, dict) else []
    out = []
    for x in pool:
        for y in x if isinstance(x, list) else [x]:
            if kind(y):
                out.append(y)
        if isinstance(data, dict) and out:   # the outer object already is the config
            break
    return out


def check_one(c, k, src, many):
    F = []
    tag = f"-{c.get('name') or c.get('agent_name') or Path(src).stem}".lower().replace(" ", "-") if many else ""

    def add(fid, title, sev, where, value, impact, fix, confidence="high"):
        F.append(finding("platform", f"{k}-{fid}{tag}", title, sev, confidence=confidence, impact=impact, fix=fix,
                         evidence=[ev(src, where, "not set" if value is None else f"{where} = {value}")]))

    if k == "vapi":
        server = c.get("server") if isinstance(c.get("server"), dict) else {}
        url = server.get("url") or c.get("serverUrl")
        if url and not (server.get("credentialId") or server.get("secret") or server.get("headers") or c.get("serverUrlSecret")):
            add("webhook-auth", "Vapi sends webhooks to your server without a credential", "high", "server", "url only",
                "If the endpoint doesn't check the sender another way, anyone can post fake tool calls or end-of-call reports to it.",
                "Create a custom credential and set server.credentialId; reject requests without it.", "medium")
        if server.get("secret") or c.get("serverUrlSecret"):
            add("inline-secret", "Webhook secret is stored inline in the assistant config", "medium", "server.secret", "[value hidden]",
                "It is copied into every export and repository. Vapi's docs now recommend credentials instead.", "Move to server.credentialId and rotate the secret.")
        if c.get("silenceTimeoutSeconds") is None:
            add("silence", "silenceTimeoutSeconds is not set", "low", "silenceTimeoutSeconds", None,
                "How long a silent call stays open is a platform default you didn't choose.", "Choose a value; elderly callers and 'let me find it' pauses need longer.")
        if c.get("maxDurationSeconds") is None:
            add("max-duration", "maxDurationSeconds is not set (documented default 600)", "low", "maxDurationSeconds", None,
                "Calls that legitimately run longer than the default are cut off mid-sentence.", "Set it above your longest expected call, and have the agent wrap up before it.")
        stop = c.get("stopSpeakingPlan") if isinstance(c.get("stopSpeakingPlan"), dict) else {}
        if isinstance(stop.get("numWords"), (int, float)) and stop["numWords"] > 3:
            add("barge-in", f"Callers must say {stop['numWords']} words before the agent stops", "medium", "stopSpeakingPlan.numWords", stop["numWords"],
                "'No', 'wait' and 'wrong number' don't interrupt.", "Use 0-2 and handle backchannels with the acknowledgement phrases.")
        lang = get(c, "transcriber.language") or get(c, "transcriber.languages")
        if not lang:
            add("stt-language", "Transcriber language is not set", "medium", "transcriber.language", None,
                "Callers who don't speak the default language are transcribed as nonsense.", "Set the language your callers use, or a multilingual model on purpose.", "medium")
        temp = get(c, "model.temperature")
        if isinstance(temp, (int, float)) and temp > 0.8:
            add("temperature", f"Model temperature is {temp}", "low", "model.temperature", temp, "Scripted lines and tool arguments vary between calls.", "Use 0.2-0.6 for scripted agents.")
        if not c.get("voicemailDetection"):
            add("voicemail", "Voicemail detection is not configured", "low", "voicemailDetection", None,
                "On outbound calls the agent talks to answering machines. Irrelevant if inbound only.", "Configure it for outbound assistants.", "medium")
    elif k == "retell":
        s = c.get("interruption_sensitivity")
        if s == 0:
            add("barge-in", "interruption_sensitivity is 0: callers can never interrupt", "high", "interruption_sensitivity", 0,
                "The caller has to listen to every sentence to the end, including wrong ones.", "Raise it and tune on real calls; use a per-step setting for legal text that must be read in full.")
        sil = c.get("end_call_after_silence_ms")
        if sil is None or (isinstance(sil, (int, float)) and sil > 60000):
            add("silence", "A silent call stays open for " + (f"{sil / 1000:.0f} s" if sil else "the default (documented as 600 s)"), "medium", "end_call_after_silence_ms", sil,
                "You pay for up to that much dead air on every abandoned call.", "Set 15-45 s, with a reminder message first.")
        if c.get("max_call_duration_ms") is None:
            add("max-duration", "max_call_duration_ms is not set (documented default 1 hour)", "low", "max_call_duration_ms", None,
                "A stuck call can bill for an hour.", "Set it a little above your longest expected call.")
        if not c.get("language"):
            add("stt-language", "Language is not set", "medium", "language", None, "Callers who don't speak the default language are misheard.", "Set the language or a multilingual option on purpose.", "medium")
        if c.get("webhook_url"):
            add("webhook-verify", "Confirm the webhook handler verifies x-retell-signature", "info", "webhook_url", "set",
                "Unverified webhooks let anyone post fake call results.", "Call the SDK's Retell.verify with the raw body.")
    elif k == "elevenlabs":
        if get(c, "platform_settings.auth.enable_auth") is not True:
            add("public-agent", "The agent does not require authentication", "medium", "platform_settings.auth.enable_auth", get(c, "platform_settings.auth.enable_auth"),
                "Anyone who has the agent id can start conversations billed to you.", "Enable authentication with signed URLs, or an allowlist for a public widget. Dismiss if public access is intended and rate-limited.", "medium")
        if get(c, "conversation_config.conversation.max_duration_seconds") is None:
            add("max-duration", "max_duration_seconds is not set (documented default 600)", "low", "conversation_config.conversation.max_duration_seconds", None,
                "Longer calls are cut off at a limit nobody chose.", "Set it above your longest expected call.")
        sil = get(c, "conversation_config.turn.silence_end_call_timeout")
        if sil is None or (isinstance(sil, (int, float)) and sil < 0):
            add("silence", "No end-call timeout for a silent caller", "medium", "conversation_config.turn.silence_end_call_timeout", sil,
                "Abandoned calls stay open until the maximum duration.", "Set a timeout and let the agent check in once before it.", "medium")
        if not get(c, "conversation_config.agent.language"):
            add("stt-language", "Agent language is not set", "medium", "conversation_config.agent.language", None, "Callers may be handled in a language they don't speak.", "Set it explicitly.", "medium")
    return F


def prompt_of(c, k):
    if k == "vapi":
        msgs = get(c, "model.messages") or []
        return "\n\n".join(m.get("content") or "" for m in msgs if isinstance(m, dict) and m.get("role") == "system") or get(c, "model.systemPrompt")
    if k == "retell-llm":
        states = "\n\n".join(f"## {s.get('name')}\n{s.get('state_prompt') or ''}" for s in c.get("states") or [] if isinstance(s, dict))
        return "\n\n".join(x for x in (c.get("general_prompt"), states) if x)
    if k == "elevenlabs":
        return get(c, "conversation_config.agent.prompt.prompt")
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", help="exported config JSON, or a folder to search")
    ap.add_argument("--prompt-out", help="write the system prompt found in the config here")
    ap.add_argument("--out", default="evals")
    args = ap.parse_args()
    root = Path(args.path)
    if not root.exists():
        sys.exit(f"error: {root} does not exist")
    found = []
    for p in candidates(root):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            if root.is_file():
                sys.exit(f"error: {p} is not valid JSON")
            continue
        rel = p.name if root.is_file() else p.relative_to(root).as_posix()
        found += [(c, kind(c), rel) for c in agents_in(data)]
    if not found:
        write_module(args.out, module_result("platform", [], status="not_applicable", summary="No Vapi, Retell or ElevenLabs agent config found."))
        print("  platform   not_applicable")
        return
    F = []
    checked = [x for x in found if x[1] != "retell-llm"]
    for c, k, src in checked:
        F += check_one(c, k, src, len(checked) > 1)
    prompts = [p for p in (prompt_of(c, k) for c, k, _ in found) if p]
    if prompts and args.prompt_out:
        Path(args.prompt_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.prompt_out).write_text(max(prompts, key=len), encoding="utf-8")
    names = [f"{k} ({src})" for _, k, src in found]
    write_module(args.out, module_result("platform", F, inputs=sorted({s for _, _, s in found}), metrics={"configs": names, "prompts_found": len(prompts)},
                                         summary=f"Configs: {', '.join(names)}." + (f" {len(prompts)} prompts found; only the longest was linted." if len(prompts) > 1 else "")))
    print(f"  platform   evaluated       {len(F)} finding(s) in {', '.join(names)}")


if __name__ == "__main__":
    main()
