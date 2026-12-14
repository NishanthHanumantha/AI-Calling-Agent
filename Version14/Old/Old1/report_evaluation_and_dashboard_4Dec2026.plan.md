# Evaluation and dashboard in the report

Applied to `Version14/How_the_AI_Agent_Works_4Dec2026_A3.docx`.

Edit `Version14/How_the_AI_Agent_Works_4Dec2026_A3.docx` in place. Do not rebuild it from `Version14/docs/build_how_it_works.py`. Do not redraw Figures 1–4. Insert the new sections immediately before `5. What comes next:`, then renumber that heading to `7. What comes next:`.

New figures are editable Word shapes, drawn with `Version14/docs/word_flow.py` in the same way as the current figures. Each new figure is one row of short labels, not a poster. Use only colours already in the report legend, and do not add a colour. The judge is a slate box; its caption says it never speaks, so it is not read as the voice. A decision stays cream. The outcome to remember stays navy. Tables use the report’s existing table style.

The report already says, under “How a turn is spoken,” that Claude Opus (`claude-opus-5-5`) may score a saved call and never speaks. Add one clause there pointing to section 5. Leave that sentence’s meaning unchanged.

Two uses of Claude stay separate. `claude-opus-5-5` scores one finished local call. It does not choose the caller, and it does not change model weights. The caller was chosen by the 23 September 2026 comparison in `LLM_Evaluation/output/AI_Calling_Agent_LLM_Evaluation_Performance_Report.pdf`. That comparison has no single ranking. Sarvam speaks because grounding matched, the response was the shortest, and the language-model cost was the lowest.

## 5. How a call is scored, and how the caller was chosen

Write in the report’s plain voice.

**Figure 5. A finished local call is scored, then the script is revised.** One row:

- A person places the review call in the browser.
- The transcript and the project facts are saved.
- Claude Opus scores the saved call. It does not speak.
- The scorecard names one change.
- The written script is revised. The model weights are not fine-tuned.

One sentence under the figure: the scorecard also records when the call happened, the caller (`sarvam-105b-conversations`), the judge, and how many checks passed.

**Table. What the scorecard records.** Two columns, Part and What it records:

- Result: the caller, the judge, and how many checks passed
- What to change: one sentence
- Timing: speech to text, the model, the voice, and the whole turn
- Measured checks: a repeated question; whether the answer fitted; the path of the call; a visit offered too early; a second question in one reply; the configuration question asked again

**Table. The twelve scores.** Two columns, Check and A pass means:

- The reply: it addressed what the customer just said
- The next step: it matched that reply
- Facts: sizes, price, place, and amenities match the card and the brochure
- Grounding: the reply stays inside those facts
- Unsupported claims: no invented offer, price, or size
- Context: a stated choice is kept
- Stage: the stage matches what the customer is doing
- Conversation: one short reply, and one question
- Repeated question: a question is not asked again after it was answered
- Site visit: a visit is not offered while another question is open
- One question: the reply does not ask two questions
- Configuration: the configuration menu is not repeated after the customer left it open

**Figure 6. The same turns were given to four models. Sarvam is the caller.** One row of four equal cards, then one navy outcome:

- Sarvam 105B Conversations
- DeepSeek V4.1 Flash
- Claude Sonnet 4.6
- Claude Opus 4.8
- Outcome: Sarvam speaks. The response was the shortest, and the language-model cost was the lowest.

One sentence above the figure: on 23 September 2026 this was an offline comparison, not a phone call, and it is not a score of the script that speaks today. State the scale once: 15 runs, 131 customer turns, 520 model-turn evaluations, and 149 software tests kept separate. In the controlled English run, 12 turns each, every model was fully grounded and made no unsupported claim.

**Table. Controlled English comparison, 23 September 2026.** Columns: Model, Intent, Action, Factual, Average time, Language-model cost.

- Sarvam 105B: 100%, 89%, 90%, 8.46 seconds, about ₹0.46 a call
- DeepSeek V4.1 Flash: 89%, 100%, 80%, 8.98 seconds, about ₹0.50 a call
- Claude Sonnet 4.6: 100%, 100%, 90%, 12.80 seconds, about ₹6.03 a call
- Claude Opus 4.8: 89%, 89%, 90%, 10.73 seconds, about ₹13.70 a call

One sentence after the table: across the wider evidence, Sarvam’s average model time was 4.06 seconds, against 5.44, 6.32, and 7.69 seconds. Those times and rupee figures are the language model only. They exclude hearing, voice, and a phone line.

## 6. The call dashboard

No code and no addresses. The source for the fields is `Version14/local_call/calls.html` and `Version14/local_call/dashboard.py`.

**Figure 7. The dashboard goes from the counts, to the list, to one call.** Three boxes:

- Six counts across the top
- Search the list by name, project, or place
- Open one call

**Table. Counts across the top.** Columns: Count and Share of.

- Dialled calls: all saved calls on the list
- Connected calls: of dialled calls
- Customers spoke: of connected calls
- Visit agreed: of conversations
- Visit declined: of conversations
- Needs time: of conversations

One line under the table: how long the agent spoke, how long customers spoke, the average call, and the Sarvam amount. The amount is Sarvam only. A phone-line cost is added when a phone line is connected. A call that never got past the name is left off this list.

**Table. What one call shows.** Columns: Item and What you see.

- Pace: hearing, the decision, and the first voice
- What was learned: language, part of Bengaluru, place, project, purpose, and configuration
- Visit: the result, and the day and time when one was named
- Recording: the recording when one was saved
- Transcript: each agent line marked as a written sentence or as written by Sarvam 105B
- Card: the caller, the Sarvam amount, the response time, when the call happened, the project, and the visit result

## Check

Open the A3 document in Word. Confirm Figures 5–7 and the new tables sit before “What comes next,” Figures 1–4 are unchanged, and no box text is cut off. Do not change the PDF or the presentation.
