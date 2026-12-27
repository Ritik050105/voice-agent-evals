# Telephony providers: stream facts

Read only the provider in use. Checked against the linked docs on 2026-12-27; providers change
these, so open the link before reporting a finding at `high` confidence, and cite it.

Contents: Twilio · Plivo · Exotel · Telnyx · Vonage · SIP and others · Any provider

## Twilio (Media Streams)
- Audio: base64 mu-law, 8 kHz, mono, no file header. JSON text frames, not binary.
- `<Connect><Stream>` is bidirectional and holds the call; the next TwiML runs only after your server closes the socket. `<Start><Stream>` only listens. Nothing after `<Connect>` means closing the socket ends the call.
- **The Stream `url` does not support query strings.** Use `<Parameter>` (name + value under 500 characters) and read `start.customParameters`.
- `wss://` only. Validate `x-twilio-signature` on the handshake (lowercase on WebSocket requests) with the SDK validator, using the URL exactly as configured.
- Send `media`, `mark`, `clear`. `clear` empties the buffer and returns outstanding marks.
- `statusCallback` reports `stream-error`: is anyone listening?
- [Stream](https://www.twilio.com/docs/voice/twiml/stream) · [Messages](https://www.twilio.com/docs/voice/media-streams/websocket-messages) · [Security](https://www.twilio.com/docs/usage/webhooks/webhooks-security)

## Plivo (Audio Streaming)
- mu-law 8 kHz or linear PCM; about 20 ms per chunk (160 bytes at mu-law 8 kHz). `playAudio` content type and rate must match the Stream XML, and the codec can't change mid-stream.
- `bidirectional="true"` is needed to play audio. Check `keepCallAlive` against how the call should end.
- Send `playAudio`, `checkpoint`, `clearAudio`, `sendDTMF`; receive `playedStream` and `clearedAudio`. Without `clearAudio` there is no real barge-in.
- Validate `X-Plivo-Signature-V3` with its nonce header, over the stream URL as configured rather than rebuilt from the request.
- [Reference](https://docs.plivo.com/docs/voice-agents/audio-streaming/concepts/audio-streaming-reference)

## Exotel (Voicebot applet / AgentStream)
- **Linear PCM, 16-bit little-endian, mono, base64. Not mu-law.** 8 kHz by default; `?sample-rate=16000` or `24000` changes it.
- Chunks must be a multiple of one 20 ms frame (320 bytes at 8 kHz, 640 at 16, 960 at 24); about 100 ms is recommended. Too far ahead of playback and media is dropped.
- Up to 3 custom parameters, 256 characters in total.
- Send `media`, `mark`, `clear`; marks sent before a `clear` are not echoed.
- Authentication is Basic Auth in the URL or IP allowlisting: keep that URL out of logs. DTMF digits can arrive encrypted, depending on the account.
- Voicebot is bidirectional; the Stream applet only listens.
- [Applet docs](https://developer.exotel.com/docs/agentstream/stream-voicebot-applet)

## Telnyx
- PCMU 8 kHz by default. Two-way audio needs `stream_bidirectional_mode: rtp` and a matching `stream_bidirectional_codec`; a mismatch is transcoded.
- Chunks from 20 ms to 30 s. One bidirectional RTP stream per call. In the MP3 mode, media can be sent only once per second.
- **Message order is not guaranteed:** reorder by sequence number.
- Handshake and webhooks are signed with Ed25519 (`telnyx-signature-ed25519`, `telnyx-timestamp`). Reconnects reuse the same URL and token, so credentials must last the whole call.
- `clear` stops playback and returns queued marks. Handle `streaming.failed`.
- [Media streaming](https://developers.telnyx.com/docs/voice/programmable-voice/media-streaming)

## Vonage
- **Audio is raw linear PCM in binary frames; control is JSON in text frames.** Code ported from Twilio usually breaks here. 8, 16 or 24 kHz through `content-type`, about 20 ms per message.
- `{"action":"clear"}` for barge-in, `notify` to learn that playback finished. The buffer holds 3072 packets, around 60 s.
- Handshake can carry a signed JWT; if `authorization` is omitted, none is sent.
- Reconnect happens only if configured and only after an unclean close; queued audio is lost. Fallback NCCO needs `eventType: synchronous`.
- [WebSockets](https://developer.vonage.com/en/voice/voice-api/guides/websockets)

## SIP trunks, LiveKit SIP and others (Vobiz, Bandwidth, Knowlarity, Ozonetel, SignalWire...)
No verified facts are bundled. Fetch the provider's current docs and answer the list below. For SIP
also check: codec negotiation, DTMF mode, session timers, transfer method (REFER or bridge),
encryption (TLS/SRTP), allowed IPs, one-way audio behind NAT, caller id presentation.

## Any provider: questions to answer from its docs
1. Encoding, rate, endianness, text or binary frames, chunk size, headers?
2. How do you interrupt playback, and how do you learn what was played?
3. How does the socket prove who is calling? How do parameters get through?
4. What ends the call: closing the socket, an API call, the caller? What if the socket drops?
5. Order, duplicates, reconnects, timeouts, maximum duration?
6. DTMF, transfer, recording (both sides on separate channels?), machine detection: supported on streamed calls?
7. Concurrent call and calls-per-second limits on this account? Number type and registration for these destinations?
