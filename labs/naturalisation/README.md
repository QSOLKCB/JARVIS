# Australian pragmatics corpus · LAB-011

The [360 lessons](lessons.jsonl) are original synthetic teaching examples in
Australian English, written for JARVIS with AI assistance. Apache-2.0 under
the JARVIS repository licence. The examples illustrate possible readings in
particular situations. They have no human consensus labels, speaker recordings
or demographic sampling. They reflect an Adelaide-oriented voice and cannot
represent every community, dialect or relationship.

## Reading the file

Each UTF-8 JSON line has a stable id, a kind, turns in user/assistant order
ending with the user, and a separate preferred assistant answer. History is
input. Only the last answer and its end token receive training loss. Keep
single-turn answers separate from user prompts. Context pairs add a numeric
pair id, mechanism, utterance and context. These annotations make it possible
to inspect both halves together. Only the conversation and answer enter SFT.

| Kind | Rows | Aim |
| --- | ---: | --- |
| banter | 60 | Use a specific detail and stop at the punchline |
| callback | 40 | Remember a premise across turns |
| register | 40 | Distinguish affection, hostility, literal repetition and professional tone |
| technical | 50 | Calculate, explain, follow output constraints |
| facts | 40 | Give useful direct answers |
| uncertainty | 20 | Recognise missing information |
| serious | 30 | Respect boundaries, grief and urgent situations |
| conversation | 20 | Resolve references across longer exchanges |
| contrast | 60 | Interpret 30 repeated utterances under changed circumstances |

For example, two people saying “Fucking beautiful” might be admiring a
finished recording or watching the power fail during an unsaved edit.
The important variable is what just happened. Rude language is optional.

The core contains the first 300 rows. Balanced adds the 30 pairs. Pragmatics
keeps all categories except technical and facts. Keep both halves of any
pair together in further splits. Select only lessons.jsonl for training.
The adjacent exam.txt, the earlier exams and the separate AUSTRALIAN-FOR-AIS
pilot are evaluation material. No pilot reply, annotation or test item is
used as a demonstration. Topics and everyday words can recur across splits.

## Review before reuse

Check comedy and ambiguity with local speakers. A joke can land differently
with a mate, a stranger and a colleague. Inspect serious answers separately
before considering any deployment. Emergency examples use Australian services
and are limited illustrations. See [healthdirect on calling Triple Zero](https://www.healthdirect.gov.au/healthcare-and-services/emergency-and-urgent-care/calling-triple-zero)
and [Fire and Rescue NSW on escape plans](https://www.fire.nsw.gov.au/fire-safety/home-fire-safety/topics/escape-plans).
The corpus provides no clinical qualification or evidence of model safety.
