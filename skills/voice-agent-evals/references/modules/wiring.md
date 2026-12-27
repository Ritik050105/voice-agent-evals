# Module: code & WebSocket wiring

Does the audio, the call's data and the hang-up actually travel the path everyone assumes? Most
"the AI is bad" reports are wiring faults. Start from `wiring.static.json` and
`evals/project_scan.json`; the scripts match patterns, you follow the call.

Read `references/providers/telephony.md` for the provider in use and, if a framework or live model
is used, its section in `references/providers/platforms.md`.

## Trace one call, end to end
Open the code and follow a single call. Write each hop with its file:line in the module summary; a
hop you can't find is a finding or a question.

1. **Trigger:** inbound webhook or outbound API call. Is the webhook's signature checked? Can the same event arrive twice and start two bots?
2. **Answer:** the XML/JSON that opens the stream. Bidirectional? `wss://`? Codec and rate stated?
3. **Handshake:** is the socket authenticated before any model session opens? How do caller id, campaign and language reach the bot, and does this provider support that way of passing them?
4. **Start message:** are stream id and call id read from the message, not from a global? What if media arrives first?
5. **Caller audio in:** base64 → codec → sample rate → VAD/STT/model. Name the format at each hop. Wrong endianness, a WAV header left on, or 16 kHz data labelled 8 kHz gives noise or chipmunk speech.
6. **Turn end → reply:** what decides the turn is over? Exactly one thing should.
7. **Agent audio out:** resampled, encoded, frame size the provider accepts, paced so it doesn't overrun the buffer.
8. **Barge-in:** generation cancelled **and** the provider's buffer cleared **and** the history cut to what was heard. Miss the second and the agent keeps talking; miss the third and it refers to things the caller never heard.
9. **Tools:** timeout, error result the model can speak, something said while waiting, no double booking on retry.
10. **End:** farewell played out, then hang-up on the phone leg, not only the socket. Also: caller hangs up first, network drops, model session errors, transfer.
11. **After:** transcript, recording and post-call record saved on *every* ending, including crashes. Upstream sessions closed.

## Then check
- **Isolation:** anything module-level or cached that belongs to one call. Imagine two calls overlapping by a second.
- **Event loop:** blocking I/O, heavy CPU (resampling, local models), synchronous SDK clients inside async code.
- **Reconnects:** if the provider or the live model reconnects, is state restored or does the greeting play again?
- **Ordering:** providers that don't guarantee message order; duplicate media after reconnect.
- **Errors:** what the caller *hears* when each upstream fails. Silence is the usual answer and the wrong one.
- **Versions:** settings the installed framework version ignores or renamed. Compare the pinned version's docs, not memory.
- **Secrets and personal data:** keys in code, phone numbers and transcripts in logs, recordings at public URLs.
- **Other languages:** Python gets AST checks, JavaScript/TypeScript only text rules. For Go, Java, C# and others nothing ran, so do the whole trace by hand and set `status` to match.

## Proving it
Reading code gives `medium` confidence. Suggest the cheapest test that settles it: replay a recorded
stream of provider messages against the local socket; start two at once with different callers; kill
the connection mid-sentence; make a tool sleep 10 s. Run them only locally and with the user's
agreement, against stubs, never a live number.

Severity: one caller getting another's data, or a line that never hangs up → critical. Broken
barge-in, blocked event loop, unauthenticated socket → high.
