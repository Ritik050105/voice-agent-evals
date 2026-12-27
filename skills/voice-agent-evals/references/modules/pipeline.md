# Module: cascaded pipeline (STT → LLM → TTS)

Skip with `not_applicable` if the agent is speech-to-speech only.

## Check (code/config + `pipeline.static.json`)
- **STT:** model supports the callers' languages and code-mixing; language set explicitly; 8 kHz telephony audio handled (model trained on narrowband or resampled correctly); interim/final results and endpointing settings; keyterms/boosting for names, brands, numbers.
- **STT accuracy:** if the user has audio with checked transcripts, run `score_stt.py` (names, numbers and dates matter more than WER), grouped by accent and noise. Without it, say accuracy was not measured.
- **LLM:** model and temperature fit scripted calls; context size vs prompt + history; streaming on; tool-calling support; max tokens not truncating replies.
- **TTS:** voice supports the language and script the prompt outputs (romanized vs native script!); number/date normalisation; sample rate matched to telephony; streaming on; pronunciation of names.
- **Text between LLM and TTS:** markdown or emoji stripping; sentence aggregation so speech starts early.
- **Interruptions:** allow_interruptions on; what happens to half-spoken text in history.
- **Knowledge retrieval, if used:** relevant and current passages, added latency, what is said when nothing matches, answers that go beyond the source.
- **Fallbacks:** what happens when STT/TTS/LLM errors or times out (retry, apology line, end call).
Evidence = file:line. If you can't see a setting, say so in `summary` rather than guessing defaults.
