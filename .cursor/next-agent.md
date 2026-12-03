# Continue here

SOBHA Bengaluru calling agent. Work only in Version14. Versions 3–13 are frozen. Repo: `c:\Users\nishanth.h\ai-calling-agent`, branch main. Do not commit unless asked. Do not commit recordings, `.env`, debug logs, or `Version14/local_call/runs/customers/`.

The Python script chooses every spoken sentence. Sarvam `sarvam-105b-conversations` is called only when the script has no line. Tests are offline: no server, no review link, no microphone. From `Version14`, use `c:\Users\nishanth.h\ai-calling-agent\venv\Scripts\python.exe -m pytest`. PowerShell uses `;`, not `&&`.

## Call

Greeting, then name, part of Bengaluru, configuration, purpose, place, then the project, then a visit. Memory fields that matter: `customer_name`, `customer_part`, `customer_place`, `customer_bedrooms`, `customer_configuration`, `customer_purpose` (`live` or `investment`), `active_project_ids`, `pending_project_ids`, `visit_outcome` (`Clear yes`, `Clear no`, `Will check and confirm later`), `callback_when`.

Review link `https://13.234.222.16/` has no dialed number, so it always starts as a first call. A phone call carries the number. The same-run dialer still does not ring a number again after that call has closed.

## Files

- `Version14/app_v3.py` — conversation. `handle_speech`, `voice(number)`, `begin_call`, `opening_line`, `_resume_line`, `_accepts_the_offer`.
- `Version14/local_call/projects.py` — catalog and `_with_place_spellings`.
- `Version14/local_call/customer_memory.py` — one JSON card per number, keyed by the last 10 digits, under `runs/customers/`. A call where the customer never spoke does not replace the card.
- `Version14/local_call/server.py` — saves the card in `_save_and_score`. Do not add pronunciation spellings to the STT hint list.
- `Version14/local_call/phone.py` — passes the dialed number into `voice`.
- `Version14/tests/test_customer_memory.py` — first call, same digits, Valley View resume, deferred visit, open project with no visit, silent call.

## Already done

Place spellings: drop a, e, i, o, u, and h, treat c and k as the same sound. A word of at least eight letters, or two adjacent words, rewrites to one catalog place. One consonant away only when every other place is farther. A tie stays unchanged. The one-letter rule and the Sarjapur `sar…pur` rule stay.

A yes to one offered project includes “interested to know about it” and “sounds good”. A separate question, such as amenities, still calls the model.

A later call loads the card before the greeting. A yes skips steps already stored. A known project continues with “anything else about the project”. A project that was only offered is offered again. “Will check and confirm later” returns to “Would you like to schedule a site visit…”. A booked visit or a clear no is said once and qualification does not start again. The model prompt includes a short “Previous call” block when the script has no line.

Checked offline, no phone: Purnachandra continues from SOBHA Valley View near Banashankari. Rahul (Townpark) and Kavya (Neopolis) return to the deferred visit. Milan (Insignia) continues the open project. A different number still hears the first greeting. `tests/test_customer_memory.py`: 8 passed.

## Next build

Stakeholder Word report. Plan: `Version14/how_the_ai_agent_works_3Dec2026.plan.md`. Output: `Version14/How_the_AI_Agent_Works_3Dec2026.docx`. Four flowcharts (turn path with a dashed Exotel side path, script decision and fact sources, the two model doors and post-checks, project matching). Slides and a code-explanation file come later from that document. Do not start the report until asked.
