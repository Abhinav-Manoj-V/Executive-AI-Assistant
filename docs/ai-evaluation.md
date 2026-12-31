# AI and data-science evaluation methodology

## Reproducibility and configuration

Run the [evaluation commands](../evaluation/README.md) using the locked local Python environment, cached Whisper base and MiniLM, Project 2 PostgreSQL, Qdrant and Ollama Qwen3 4B. The experiment ran on Windows 11, Python 3.12.16 and 12 logical processors. Whisper ran CPU int8 with beam size 1 and zero temperature. The Ollama structured planner ran with temperature 0, a 4,096-token context and the configured output limit. The test data, outputs and references are synthetic. Live external writes were outside this run.

| Experiment | Sample and objective | Scoring |
|---|---|---|
| Intent and tool routing | 19 commands covering direct and paraphrased email/calendar, tasks, reminders, knowledge, briefings, multi-tool, missing details, unsupported intents and attempted permission/credential escalation. | Final intent agreement, full tool-sequence agreement, exact specified parameters, validated plan rate, and unexpected-tool rate. Compare mock rules, direct local LLM and the hybrid route. A valid plan does not imply operational task completion. |
| Retrieval and grounding | 6 documents and 7 questions. Five questions have independent fixture answer keys and two have no relevant source. One document contains an instruction-shaped distractor. | P@3 with a denominator of three, recall@3 and MRR on answerable questions, exact source text, fact markers and unsupported-query abstention. Same local model gets the same instructions with or without retrieved excerpts. |
| Speech recognition | 6 synthetic Windows default-voice samples with clear, slower, faster and seeded moderate added noise conditions. | WER and CER from edit distance against the author-provided utterances, transcription latency, and normalized recognized command recovery. No independent speaker, accent or live microphone dataset. |
| Meeting intelligence | 4 annotated transcripts with six actions and three decisions. The annotations were specified independently of the model output. | Exact line precision/recall/F1, decision accuracy by line, matched owner/deadline fields, source-line overview coverage and off-rubric output. Independent team annotation has not been performed. |
| Productivity | A synthetic application rehearsal, workflow poll mechanism replay, and machine keyword lookup comparison. | Actual elapsed time, API requests and output checks. Human completion time and approval review time need a participant study. No time-savings claim is derived from the machine comparison. |

## Human follow-up protocol

Run six equivalent paired tasks across manual and assistant-supported conditions: look up a meeting fact, draft an email, collect pre-briefing evidence, schedule a reviewed event, extract action items and assemble a daily brief. Use synthetic dossiers, rotate task order, reset state between each attempt, and time from seeing the instruction through the final approval or verified output. Record interactions, correctness, elapsed seconds and failures individually. Report the participant count and scope. A second reviewer should independently label extraction outputs before calculating agreement.

[Measured outcomes](experimental-results.md) · [Timing and resource evidence](performance-report.md)
