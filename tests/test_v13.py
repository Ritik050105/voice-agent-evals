#!/usr/bin/env python3
"""Tests for v1.3: wiring, platform and STT checks, design decisions, verdict rules."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "skills" / "voice-agent-evals" / "scripts"
sys.path.insert(0, str(S))
import check_wiring  # noqa: E402
import score_stt  # noqa: E402
from scan_project import scan  # noqa: E402

BAD_TWILIO = '''
import asyncio, base64, json, time
import requests
from fastapi import FastAPI, WebSocket
from twilio.rest import Client

app = FastAPI()
messages = []
TWILIO_AUTH_TOKEN = "9f8e7d6c5b4a39281706f5e4d3c2b1a0"

@app.post("/voice")
async def voice():
    return f"""<Response><Connect><Stream url="wss://bot.acme.io/ws?caller=123" /></Connect></Response>"""

@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    asyncio.create_task(save_call())
    while True:
        msg = json.loads(await websocket.receive_text())
        messages.append(msg)
        crm = requests.get("https://crm.acme.io/lookup")
        time.sleep(0.2)
        await websocket.send_json({"event": "media", "media": {"payload": "..."}})

async def save_call():
    try:
        pass
    except Exception:
        pass
'''

GOOD_TWILIO = '''
import asyncio, json, logging, os
import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from twilio.request_validator import RequestValidator

app = FastAPI()
log = logging.getLogger("bot")
validator = RequestValidator(os.environ["TWILIO_AUTH_TOKEN"])
TWIML = """<Response><Connect><Stream url="wss://bot.acme.io/ws"><Parameter name="caller" value="1"/></Stream></Connect></Response>"""

@app.websocket("/ws")
async def ws(websocket: WebSocket):
    if not validator.validate("wss://bot.acme.io/ws", {}, websocket.headers.get("x-twilio-signature", "")):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    messages = []
    saver = asyncio.create_task(asyncio.sleep(0))
    try:
        while True:
            msg = json.loads(await websocket.receive_text())
            messages.append(msg)
            async with httpx.AsyncClient(timeout=3) as c:
                await c.get("https://crm.acme.io/lookup")
            await websocket.send_json({"event": "media", "media": {"payload": "..."}})
            if msg.get("event") == "speech_started":
                await websocket.send_json({"event": "clear", "streamSid": "x"})
    except WebSocketDisconnect:
        log.info("caller hung up")
    finally:
        await saver
'''

BAD_NODE = '''
const WebSocket = require('ws');
const plivo = require('plivo');
const wss = new WebSocket.Server({ port: 8080 });
wss.on('connection', (ws) => {
  ws.on('message', (m) => {
    ws.send(JSON.stringify({ event: 'playAudio', media: { payload: 'abc' } }));
  });
});
const xml = '<Response><Stream bidirectional="true">ws://bot.acme.io/stream</Stream></Response>';
const url = "ws://bot.acme.io/stream";
'''

PIPECAT = '''
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.pipeline.task import PipelineParams
from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams

def make():
    p = FastAPIWebsocketParams(audio_in_enabled=True, vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=0.2)))
    return p, PipelineParams(allow_interruptions=True)
'''


def project(files):
    d = Path(tempfile.mkdtemp())
    for name, text in files.items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return d


def wiring(files):
    d = project(files)
    return {r["module"]: r for r in check_wiring.check(d, scan(d))}


def ids(res):
    return {f["id"].split(".", 1)[1] for f in res["findings"]}


def run(script, *args, check=True):
    p = subprocess.run([sys.executable, str(S / script), *map(str, args)], capture_output=True, encoding="utf-8")
    if check and p.returncode:
        raise AssertionError(p.stdout + p.stderr)
    return p


def module(ev, name, findings=(), status="evaluated", origin="model", suffix="", **kw):
    p = ev / "modules" / f"{name}{suffix}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"module": name, "status": status, "origin": origin, "findings": list(findings), **kw}), encoding="utf-8")


def f(fid, sev, origin="static", title="t"):
    return {"id": fid, "module": fid.split(".")[0], "title": title, "severity": sev, "confidence": "high", "origin": origin,
            "evidence": [{"source": "x", "location": "1", "quote": "q"}], "impact": "", "fix": ""}


def report(ev, *args):
    p = run("build_report.py", "--evals", ev, *args, check=False)
    return json.loads((ev / "report.json").read_text(encoding="utf-8")), (ev / "REPORT.md").read_text(encoding="utf-8"), p


class TestWiring(unittest.TestCase):
    def test_bad_twilio_bot(self):
        r = wiring({"bot.py": BAD_TWILIO})["wiring"]
        self.assertLessEqual({"ws-no-auth", "no-disconnect-cleanup", "twilio-stream-query", "no-barge-in-clear", "blocking-call",
                              "shared-call-state", "http-no-timeout", "untracked-task", "swallowed-error", "hardcoded-secret"}, ids(r))
        self.assertNotIn("9f8e7d6c5b4a", json.dumps(r))           # the secret itself never reaches the report
        self.assertTrue(all(x["evidence"] for x in r["findings"]))

    def test_good_twilio_bot_is_clean(self):
        self.assertEqual(ids(wiring({"bot.py": GOOD_TWILIO})["wiring"]), set())

    def test_node_bot(self):
        got = ids(wiring({"server.js": BAD_NODE})["wiring"])
        self.assertLessEqual({"ws-no-auth", "no-disconnect-cleanup", "ws-plain", "no-barge-in-clear"}, got)

    def test_test_files_and_placeholders_ignored(self):
        r = wiring({"tests/test_bot.py": BAD_TWILIO, "main.py": 'API_KEY = "your-api-key-goes-here-123"\n'})["wiring"]
        self.assertEqual(ids(r), set())

    def test_pipecat_versions(self):
        got = ids(wiring({"bot.py": PIPECAT, "requirements.txt": "pipecat-ai[silero]==1.2.0\n"})["wiring"])
        self.assertIn("pipecat-ignored-params", got)
        got = ids(wiring({"bot.py": PIPECAT, "requirements.txt": "pipecat-ai==0.0.90\n"})["wiring"])
        self.assertIn("pipecat-upgrade-risk", got)
        self.assertNotIn("pipecat-ignored-params", got)
        got = ids(wiring({"bot.py": PIPECAT, "requirements.txt": "pipecat-ai\n"})["wiring"])
        self.assertLessEqual({"pipecat-version-unknown", "unpinned-framework"}, got)

    def test_operations_signals(self):
        ops = wiring({"bot.py": BAD_TWILIO})["operations"]
        self.assertIn("no-max-duration", ids(ops))
        ops = wiring({"bot.py": BAD_TWILIO + "\nimport sentry_sdk\nmax_call_duration = 600\n"})["operations"]
        self.assertFalse({"no-max-duration", "no-metrics"} & ids(ops))

    def test_no_code(self):
        self.assertEqual(wiring({"prompt.md": "You are an agent"})["wiring"]["status"], "not_applicable")


class TestConfigRules(unittest.TestCase):
    def audit(self, files, *args):
        d = project(files)
        ev = d / "evals"
        run("audit.py", "--project", d, "--out", ev, *args)
        return ev, {p.name: json.loads(p.read_text(encoding="utf-8")) for p in (ev / "modules").glob("*.json")}

    def test_prompt_only_does_not_invent_code_findings(self):
        _, m = self.audit({"prompt.md": "You are a clinic agent. Keep replies short. " * 12})
        for name in ("vad", "latency", "tools"):
            self.assertEqual(m[f"{name}.static.json"]["status"], "skipped", name)
        self.assertEqual(m["vad.static.json"]["findings"], [])
        self.assertNotIn("high", {x["severity"] for x in m["prompt.static.json"]["findings"]})

    def test_livekit_has_no_false_vad_finding(self):
        _, m = self.audit({"agent.py": "from livekit.agents import AgentSession\nfrom livekit.plugins import silero\n"
                                       "s = AgentSession(vad=silero.VAD.load(), stt='x', tts='y')\n"})
        self.assertNotIn("vad.no-vad", {x["id"] for x in m["vad.static.json"]["findings"]})

    def test_pipecat1_short_stop_is_fine(self):
        _, m = self.audit({"bot.py": PIPECAT, "requirements.txt": "pipecat-ai==1.2.0\n"})
        self.assertNotIn("vad.stop-secs-short", {x["id"] for x in m["vad.static.json"]["findings"]})
        _, m = self.audit({"bot.py": PIPECAT, "requirements.txt": "pipecat-ai==0.0.90\n"})
        self.assertIn("vad.stop-secs-short", {x["id"] for x in m["vad.static.json"]["findings"]})

    def test_pipecat_default_vad(self):   # Pipecat 1.19+ runs a VAD itself; found by running on pipecat-examples
        bot = ("from pipecat.services.deepgram.stt import DeepgramSTTService\nfrom pipecat.services.cartesia.tts import CartesiaTTSService\n"
               "stt = DeepgramSTTService(api_key='x')\ntts = CartesiaTTSService(api_key='x')\n")
        for spec, want in (("pipecat-ai[silero]>=1.19.0", "vad.pipecat-default-vad"), ("pipecat-ai==1.4.0", "vad.no-vad")):
            _, m = self.audit({"bot.py": bot, "requirements.txt": spec + "\n"})
            self.assertEqual({x["id"] for x in m["vad.static.json"]["findings"]}, {want})

    def test_npm_client_is_not_the_framework(self):
        d = project({"package.json": '{"dependencies": {"@pipecat-ai/client-js": "^1.13.0"}}'})
        self.assertEqual(scan(d)["deps"], [])


class TestPlatform(unittest.TestCase):
    def check(self, config):
        d = project({"agent.json": config})
        run("check_platform.py", d / "agent.json", "--prompt-out", d / "p.md", "--out", d / "evals")
        res = json.loads((d / "evals" / "modules" / "platform.static.json").read_text(encoding="utf-8"))
        return res, (d / "p.md").read_text(encoding="utf-8") if (d / "p.md").exists() else None

    def test_vapi(self):
        res, prompt = self.check({"assistant": {"name": "A", "firstMessage": "Hi", "model": {"messages": [{"role": "system", "content": "Be नमस्ते"}]},
                                  "server": {"url": "https://x.io", "secret": "abc123verysecret"}, "stopSpeakingPlan": {"numWords": 6}}})
        self.assertLessEqual({"vapi-inline-secret", "vapi-barge-in", "vapi-stt-language"}, ids(res))
        self.assertNotIn("abc123verysecret", json.dumps(res))
        self.assertEqual(prompt, "Be नमस्ते")

    def test_retell(self):
        res, _ = self.check({"agent_name": "A", "voice_id": "v", "language": "hi-IN", "interruption_sensitivity": 0, "max_call_duration_ms": 600000})
        self.assertEqual(ids(res), {"retell-barge-in", "retell-silence"})

    def test_elevenlabs_clean(self):
        res, prompt = self.check({"conversation_config": {"agent": {"language": "en", "prompt": {"prompt": "P"}}, "turn": {"silence_end_call_timeout": 30},
                                  "conversation": {"max_duration_seconds": 300}}, "platform_settings": {"auth": {"enable_auth": True}}})
        self.assertEqual((ids(res), prompt), (set(), "P"))

    def test_unrelated_json(self):
        res, _ = self.check({"name": "pkg", "version": "1"})
        self.assertEqual(res["status"], "not_applicable")


class TestReportRules(unittest.TestCase):
    def setUp(self):
        self.ev = Path(tempfile.mkdtemp())

    def judged(self):
        for m in ("intent", "prompt", "conversation", "safety"):
            module(self.ev, m)

    def test_reviewer_regrade_wins(self):
        self.judged()
        module(self.ev, "vad", [f("vad.x", "high")], origin="static", suffix=".static")
        for sev, want in (("low", "READY FOR PILOT"), ("critical", "NOT READY")):
            module(self.ev, "vad", [f("vad.x", sev, "model")])
            self.assertEqual(report(self.ev)[0]["verdict"], want)

    def test_empty_is_an_error(self):
        (self.ev / "modules").mkdir()
        self.assertNotEqual(run("build_report.py", "--evals", self.ev, check=False).returncode, 0)

    def test_scripts_alone_are_incomplete(self):
        module(self.ev, "prompt", origin="static", suffix=".static")
        rep, md, p = report(self.ev, "--fail-on", "high", "--html")
        self.assertEqual((rep["verdict"], p.returncode), ("INCOMPLETE", 0))
        self.assertIn("Script checks only", md)
        self.assertEqual(report(self.ev, "--fail-on", "incomplete")[2].returncode, 1)

    def test_decisions(self):
        self.judged()
        module(self.ev, "telephony", [f("telephony.a", "high", "model"), f("telephony.b", "critical", "model")])
        d = {"id": "q", "question": "Telugu <only>?", "source": "p.md:9", "quote": "Speak only Telugu", "stakes": "high", "status": "open",
             "options": [{"choice": "Keep", "pros": ["no drift"], "cons": ["loses callers"]}], "finding_ids": ["telephony.a", "telephony.b"]}

        def write(**kw):
            (self.ev / "decisions.json").write_text(json.dumps({"decisions": [{**d, **kw}]}), encoding="utf-8")
        write(status="intentional", answer="List is filtered")
        rep, md, _ = report(self.ev, "--html")
        self.assertEqual(rep["accepted"], ["telephony.a"])         # high accepted, critical stays
        self.assertEqual(rep["verdict"], "NOT READY")
        self.assertIn("List is filtered", md)
        self.assertNotIn("<only>", (self.ev / "REPORT.html").read_text(encoding="utf-8"))
        module(self.ev, "telephony")
        write()
        rep, md, _ = report(self.ev)
        self.assertEqual(rep["verdict"], "INCOMPLETE")             # open high-stakes question
        self.assertIn("pros: no drift", md)
        write(status="intentional", answer="yes")
        self.assertEqual(report(self.ev)[0]["verdict"], "READY FOR PILOT")


class TestSTT(unittest.TestCase):
    def test_scores(self):
        g, lost = score_stt.score([
            {"reference": "Call me at four thirty", "hypothesis": "call me at for thirty", "entities": ["four thirty"], "group": "noisy"},
            {"reference": "సరే అండి", "hypothesis": "సరే అండి.", "entities": ["సరే"]}])
        self.assertEqual(g["noisy"]["wer"], 0.2)
        self.assertEqual(g["all"]["entity_accuracy"], 0.5)
        self.assertEqual(g["all"]["word_errors"], 1)               # Telugu vowel signs survive normalisation
        self.assertEqual(len(lost), 1)


if __name__ == "__main__":
    unittest.main()
