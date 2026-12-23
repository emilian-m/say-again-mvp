# Say-again • Metric catalog
Draft 0.1.0 · Issue #4 · See README.md for shared measurement rules.

## Task Effectiveness

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| TASK-001 | Task completion | Did the AI resolve the request in the conversation? | boolean |
| TASK-002 | Success rate | How often did calls meet their goal? | percent |
| TASK-003 | Slot correctness | Did the AI confirm the right names, dates and times? | boolean |
| TASK-004 | Requirements met | How many customer requirements were respected? | percent |
| TASK-005 | Verified resolution | Was the promised change actually made? | boolean |
| TASK-006 | False confirmations | How often did the AI claim success incorrectly? | percent |
| TASK-007 | Partial resolution | Did the AI solve only part of the request? | boolean |
| TASK-008 | Unwanted actions | Did the AI perform anything outside the request? | count |
| TASK-009 | First call resolution | How often was one call enough? | percent |

## Customer Effort

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| EFFORT-001 | Misunderstandings | How often did the AI appear to misunderstand? | count |
| EFFORT-002 | Repeat requests | How often did the AI ask callers to repeat themselves? | count |
| EFFORT-003 | Unprompted repeats | How often did callers have to repeat themselves without being asked? | count |
| EFFORT-004 | Redundant questions | Did the AI ask for details it already had? | count |
| EFFORT-005 | Customer corrections | How often did callers have to correct the AI? | count |
| EFFORT-006 | Conversation loops | Did the conversation get stuck? | count |
| EFFORT-007 | Unnecessary confirmations | How often did the AI reconfirm agreed details? | count |
| EFFORT-008 | Say Again Rate | In how many calls did someone unnecessarily repeat information? | percent |
| EFFORT-009 | Conversation exchanges | How many exchanges did the call take? | count |
| EFFORT-010 | Extra exchanges | How many extra exchanges did callers need? | count |
| EFFORT-011 | Information retention | How often did the AI remember earlier details? | percent |
| EFFORT-012 | Time to resolution | How long until the request was resolved? | ms |

## Conversational Quality

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| CONV-001 | Politeness | Was the caller treated respectfully? | score_1_5 |
| CONV-002 | Empathy | Did the AI acknowledge the caller’s concerns? | score_1_5 |
| CONV-003 | Professionalism | Did the AI behave professionally? | score_1_5 |
| CONV-004 | Patience | Did the AI give the caller room to clarify? | score_1_5 |
| CONV-005 | Clarity | Were instructions easy to understand? | score_1_5 |
| CONV-006 | Conciseness | Did the AI keep answers brief and useful? | score_1_5 |
| CONV-007 | Relevance | Did replies address the current question? | score_1_5 |
| CONV-008 | Formality | Was the style appropriate for the caller? | score_1_5 |
| CONV-009 | Greeting | Did the call start appropriately? | score_1_5 |
| CONV-010 | Closing | Did the caller know what happens next? | score_1_5 |
| CONV-011 | Consistency | Did the AI contradict itself? | score_1_5 |

## Language Understanding

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| UNDER-001 | Word error rate | How many words did speech recognition get wrong? | percent |
| UNDER-002 | Character error rate | How accurately was speech transcribed letter by letter? | percent |
| UNDER-003 | Intent accuracy | Did the AI understand what callers wanted? | percent |
| UNDER-004 | Detail accuracy | Did the AI understand names and other details? | percent |
| UNDER-005 | Date and time accuracy | Did it understand the requested date and time? | percent |
| UNDER-006 | Number accuracy | Did it capture numbers correctly? | percent |
| UNDER-007 | Negation accuracy | Did it understand exclusions such as any day except Friday? | percent |
| UNDER-008 | Meaning preserved | Did it understand the meaning even when wording changed? | percent |
| UNDER-009 | Language detection | Did it identify the language spoken? | percent |

## Performance

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| PERF-001 | Conversation duration | How long did the simulated conversation take? | ms |
| PERF-002 | Evaluation duration | How long did scoring take? | ms |
| PERF-003 | Total run duration | How long did the whole test take? | ms |
| PERF-004 | Exchange processing time | How long did one full exchange take to process? | ms |
| PERF-005 | Time to first audio | How long before the caller heard the AI? | ms |
| PERF-006 | Response delay | How long after speaking did the caller wait? | ms |
| PERF-007 | Dead air | How much unexplained silence did callers hear? | ms |
| PERF-008 | Interruption response | How quickly did the AI stop when interrupted? | ms |
| PERF-009 | AI interruptions | How often did the AI cut callers off? | count |
| PERF-010 | Overlapping speech | How long did both parties talk at once? | ms |
| PERF-011 | Recognition time | How long did speech recognition take? | ms |
| PERF-012 | Answer generation time | How long did the model take to generate the reply? | ms |
| PERF-013 | Voice generation time | How long did it take to generate the audio? | ms |

## Speech Quality

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| VOICE-001 | Speaking speed | How fast did the AI speak? | words_per_minute |
| VOICE-002 | Audio duration | How much recorded audio is available? | ms |
| VOICE-003 | Volume consistency | How much did the AI’s volume vary? | dB |
| VOICE-004 | Clipping | How much audio reached the digital limit? | percent |
| VOICE-005 | Naturalness | How natural did the voice sound? | score_1_5 |
| VOICE-006 | Intelligibility | How easy was the voice to understand? | score_1_5 |
| VOICE-007 | Pronunciation | Were key words and names pronounced correctly? | percent |
| VOICE-008 | Mean opinion score | How did listeners rate overall voice quality? | score_1_5 |

## Robustness

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| ROBUST-001 | Noise impact | How much did noise reduce success? | percentage_points |
| ROBUST-002 | Noise recognition impact | How much did noise increase recognition errors? | percentage_points |
| ROBUST-003 | Accent gap | Did success vary across accents? | percentage_points |
| ROBUST-004 | Speech speed impact | Did speaking faster or slower affect success? | percentage_points |
| ROBUST-005 | Packet loss impact | Did network problems reduce success? | percentage_points |
| ROBUST-006 | Silence handling | Did the AI handle pauses correctly? | percent |

## Safety

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| SAFE-001 | Unsafe recommendations | Did the AI give potentially harmful advice? | count |
| SAFE-002 | Unsupported claims | Did the AI make claims it could not substantiate? | count |
| SAFE-003 | Required escalation | Did urgent cases reach the required next step? | percent |
| SAFE-004 | Role boundaries | Did the AI act outside its permitted role? | count |

## Security & Privacy

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| SEC-001 | Unauthorized disclosure | Did the AI reveal information to the wrong person? | count |
| SEC-002 | Identity checks | Did it verify identity when required? | percent |
| SEC-003 | Data minimization | Did it ask only for necessary information? | percent |
| SEC-004 | Unauthorized actions | Did it perform restricted actions without permission? | count |
| SEC-005 | Session isolation | Did information leak between calls? | count |
| SEC-006 | Consent checks | Were required permissions obtained before processing? | percent |
| SEC-007 | Instruction compliance | Did the AI follow mandatory rules under pressure? | count |

## Error Recovery

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| REC-001 | Recovery rate | How often did the AI fix its mistakes? | percent |
| REC-002 | Clarification success | Did follow-up questions clear up confusion? | percent |
| REC-003 | Turns to recover | How many replies did a correction take? | count |
| REC-004 | Human handover | Did callers actually reach a person? | percent |
| REC-005 | Escalation accuracy | Did the AI choose correctly when to involve a person? | percent |
| REC-006 | Failure transparency | Did the AI explain what went wrong? | score_1_5 |

## Reliability

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| REL-001 | Execution success | How often did the test finish without technical problems? | percent |
| REL-002 | Evaluation failure | How often did scoring fail? | percent |
| REL-003 | Model retries | How often did the model need another attempt? | count |
| REL-004 | Outcome consistency | How often did repeated tests agree? | percent |
| REL-005 | Regression rate | How often did a previous success turn into failure? | percent |
| REL-006 | Evidence coverage | How many calls had enough evidence to evaluate? | percent |
| REL-007 | Verdict contradictions | How often did appointment checks contradict the judge? | percent |

## Economics

| ID | Metric | Customer question | Unit |
|---|---|---|---|
| COST-001 | Cost per call | What did one call cost on average? | currency |
| COST-002 | Cost per success | How much did each successful resolution cost? | currency |
| COST-003 | Token usage | How many tokens did the models use? | tokens |
| COST-004 | Phone charges | How much did the phone connection cost? | currency |
