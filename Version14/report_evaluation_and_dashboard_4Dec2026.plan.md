# Evaluation and dashboard in the report

Next build. Do not start until asked.

Add two sections to the 4 December Word report: how a finished call is scored and how the caller was chosen, then what the call dashboard shows. The existing flowcharts and wording stay as they are.

Edit `Version14/How_the_AI_Agent_Works_4Dec2026_A3.docx` in place. Do not rebuild it from `Version14/docs/build_how_it_works.py`, and do not touch the flowcharts. Insert the new prose immediately before the paragraph `5. What comes next:`, then renumber that heading to `7. What comes next:`.

The report already says, under “How a turn is spoken,” that Claude Opus (`claude-opus-5-5`) may score a saved call and never speaks. Add one clause there pointing to the new section. Leave that sentence’s meaning unchanged.

Two different uses of Claude must stay separate. `claude-opus-5-5` scores one finished local call. It does not choose the caller, and it does not change model weights. The caller was chosen by the 23 September 2026 comparison in `LLM_Evaluation/output/AI_Calling_Agent_LLM_Evaluation_Performance_Report.pdf`. That comparison has no single ranking. The reason Sarvam speaks is the one the evidence supports: the same grounding as the other three, the shortest response, and the lowest language-model cost.

## 5. How a call is scored, and how the caller was chosen

Write in the report’s plain voice. Three short parts.

**A finished local call.** A person places the review call in the browser. When it ends, `claude-opus-5-5` reads the saved transcript and the project facts. It does not speak. It writes a scorecard: when the call happened, the caller (`sarvam-105b-conversations`), the judge, and how many checks passed. Then one line, “What to change.” Timing covers speech to text, the model, the voice, and the whole turn. The checks are a repeated question, whether the answer fitted, the path of the call, a visit offered too early, a second question in one reply, and the configuration question asked again. The twelve scores, in the report’s words, are: the reply addressed what was just said; the next step was right; facts matched the card and the brochure; the reply stayed inside those facts; no invented offer, price, or size; a stated choice was kept; the stage matched the customer; one short reply and one question; a question was not asked again; a visit was not offered too early; not more than one question; the configuration menu was not repeated after the customer left it open. A person uses “What to change” to revise the written script. The model weights are not fine-tuned.

**How the caller was chosen.** On 23 September 2026 the same customer turns were given to four models: Sarvam 105B Conversations, DeepSeek V4.1 Flash, Claude Sonnet 4.6, and Claude Opus 4.8. This was an offline comparison, not a phone call, and it is not a score of the script that speaks today. State the scale once: 15 runs, 131 customer turns, 520 model-turn evaluations, and 149 software tests kept separate. In the controlled English run, 12 turns each, every model was fully grounded and made no unsupported claim. Then one table, using the report’s existing table style:

- Sarvam: intent 100%, action 89%, factual 90%, average 8.46 seconds, about ₹0.46 a call
- DeepSeek: intent 89%, action 100%, factual 80%, average 8.98 seconds, about ₹0.50 a call
- Claude Sonnet 4.6: intent 100%, action 100%, factual 90%, average 12.80 seconds, about ₹6.03 a call
- Claude Opus 4.8: intent 89%, action 89%, factual 90%, average 10.73 seconds, about ₹13.70 a call

One sentence after the table: across the wider evidence, Sarvam’s average model time was 4.06 seconds, against 5.44, 6.32, and 7.69 seconds. Those times and rupee figures are the language model only. They exclude hearing, voice, and a phone line. Sarvam is the caller because grounding matched, the response was the shortest, and the language-model cost was the lowest.

## 6. The call dashboard

Describe the page opened from the local review call. No code and no addresses.

- Six counts across the top: dialled calls, connected calls, customers who spoke, visit agreed, visit declined, and needs time. Each share is of the group named under it.
- One line under the counts: how long the agent spoke, how long customers spoke, the average call, and the Sarvam amount. The amount is Sarvam only. A phone-line cost is added when a phone line is connected.
- The list can be searched by name, project, or place. A card shows the caller, the Sarvam amount, the response time, when the call happened, the project, and the visit result. A call that never got past the name is left off this list.
- Opening a call shows hearing, the decision, and the first voice; language, part of Bengaluru, place, project, purpose, configuration, and the visit, including the day and time; the recording when one was saved; and the transcript. Each agent line is marked as a written sentence or as written by Sarvam 105B.

The source for those fields is `Version14/local_call/calls.html` and `Version14/local_call/dashboard.py`.

## Check

Open the A3 document in Word and confirm the two new sections sit before “What comes next,” the four figures are unchanged, and the new tables are readable. Do not change the PDF or the presentation.
