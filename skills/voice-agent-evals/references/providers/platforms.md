# Frameworks, live models and hosted platforms: facts

Read only the sections in use. Checked against the linked docs on 2026-12-27; defaults and limits
change, so open the link before reporting at `high` confidence, and cite it.

Contents: Pipecat · LiveKit Agents · OpenAI Realtime · Gemini Live · Vapi · Retell · ElevenLabs · Anything else

## Pipecat
First find the installed version: 0.x and 1.x configure turn-taking in different places.
- **1.x silently ignores removed parameters.** `vad_analyzer` and `turn_analyzer` on transport params and `allow_interruptions` on `PipelineParams` do nothing and raise nothing.
- In 1.x they live on `LLMUserAggregatorParams`: `vad_analyzer`, `user_turn_strategies`, `user_mute_strategies`, `user_idle_timeout` (replaces `UserIdleProcessor`).
- From 1.19 a Silero VAD runs by itself when no `vad_analyzer` is passed, so its absence isn't a fault there. In earlier versions, check that one is configured. `user_idle_timeout` is 0 (off) unless set. ([Changelog](https://github.com/pipecat-ai/pipecat/blob/main/CHANGELOG.md))
- 1.x ends turns with a smart-turn model by default, and VAD `stop_secs` 0.2 is right for it. Tune waiting through the stop strategy. Changing `stop_secs` also means re-measuring the STT service's `ttfs_p99_latency`.
- [Migration to 1.0](https://docs.pipecat.ai/pipecat/migration/migration-1.0) · [Turn strategies](https://docs.pipecat.ai/api-reference/server/utilities/turn-management/user-turn-strategies)

## LiveKit Agents
- Turn handling options (Python; Node uses ms): endpointing `min_delay` 0.5 s and `max_delay` 3.0 s (shorter with the multimodal turn detector); interruption `min_duration` 0.5 s, `min_words` 0; a false interruption resumes speech after 2.0 s; preemptive generation on.
- With VAD-based detection the real minimum wait is the larger of VAD silence and `min_delay`.
- For realtime models, prefer the provider's own turn detection. Don't run two.
- [Turn handling options](https://docs.livekit.io/reference/agents/turn-handling-options/)

## OpenAI Realtime
- A session lasts at most 60 minutes.
- Over WebSocket **you** own playback: on interruption stop it and send `conversation.item.truncate` with `audio_end_ms`, or the model believes the caller heard everything.
- PCM input is 24 kHz mono, so phone audio needs resampling or a telephony format.
- `turn_detection: null` turns VAD off: something else must then commit the turn.
- [Realtime conversations](https://developers.openai.com/api/docs/guides/realtime-conversations)

## Gemini Live
- Audio-only sessions stop at 15 minutes without context window compression.
- One connection lasts about 10 minutes on earlier models and about 60 on newer ones: longer calls need session resumption. Handle `GoAway` (it carries `timeLeft`). Inactivity closes the connection without one.
- [Session management](https://aistudio.google.com/docs/live-api/session-management)

## Vapi
- `maxDurationSeconds` defaults to 600. `silenceTimeoutSeconds`, `startSpeakingPlan` and `stopSpeakingPlan` shape the call.
- The LiveKit smart-endpointing option doesn't apply to conversations that aren't in English.
- Webhooks: use `server.credentialId`; inline `server.secret` is the old way. **If the server URL is supplied per call or in overrides, the organisation credential isn't sent** (organisations created from 2026-09-23, rolling out to older ones).
- [Server authentication](https://docs.vapi.ai/server-url/server-authentication) · [Timeouts](https://docs.vapi.ai/documentation/assistants/conversation-behavior/call-timeout-settings) · [Speech](https://docs.vapi.ai/customization/speech-configuration)

## Retell
- `end_call_after_silence_ms` defaults to 600000 (10 minutes, minimum 10000). `max_call_duration_ms` defaults to 3600000 (1 hour).
- `interruption_sensitivity` 0 means the caller can never cut in.
- An empty `voicemail_message` hangs up on voicemail. Verify `x-retell-signature` with the raw body.
- [Update agent](https://docs.retellai.com/api-references/update-agent) · [Webhooks](https://docs.retellai.com/features/webhook)

## ElevenLabs Agents
- `conversation.max_duration_seconds` defaults to 600 (60-7200). `turn.turn_timeout` is 1-30 s. Agent authentication is in `platform_settings.auth`; confirm the current field names in the API reference.
- [Conversation flow](https://elevenlabs.io/docs/eleven-agents/customization/conversation-flow)

## Anything else
From the current docs find: what ends the user's turn; what barge-in stops and what the model
remembers afterwards; silence and duration limits; session and connection limits; audio formats;
concurrency limits; how webhooks are signed; what data is kept; which defaults changed recently.
