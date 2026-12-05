# Version 14 stakeholder report

Next build. Do not start until asked. The Word report is the deliverable. The PowerPoint and the code-explanation file stay for a later pass, using this report as their source.

Write a new stakeholder Word report for Version 14 that explains the agent with four flowcharts and short tables. It revises the November notes against the current script-first code.

Save as `Version14/How_the_AI_Agent_Works_3Dec2026.docx`. Build it with `python-docx` in the project venv, using real Heading styles, Calibri, and captioned figures. Export a PDF beside it if Word or LibreOffice can convert; otherwise leave the PDF for the same follow-up as the slides.

## What the earlier documents contribute

Keep the story from `AICallingAgent_Oct9_Docs/AI_Calling_Agent_Development_Summary_Report_30Nov2026.docx`: the Python script chooses every spoken sentence, and Sarvam `sarvam-105b-conversations` is called only when the script has no line. The live review is the browser at `https://13.234.222.16/`. A review call has no dialed number, so it always starts as a first call.

Keep the diagram idea from `Scale_Framework/How_the_Call_Connects_17Nov2026_.docx`: Exotel carries sound and does not choose words; a diamond asks whether the script already has the sentence. Keep the color legend from `Version14/SOBHA_AI_Calling_Agent_Code_Guide_12Nov.docx`: navy for start and close, teal for the script, cream for a decision, green for a spoken line, rose for a model call. Draw the four new figures as PNGs with that legend and one sentence per box.

Leave out of this report:

- The September deck’s Twilio Gather, Amazon Polly, and “the model writes every reply.”
- The 11 November measured-call transcript, Bulbul v3 pricing, and the five-language pre-translation cost. Today’s voice is Bulbul `v4-flash`, speaker `ishita_enhi_customer`. Translation runs only for the language being spoken.
- Rupee-per-minute and latency tables. Those figures are from older passes and would be presented as current if copied here.
- Code listings, ports, and the test inventory. One closing sentence can say the offline tests lock the script gate. The later code file will name the functions.

Where the November notes disagree, the report follows the code. The purpose question is “Are you looking at this for your own use, or as an investment?” (`PURPOSE_QUESTION` in `Version14/local_call/projects.py`). The name question is spoken: “Thanks for taking the call. May I have your name, please?”

## Report outline

**1. What this agent does.** Half a page. An outbound assistant for SOBHA residential projects in Bengaluru. It qualifies the caller, offers a fitting project from the approved list, answers from that project’s facts, and offers one site visit. It is not a trained or fine-tuned model. The written script is the product; the language model fills a gap.

**2. How a turn works, without a phone line.** Flowchart 1. The browser records the microphone. A short speech gate (0.45 seconds) decides the customer has started speaking. Then:

- Speech to text: Sarvam Saaras `saaras:v4` (`https://api.sarvam.ai/speech-to-text`). Transcribe while the name is open; otherwise translate mode. Language is `en-IN` for the name, and `unknown` until the customer names a language.
- Decision: `Version14/app_v3.py` `handle_speech`. The script speaks if it has a line.
- Language model, only if the script has no line: Sarvam `sarvam-105b-conversations`.
- Translation, only if the spoken language is Hindi, Kannada, Tamil, Telugu, or Malayalam: Sarvam `sarvam-translate:v1`, formal, female. English is not translated.
- Voice: Sarvam Bulbul `bulbul:v4-flash`, speaker `ishita_enhi_customer`. Microsoft Edge `en-IN-NeerjaNeural` speaks only if Bulbul returns no audio.

A dashed side path shows telephony later. Exotel places the call and opens a live audio socket. `Version14/local_call/phone.py` passes the dialed number into the same `handle_speech` and the same voice. Exotel does not choose the words. The review page does not dial. A services table lists provider, model, what it does, and what it does not do. A post-call judge (`claude-opus-5-5`) may score a saved call; it never speaks, so it stays in one sentence under the table, not on the flowchart.

**3. How the script chooses the sentence.** Flowchart 2. Order of a call: greeting, name, part of Bengaluru (North, East, or South), configuration, purpose (own use or investment), place, one project offer, questions, then one site visit. A clear no closes. A request to wait holds. A later call with the same number loads the saved card before the greeting and skips steps already stored.

The diamond is the whole point: if the script owns the turn, it speaks the written line and the model is not called. The script owns the catalog questions, a yes or no to the offered project, purpose, price, location, and size from the project card, a floor plan (“Our sales advisor can share the floor plans”), and unstored details (maintenance, parking, RERA, possession, approval, builder: “That detail is not confirmed. Our sales advisor can share it.”). A short unrecognized reply is repeated, not sent to the model.

When the script has no line, facts are fetched before the model speaks. Project cards come from `Brochure/Sobha_Functional_Projects_data.xlsx`, loaded in `Version14/local_call/projects.py`. Brochure passages come from the PDFs of the projects in focus only, ranked locally by TF-IDF cosine (0.55), keyword overlap (0.25), and intent (0.20). At most four passages, capped at 2,200 characters. There is no embedding service. A short table lists the guardrails in plain language: answer only the point asked, say a missing fact is not confirmed, do not invent discounts or competitor comparisons, do not book a visit, reply with only the words to speak.

**4. When the language model is called.** Flowchart 3. Two doors, both in `app_v3.py`:

- `generate_response` for a project question the card does not answer (amenities go through the brochure passage; if the passage does not support them, the spoken line is “The amenity details are not confirmed” and the model is not called).
- `unmatched_model_answer` for a remark the script does not own. That call does not receive brochure text. The reply may not ask a question, name a price, or name a project that was not selected.

What `generate_response` sends: the system prompt, the customer’s words, the topic, the stage, preferences already stated, the last question, a short “Previous call” block on a return call, the card of each project in focus, and the brochure excerpts. Temperature 0.1, at most 180 tokens. If no project has been accepted, the focus is Townpark. An offered-but-not-accepted project is not sent as the focus.

After the model replies, the script drops or replaces sentences that invent a discount, a percent, an amenity, a floor plan, or a size that is not in the supplied facts. An empty or unsafe reply becomes a written fallback. If the cleaned answer repeats the previous line, the script asks the next question instead. A table pairs each guardrail with the failure it prevents.

**5. How a project is chosen.** Flowchart 4. `matching_projects` keeps a project only when it fits the stored part, place, bedroom count, and budget ceiling. A place the customer misspells is corrected to a catalog place before that filter runs; the report states that in one sentence and leaves the spelling rules for the later code file.

- More than two matches and no place yet: ask which of those places is closer. Those projects stay pending.
- Two matches: say both starting prices and ask which one, or both.
- One match: offer that project (“Would you be interested to know about the project?”). A yes, including “interested to know about it” and “sounds good,” moves it from pending to active and opens its brochure.
- No match: the nearest project is mentioned, and the sales advisor can look further.

A project that was only offered is offered again on a later call. An open project continues with “anything else about the project.” “Will check and confirm later” returns to the visit question. A booked visit or a clear no is said once and qualification does not start again. A table lists the memory fields that matter: name, part, place, bedrooms, configuration, purpose (`live` or `investment`), active projects, pending projects, visit outcome, and callback time.

**6. What comes next.** Three short lines. The review call is still the browser. The phone path is the Exotel socket above, not a second agent. A slide deck and a code explanation will be prepared from this document; they are not in this file.

## How it will be written

One Python builder under `Version14/docs/` generates the four PNGs and the docx, then is left in the tree so the same outline can feed the later slides. Figures use the shared legend and no function names in the boxes. Stakeholder sentences name the service and the rule; the later code file will attach `handle_speech`, `generate_response`, `retrieve_context`, and `matching_projects` to those same boxes.

Checked before the file is treated as done: the four figures match the code paths above, the purpose and name questions match the strings in `projects.py` and `app_v3.py`, and the docx opens with a heading outline a slide deck can follow one-for-one.

## Todos

- Draw four legend-matched flowcharts: turn path with a dashed Exotel side path, script decision and fact sources, the two model doors and post-checks, and project matching from stored preferences.
- Build `How_the_AI_Agent_Works_3Dec2026.docx` with headings, the four figures, and the services, guardrail, and memory tables. Follow the current code where the November notes disagree.
- Read the finished document against `app_v3.py` and `projects.py` for the spoken questions, model IDs, and the script-first rule. Export a PDF if a converter is available.
