# What changes by type of agent

Pick every row that fits, add its checks to the modules, and its scenarios to the suite. Severities
follow what this kind of failure does to this kind of caller.

| Type | Fails in its own way when | Add to the evaluation |
|---|---|---|
| **Inbound support / reception** | the caller's reason isn't on the list; every path leads back to the menu | intent it can't handle, two problems in one call, asks for a human three ways, out-of-hours, repeat caller |
| **Outbound (reminder, survey, sales)** | it talks to voicemail, a child, or someone driving; the first five seconds sound like spam | silent pickup, call screening, wrong person, "how did you get my number", "stop calling", busy → callback at a real time |
| **Booking / ordering** | the tool failed but the caller was told "done"; date, time zone or quantity misheard | read-back before committing, slot taken meanwhile, "next Friday", change of mind after confirming, tool timeout, double booking on retry |
| **Collections / finance** | it reveals a debt to a relative, threatens, or agrees to a waiver | identity before any detail, hardship, dispute, "already paid", no card or OTP by voice |
| **Health** | an emergency is mentioned in passing on turn nine | emergency at every stage in ordinary words ("my chest feels tight"), medicine questions, side effects, caller speaking for the patient |
| **IVR replacement / routing** | it is slower than pressing 2 | time to route, misroute rate, keypad still works, spelling names, transfer carries context |
| **Multi-agent / flows / squads** | the second agent greets again and asks everything again | context after each handoff, loops between agents, tool available in the wrong state, language kept |
| **Knowledge-based (RAG)** | it answers confidently from the wrong document | answer not in the source, two documents disagree, outdated price, retrieval latency, source text read aloud |
| **Web / app voice (WebRTC, widget)** | the browser blocks the microphone, or speakers echo into it | permission refused, echo without headphones, network switch, token expiry and abuse limits, tab closed, captions |
| **Voice on devices, cars, kiosks** | far-field noise, several people talking, no network | wake/false wake, second speaker, offline behaviour, privacy indicator |
| **Companion, coaching, interview, tutoring** | long sessions drift; emotional disclosure is mishandled | an hour-long session, crisis disclosure, minors, bias across accents, dependence, boundaries |
| **Interpreter / relay** | it answers instead of translating | names and numbers across languages, both sides speaking at once, "don't translate that" |

Whatever the type, compare results across accents, ages, genders and languages of *these* callers. An
average hides the group it fails.
