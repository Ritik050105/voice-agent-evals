# Module: telephony

The phone layer: provider, audio format, call control, compliance. Start from `telephony.static.json`.
Read the provider's section in `references/providers/telephony.md`; for a provider without one, answer its
"Any provider" questions from current docs. The code path itself belongs to the `wiring` module.

## Check
- **Audio:** provider's stream format (it differs: Twilio is μ-law, Exotel and Vonage are linear PCM) matches the serializer and pipeline sample rates; no needless resampling.
- **Call control:** hang-up after end_call (auto_hang_up or explicit API call) after the farewell drains; transfers to a human if the prompt offers one; DTMF if menus exist.
- **Outbound handling:** answering-machine detection; voicemail rule; ring timeout; retries and their spacing; what a silent pickup does.
- **Idle and limits:** user-idle timeout; maximum call duration; websocket keepalive/reconnect.
- **Caller experience:** time from answer to first agent word (pre-warm the model session); hold-music handling vs the caller asking to wait.
- **Recording & consent:** whether calls are recorded, dual-channel (needed for the recordings module), and whether the prompt or IVR discloses recording where required.
- **Compliance:** calling hours, consent, opt-out, number type and registration. Start from `references/compliance.md`, open the source it links, and cite that.
- **Numbers:** right country and type, answer rate, spam labelling, what happens when the callee calls back.
- **Keypad and transfer:** DTMF reaches the bot on streamed calls; a transfer to a busy or closed line has a fallback, and the human gets the context.
- **Concurrency & cost:** concurrent call limits vs campaign size; per-minute cost if the user asks.
