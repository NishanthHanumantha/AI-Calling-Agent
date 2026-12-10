import os
import re
import math
import html
import traceback
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import fitz
import requests
from dotenv import load_dotenv

load_dotenv()

from collections import Counter
from fastapi import FastAPI, Form, Request
from fastapi.responses import Response

from local_call import projects as catalog

app = FastAPI()

# =====================================================
# CONFIG
# =====================================================

SARVAM_API_KEY = os.getenv("SARVAM_API_KEY")
SARVAM_URL = "https://api.sarvam.ai/v1/chat/completions"
MODEL = "sarvam-105b-conversations"
BROCHURE_FILE = "sobha-townpark-brochure.pdf"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BROCHURE_PATH = os.path.join(os.path.dirname(BASE_DIR), "Brochure", BROCHURE_FILE)
MAX_FAQ_TURNS = 8
LOW_RETRIEVAL_SCORE = 0.12

# Polly.Aditi is the most widely supported Indian-English voice on Twilio.
# Set TWILIO_SAY_VOICE=Polly.Aditi-Neural in the environment only if your account supports it.
TWILIO_SAY_VOICE = os.getenv("TWILIO_SAY_VOICE", "Polly.Aditi")

# Do not set language on <Say> for Polly — some accounts error with language+voice combo ("application error").

# Gather: longer wait + fixed pause after speech reduces early cut-off from background noise
GATHER_TIMEOUT = "30"

MAX_EMPTY_RETRIES = 3

# Canonical visit slots (spoken + STT hints)
VISIT_SLOTS_SPOKEN = "ten A M, eleven thirty A M, four P M, or six P M"
BOOKABLE_SLOTS = ("10:00 AM", "11:30 AM", "4:00 PM", "6:00 PM")

# Twilio speech hints improve STT accuracy for expected customer words
SPEECH_HINTS = (
    "amenities, pricing, location, floor plan, configuration, "
    "site visit, yes, no, ten am, eleven thirty am, four pm, six pm"
)

# =====================================================
# PROJECT KNOWLEDGE BASE (used when brochure lacks details)
# =====================================================

PROJECT_KB = {
    "project_name": "SOBHA Townpark",
    "brand": "Sobha Limited",
    "city": "Bengaluru",
    "theme": "New York-themed luxury apartments",
    "location": "Near Electronic City on Hosur Road, Bengaluru",
    "starting_price": "INR 1.65 Crore",
    "configurations": "1 BHK, 2 BHK, 3 BHK and 4 BHK apartments",
    "amenities": (
        "clubhouses, swimming pools, sports courts, landscaped gardens, "
        "kids play areas, forest grove and camping grounds"
    ),
    "possession": "Please check with our sales team for the latest possession timeline",
    "payment": "Flexible payment plans and home loan assistance are available",
}

# Brochure super-built-up sizes, one row per configuration, so a 3 BHK reply cannot borrow a 2 BHK size.
UNIT_SIZES = {
    "1 BHK": "1 BHK Luxe is 754 sq. ft.",
    "2 BHK": "2 BHK Luxe is 1240 to 1248 sq. ft. 2 BHK Grande is 1337 to 1678 sq. ft.",
    "3 BHK": "3 BHK Luxe is 1506 to 1514 sq. ft. 3 BHK Grande is 1842 to 2547 sq. ft.",
    "4 BHK": "4 BHK Grande is 2203 to 2846 sq. ft.",
}

# =====================================================
# MEMORY STORE
# =====================================================

conversation_memory = {
    "stage": "greeting",
    "faq_count": 0,
    "last_intent": None,
    "visit_preference": None,
    "awaiting_visit_decision": False,
    "visit_day": None,
    "selected_slot": None,
    "visit_outcome": None,
    "empty_retry_count": 0,
    "slot_pick_retries": 0,
    "customer_locality": None,
    "customer_configuration": None,
    "last_agent_question": None,
    "configuration_asked": False,
    "customer_variant": None,
    "size_decided": False,
    "size_closed_before_turn": False,
    "last_spoken_reply": None,
    "declined_topics": [],
    "covered_topics": [],
    "open_topics": [],
    "customer_purpose": None,
    "visit_offered": False,
    "fallback_asked": False,
    "theme_spoken": False,
    "price_stated": False,
    "payment_stated": False,
    "open_project_asked": False,
    "awaiting_callback": False,
    "awaiting_callback_time": False,
    "callback_when": None,
    "question_after_hold": "",
    "catalog_flow": False,
    "catalog_done": False,
    "part_asked": False,
    "part_skipped": False,
    "customer_part": None,
    "customer_place": None,
    "customer_name": None,
    "awaiting_name": False,
    "name_reasked": False,
    "opening_text": "",
    "customer_bedrooms": None,
    "config_prompted": False,
    "configuration_skipped": False,
    "purpose_prompted": False,
    "purpose_skipped": False,
    "wants_plot": False,
    "price_ceiling": None,
    "price_strict": False,
    "awaiting_suggestion": False,
    "pending_project_ids": [],
    "active_project_ids": [],
    "narrow_asked": False,
    "pair_briefed": False,
    "pair_overview_spoken": False,
    "location_detail_spoken": False,
    "last_location_line": "",
    "customer_language": "en-IN",
    "language_explicit": False,
    "dialed_number": "",
    "returning": False,
    "previous_turns": [],
    "prior_calls": 0,
    "unstored_topics": [],
    "open_question": None,
    "speech_language": "en-IN",
    "clause_pairs": [],
}

# =====================================================
# STOPWORDS
# =====================================================

STOPWORDS = {
    "the", "and", "is", "in", "at", "of", "for", "to", "with",
    "a", "an", "our", "from", "on", "that", "it", "are", "this",
    "as", "be", "by", "or", "was", "will", "have", "has", "what",
    "how", "tell", "me", "about", "you", "your", "can", "could",
    "would", "like", "know", "please", "want", "any", "more",
}

INTENT_KEYWORDS = {
    "amenities": [
        "amenit", "clubhouse", "club house", "pool", "swimming",
        "kids", "gym", "sports", "wellness", "garden", "landscape",
        "play area", "jogging", "tennis", "badminton", "spa",
        "fitness", "recreation", "facilities",
    ],
    "pricing": [
        "price", "cost", "rate", "budget", "pricing", "offer",
        "payment", "emi", "sqft", "square feet", "per sq", " lakh",
        " crore", "affordable", "expensive", "how much",
    ],
    "location": [
        "location", "where", "hosur", "electronic city", "connectivity",
        "near", "nearby", "road", "airport", "school", "hospital",
        "office", "it hub", "metro", "distance", "address", "bengaluru",
        "bangalore",
    ],
    "floorplan": [
        "floor", "plan", "layout", "configuration", "configurations",
        "bhk", "bedroom", "sq ft", "sqft", "carpet", "super built",
        "unit", "apartment size", "1 bhk", "2 bhk", "3 bhk", "4 bhk",
    ],
}

INTENT_QUERY_EXPANSION = {
    "amenities": "clubhouse swimming pool sports gym kids play area wellness amenities facilities",
    "pricing": "price cost rate pricing payment offer per square feet starting price",
    "location": "location Electronic City Hosur Road Bengaluru connectivity nearby schools offices",
    "floorplan": "floor plan layout 1 BHK 2 BHK 3 BHK configuration carpet area",
    "general": "SOBHA Townpark luxury residential apartment New York themed",
}

CANONICAL_NO_INFO = (
    "I'm sorry, I don't have that detail right now; our sales team can share the latest information."
)

# Common Twilio STT mis-hearings after the qualify prompt
STT_MISHEAR_MAP = {
    r"^(yes[, ]*)?(it is|it's|its|it\'s)\.?$": "amenities",
    r"^(yes[, ]*)?(a menities|amenties|amenity)\.?$": "amenities",
    r"^pricing\.?$": "pricing",
    r"^location\.?$": "location",
    r"^(floor plan|floorplan|configuration|configurations)\.?$": "floor plan",
}

# =====================================================
# PDF CLEANING & CHUNKING
# =====================================================


def clean_pdf_text(text):
    """Strip noisy page headers, footers, and normalize whitespace."""
    text = re.sub(r"\s+", " ", text)
    junk_patterns = [
        r"CONTENTS",
        r"SOBHA Legacy",
        r"Neighbourhood",
        r"Master Plan",
        r"Interiors",
        r"Testimonials",
        r"Artist.?s Impression",
        r"Concept Image",
        r"PORTFOLIO OF EXCELLENCE",
        r"PASSION\. INKED WITH PERFECTION",
        r"\d+ of \d+",
    ]
    for pattern in junk_patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)
    return text.strip()


def load_pdf_text(pdf_path):
    """Load all brochure text from the PDF file."""
    doc = fitz.open(pdf_path)
    pages = []
    for page in doc:
        page_text = page.get_text("text")
        pages.append(clean_pdf_text(page_text))
    doc.close()
    return "\n".join(pages)


def chunk_text(text, chunk_size=900, overlap=150):
    """Create overlapping chunks that preserve context for retrieval."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks = []
    current_chunk = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(current_chunk) + len(sentence) + 1 <= chunk_size:
            current_chunk = f"{current_chunk} {sentence}".strip()
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())
            overlap_words = current_chunk.strip().split()[-max(1, overlap // 6):]
            current_chunk = f"{' '.join(overlap_words)} {sentence}".strip()

    if current_chunk:
        chunks.append(current_chunk.strip())

    return [chunk for chunk in chunks if len(chunk) > 60]


def tokenize(text):
    """Normalize text into tokens for similarity scoring."""
    return [
        token
        for token in re.findall(r"[a-zA-Z0-9']+", text.lower())
        if token not in STOPWORDS and len(token) > 1
    ]


def build_tfidf_vectors(chunks):
    """Build normalized TF-IDF vectors for brochure chunks."""
    doc_tokens = [tokenize(chunk) for chunk in chunks]
    doc_count = len(doc_tokens)
    df = Counter()

    for tokens in doc_tokens:
        for term in set(tokens):
            df[term] += 1

    idf = {
        term: math.log((1 + doc_count) / (1 + count)) + 1.0
        for term, count in df.items()
    }

    vectors = []
    for tokens in doc_tokens:
        tf = Counter(tokens)
        vec = {term: freq * idf.get(term, 0.0) for term, freq in tf.items()}
        length = math.sqrt(sum(value * value for value in vec.values()))
        vectors.append(
            {term: value / length for term, value in vec.items()} if length > 0 else {}
        )

    return vectors


def cosine_similarity(vec1, vec2):
    """Compute cosine similarity between two sparse vectors."""
    if not vec1 or not vec2:
        return 0.0
    return sum(vec1.get(term, 0.0) * vec2.get(term, 0.0) for term in vec1)


def keyword_overlap_score(query_tokens, chunk_text):
    """Score chunk by direct keyword overlap with the user query."""
    chunk_tokens = set(tokenize(chunk_text))
    if not query_tokens or not chunk_tokens:
        return 0.0
    overlap = sum(1 for token in query_tokens if token in chunk_tokens)
    return overlap / len(query_tokens)


def intent_keyword_score(intent, chunk_text):
    """Boost chunks that contain intent-specific brochure terms."""
    chunk_lower = chunk_text.lower()
    keywords = INTENT_KEYWORDS.get(intent, [])
    if not keywords:
        return 0.0
    hits = sum(1 for keyword in keywords if keyword in chunk_lower)
    return hits / len(keywords)


# =====================================================
# BROCHURE PREPARATION (never crash startup if PDF missing)
# =====================================================

try:
    pdf_text = load_pdf_text(BROCHURE_PATH)
    brochure_chunks = chunk_text(pdf_text)
    brochure_vectors = build_tfidf_vectors(brochure_chunks)
except Exception as brochure_exc:
    print("BROCHURE LOAD FAILED:", brochure_exc)
    traceback.print_exc()
    pdf_text = ""
    brochure_chunks = []
    brochure_vectors = []

print("=" * 50)
print("BROCHURE LOADED")
print("TOTAL CHUNKS:", len(brochure_chunks))
print("=" * 50)

# =====================================================
# STT CORRECTION
# =====================================================


def correct_stt(user_text, stage=None):
    """
    Fix common Twilio speech-to-text errors using stage context.
    Example: customer says 'AMENITIES' but STT returns 'It is.'
    """
    original = user_text.strip()
    if not original:
        return original

    normalized = re.sub(r"\s+", " ", original.lower()).strip()
    if re.search(r"\bgranded\b", normalized):
        original = re.sub(r"(?i)\bgranded\b", "Grande", original)
        normalized = normalized.replace("granded", "grande")

    last_question = (conversation_memory.get("last_agent_question") or "").lower()
    original = _restore_west_bengaluru(original)
    normalized = re.sub(r"\s+", " ", original.lower()).strip()
    if is_bare_configuration_word(original):
        return original
    if re.match(r"^(configuration|configurations)\.?$", normalized) and re.search(
        r"\b(configuration|luxe|grande|layout)\b", last_question
    ):
        return original

    for pattern, replacement in STT_MISHEAR_MAP.items():
        if re.match(pattern, normalized, flags=re.IGNORECASE):
            print(f"STT CORRECTION: '{original}' -> '{replacement}'")
            return replacement

    # "East Bengaluru" answers the part question. It is not a request to hear about location.
    if catalog.part_of_city(original):
        return original
    if re.search(r"part of bengaluru|which part of", last_question):
        return original

    # After the qualify prompt, a short topic label is usually a menu pick.
    # Do not rewrite an actual question or concern into that label.
    if stage in ("qualify", "answer_faq") and len(normalized.split()) <= 4:
        if extract_configuration(original):
            return original
        if re.search(r"\b(luxe|grande)\b", normalized):
            return original
        if re.search(r"\b(size|range|luxe|grande|sq\. ft|square feet)\b", last_question) and re.search(
            r"\d{3,4}|square|sq\.?\s*ft|luxe|grande", normalized
        ):
            return original
        if re.search(r"\b(what|how|why|when|where|who|offer|expensive|far|distance)\b|\?", normalized):
            return original
        for intent, keywords in INTENT_KEYWORDS.items():
            if any(keyword in normalized for keyword in keywords):
                topic = {
                    "amenities": "amenities",
                    "pricing": "pricing",
                    "location": "location",
                    "floorplan": "floor plan and configurations",
                }.get(intent)
                if topic:
                    print(f"STT TOPIC DETECTED: '{original}' -> intent '{intent}'")
                    return f"tell me about {topic}"

    return original


def _restore_west_bengaluru(text):
    """'West Bengal' in this Bengaluru call is West Bengaluru with the ending dropped."""
    about = " ".join((
        conversation_memory.get("last_agent_question") or "",
        conversation_memory.get("last_spoken_reply") or "",
    )).lower()
    if (
        "bengaluru" not in about
        and "bangalore" not in about
        and not conversation_memory.get("catalog_flow")
    ):
        return text
    return re.sub(r"(?i)\bwest bengal\b", "West Bengaluru", text)


def _names_west_bengaluru(text):
    """The customer named West, which is not one of the three Bengaluru parts."""
    low = (text or "").lower()
    if re.search(r"\bwest(?:ern)?\s+bengal", low):
        return True
    last = (conversation_memory.get("last_agent_question") or "").lower()
    if "part of bengaluru" in last or "which part" in last:
        return re.search(r"\bwest(?:ern)?\b", low) is not None
    return False


def say_block(text, escape_content=True):
    """TTS with Polly Indian English (no language attr — avoids Twilio/Polly errors)."""
    inner = escape_twiml(text) if escape_content else text
    return f'<Say voice="{TWILIO_SAY_VOICE}">{inner}</Say>'


def gather_block(prompt_text):
    """Gather with hints, en-IN, and timeouts that tolerate light background noise."""
    remember_spoken(prompt_text)
    safe = escape_twiml(prompt_text)
    hints_attr = html.escape(SPEECH_HINTS, quote=True)
    return f"""
<Gather
input="speech"
action="https://s-ai-calling-agent.duckdns.org/handle-speech"
method="POST"
actionOnEmptyResult="true"
timeout="{GATHER_TIMEOUT}"
speechTimeout="5" speechModel="experimental_utterances"
hints="{hints_attr}"
language="en-IN">
{say_block(safe, escape_content=False)}
</Gather>
"""


def visit_schedule_question():
    """Single wording for 'would you like to schedule a visit' (avoid asking twice)."""
    projects = _focused_projects()
    if len(projects) == 1:
        return f"Would you like to schedule a site visit to {projects[0]['spoken']}?"
    if len(projects) == 2:
        return (
            f"Would you like to schedule a site visit to {projects[0]['spoken']} "
            f"and {projects[1]['spoken']}?"
        )
    return "Would you like to schedule a site visit?"


def parse_bookable_slot(speech):
    """Map customer speech to one of the four fixed slots."""
    if not speech or not speech.strip():
        return None
    t = speech.lower().strip()
    t = re.sub(r"[^\w\s:./]", " ", t)
    t = re.sub(r"\s+", " ", t)

    if re.search(r"11\s*[:.]?\s*30|eleven\s*thirty|11\s*30", t):
        return "11:30 AM"
    if "ten" in t or re.search(r"\b10\b", t):
        return "10:00 AM"
    if "six" in t or re.search(r"\b6\s*(pm)?\b", t) or re.search(r"\b18\s*h", t):
        return "6:00 PM"
    if "four" in t or re.search(r"\b4\s*(pm)?\b", t) or re.search(r"\b16\s*h", t):
        return "4:00 PM"

    if "first" in t or "earliest" in t:
        return "10:00 AM"
    if "second" in t:
        return "11:30 AM"
    if "third" in t:
        return "4:00 PM"
    if "last" in t or "fourth" in t or "final" in t:
        return "6:00 PM"

    return None


def chosen_day(text):
    """The day they named, without the rest of the sentence."""
    match = re.search(
        r"\b((?:this|next)\s+)?(today|tomorrow|weekend|weekends|weekday|weekdays|"
        r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        (text or "").lower(),
    )
    if not match:
        return None
    prefix = (match.group(1) or "").strip()
    day = match.group(2)
    if day == "weekends":
        day = "weekend"
    elif day == "weekdays":
        day = "weekday"
    elif day not in {"today", "tomorrow", "weekend", "weekday"}:
        day = day.capitalize()
    if prefix:
        return f"{prefix} {day}"
    return day


_MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)
_CLOCK_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}


def _calendar_day(text):
    """15 December, or December 15, kept as a visit day."""
    months = "|".join(_MONTHS)
    low = (text or "").lower()
    match = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({months})\b", low)
    if match:
        return f"{int(match.group(1))} {match.group(2).capitalize()}"
    match = re.search(rf"\b({months})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", low)
    if match:
        return f"{int(match.group(2))} {match.group(1).capitalize()}"
    return None


_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def _call_date():
    """The date of the call in India, including a late evening."""
    try:
        return datetime.now(ZoneInfo("Asia/Kolkata")).date()
    except ZoneInfoNotFoundError:
        return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()


def _date_label(day):
    return f"{day.day} {day.strftime('%B')}"


def _dated_from_named(named, call_date):
    """Saturday on 30 November is 5 December. Today stays the call date."""
    low = (named or "").lower().strip()
    if low == "today":
        return _date_label(call_date)
    if low == "tomorrow":
        return _date_label(call_date + timedelta(days=1))
    word = low.split()[-1] if low else ""
    if word not in _WEEKDAYS:
        return named
    ahead = (_WEEKDAYS[word] - call_date.weekday()) % 7
    return _date_label(call_date + timedelta(days=ahead))


def _visit_day_label(text):
    """A weekday becomes the call's date. A spoken calendar date stays as said."""
    named = chosen_day(text)
    if named:
        return _dated_from_named(named, _call_date())
    return _calendar_day(text)


def _format_clock(hour, minute, marker):
    if hour > 23 or minute > 59 or hour < 0 or minute < 0:
        return None
    if marker == "pm" and 13 <= hour <= 23:
        hour -= 12
    elif marker == "am" and hour == 0:
        hour = 12
    elif marker == "am" and hour > 12:
        hour -= 12
    elif not marker:
        if hour == 0:
            hour, marker = 12, "am"
        elif hour == 12:
            marker = "pm"
        elif hour > 12:
            hour -= 12
            marker = "pm"
        elif hour >= 8:
            marker = "am"
        else:
            marker = "pm"
    if not 1 <= hour <= 12:
        return None
    return f"{hour}:{minute:02d} {marker.upper()}"


def chosen_time(text):
    """A clock time from the sentence. Any hour counts, not only the old four slots."""
    months = "|".join(_MONTHS)
    low = (text or "").lower()
    low = low.replace("a.m.", "am").replace("p.m.", "pm").replace("a.m", "am").replace("p.m", "pm")
    low = re.sub(r"\ba\s+m\b", "am", low)
    low = re.sub(r"\bp\s+m\b", "pm", low)
    low = re.sub(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:{months})\b", " ", low)
    low = re.sub(rf"\b(?:{months})\s+\d{{1,2}}(?:st|nd|rd|th)?\b", " ", low)
    if re.search(r"\b(pm|evening|afternoon|night)\b", low):
        marker = "pm"
    elif re.search(r"\b(am|morning|forenoon)\b", low):
        marker = "am"
    else:
        marker = ""
    match = re.search(r"\b(\d{1,2})\s*[:.]\s*(\d{2})\b", low)
    if match:
        return _format_clock(int(match.group(1)), int(match.group(2)), marker)
    words = "|".join(_CLOCK_WORDS)
    match = re.search(rf"\b({words})\s+thirty\b", low)
    if match:
        return _format_clock(_CLOCK_WORDS[match.group(1)], 30, marker)
    if marker:
        match = re.search(r"\b(\d{1,2})\b", low)
        if match and 1 <= int(match.group(1)) <= 12:
            return _format_clock(int(match.group(1)), 0, marker)
        match = re.search(rf"\b({words})\b", low)
        if match:
            return _format_clock(_CLOCK_WORDS[match.group(1)], 0, marker)
    part = None
    part_at = -1
    for word, label in (
        ("forenoon", "Forenoon"),
        ("morning", "Morning"),
        ("noon", "Noon"),
        ("afternoon", "Afternoon"),
        ("evening", "Evening"),
        ("night", "Night"),
    ):
        found = re.search(rf"\b{word}\b", low)
        if found and found.start() >= part_at:
            part = label
            part_at = found.start()
    return part


# =====================================================
# PROJECT KB HELPERS
# =====================================================


def _focused_projects():
    """The projects this turn may speak about. Townpark remains the default."""
    ids = conversation_memory.get("active_project_ids") or []
    chosen = [catalog.BY_ID[item] for item in ids if item in catalog.BY_ID]
    return chosen or [catalog.townpark()]


def kb_context_for_intent(intent):
    """Build structured knowledge-base context for the LLM."""
    focus = _focused_projects()
    if len(focus) > 1 or focus[0]["id"] != "sobha-townpark":
        lines = ["Do not mix prices or sizes across projects."]
        lines.extend(catalog.card(project) for project in focus)
        return "\n".join(lines)
    lines = [
        f"Project: {PROJECT_KB['project_name']}",
        f"Brand: {PROJECT_KB['brand']}",
        f"Theme: {PROJECT_KB['theme']}",
        f"Location: {PROJECT_KB['location']}",
        f"Starting price: {PROJECT_KB['starting_price']}",
        f"Configurations: {PROJECT_KB['configurations']}",
        f"Amenities: {PROJECT_KB['amenities']}",
        f"Payment: {PROJECT_KB['payment']}",
    ]
    if intent == "pricing":
        lines.insert(0, "Use starting price and payment details for pricing questions.")
    elif intent == "amenities":
        lines.insert(0, "Use amenities list for amenities questions.")
    elif intent == "location":
        lines.insert(0, "Use location details for location questions.")
    elif intent == "floorplan":
        lines.insert(0, "Use configurations for layout and BHK questions.")
        stated = conversation_memory.get("customer_configuration")
        if stated in UNIT_SIZES:
            lines.insert(
                0,
                "Use only these sizes for the stated configuration. "
                f"{UNIT_SIZES[stated]}",
            )
        else:
            lines.insert(
                0,
                "Use only these sizes, and do not swap Luxe and Grande. "
                + " ".join(UNIT_SIZES[key] for key in ("1 BHK", "2 BHK", "3 BHK", "4 BHK")),
            )
    return "\n".join(lines)


def answer_from_kb(intent):
    """Direct spoken answer from project knowledge base (no LLM)."""
    focus = _focused_projects()
    if len(focus) > 1 or focus[0]["id"] != "sobha-townpark":
        if intent == "location":
            return catalog.location_line(focus, name_projects=True)
        sentences = []
        for project in focus:
            if intent == "pricing":
                if project["price_known"]:
                    sentences.append(f"{project['spoken']} starts from {project['price_spoken']}.")
                else:
                    sentences.append(
                        f"The price for {project['spoken']} will be discussed by our sales advisor."
                    )
            elif intent == "floorplan":
                sentences.append(_home_line(project, include_size=True))
            elif intent == "amenities":
                sentences.append(
                    f"I don't have that detail for {project['spoken']} right now; "
                    "our sales team can share the latest information."
                )
            else:
                sentences.append(
                    f"{project['spoken']} is {project['theme']} at {project['location']}."
                )
        return " ".join(sentences)
    if intent == "pricing":
        return (
            f"SOBHA Townpark starts from {PROJECT_KB['starting_price']}, "
            f"depending on the configuration and floor. {PROJECT_KB['payment']}."
        )
    if intent == "amenities":
        return (
            f"SOBHA Townpark offers {PROJECT_KB['amenities']}, "
            "along with wellness and recreation spaces."
        )
    if intent == "location":
        return (
            f"SOBHA Townpark is located {PROJECT_KB['location']}, "
            "with excellent connectivity to Electronic City and major IT corridors."
        )
    if intent == "floorplan":
        return (
            f"The project offers {PROJECT_KB['configurations']}, "
            "with spacious layouts and premium finishes."
        )
    return (
        f"{PROJECT_KB['project_name']} is a {PROJECT_KB['theme']} project in "
        f"{PROJECT_KB['city']}, located {PROJECT_KB['location']}."
    )


def should_use_kb_primary(intent, top_score, brochure_context):
    """Use KB when brochure retrieval is weak or irrelevant."""
    if intent in ("pricing", "floorplan"):
        return top_score < LOW_RETRIEVAL_SCORE
    if top_score < LOW_RETRIEVAL_SCORE:
        return True
    if intent == "pricing" and not re.search(r"\d|lakh|crore|price|rs\.?", brochure_context, re.I):
        return True
    disclaimer_hits = len(re.findall(r"representation|warranty|general information", brochure_context, re.I))
    return disclaimer_hits >= 2 and top_score < 0.2


# =====================================================
# INTENT DETECTION & RETRIEVAL
# =====================================================


def detect_intent(user_query):
    """Detect FAQ topic intent from the user query."""
    query = user_query.lower()
    best_intent = "general"
    best_score = 0

    for intent, keywords in INTENT_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in query)
        if score > best_score:
            best_intent = intent
            best_score = score

    return best_intent


def build_retrieval_query(intent, user_query):
    """Combine user speech with intent hints for better brochure matching."""
    focus = _focused_projects()
    if conversation_memory.get("active_project_ids") and (
        len(focus) > 1 or focus[0]["id"] != "sobha-townpark"
    ):
        names = " ".join(project["spoken"] for project in focus)
        places = " ".join(project["place"] or project["location"] for project in focus)
        return f"{user_query} {names} {places}".strip()
    expansion = INTENT_QUERY_EXPANSION.get(intent, INTENT_QUERY_EXPANSION["general"])
    return f"{user_query} {expansion}".strip()


def retrieve_context(intent, user_query):
    """Retrieve brochure chunks; returns (context_text, top_score)."""
    retrieval_query = build_retrieval_query(intent, user_query)
    query_tokens = tokenize(retrieval_query)
    query_vector = build_tfidf_vectors([retrieval_query])[0]

    scored = []
    for index, chunk in enumerate(brochure_chunks):
        semantic_score = cosine_similarity(query_vector, brochure_vectors[index])
        overlap_score = keyword_overlap_score(query_tokens, chunk)
        intent_score = intent_keyword_score(intent, chunk)
        final_score = (semantic_score * 0.55) + (overlap_score * 0.25) + (intent_score * 0.20)
        scored.append((index, final_score))

    scored.sort(key=lambda item: item[1], reverse=True)
    top_score = scored[0][1] if scored else 0.0

    top_chunks = []
    for index, score in scored:
        if score < 0.08:
            continue
        top_chunks.append(brochure_chunks[index])
        if len(top_chunks) >= 4:
            break

    if not top_chunks and scored:
        top_chunks = [brochure_chunks[scored[0][0]]]

    context = "\n\n".join(top_chunks).strip()
    print("=" * 50)
    print("RETRIEVAL INTENT:", intent)
    print("RETRIEVAL QUERY:", retrieval_query)
    print("TOP SCORE:", round(top_score, 4))
    print("CONTEXT PREVIEW:", context[:400])
    print("=" * 50)
    return context[:2200], top_score


THINK_OPEN = "<" + "think" + ">"
THINK_CLOSE = "</" + "think" + ">"


def strip_reasoning_blocks(text):
    """Remove Sarvam chain-of-thought blocks and return any spoken answer."""
    if not text:
        return ""

    cleaned = text.strip()

    split_pattern = "(?i)" + re.escape(THINK_CLOSE) + "|" + re.escape("</think>")
    parts = re.split(split_pattern, cleaned)
    if len(parts) > 1:
        tail = parts[-1].strip()
        if tail:
            cleaned = tail

    thinking_patterns = [
        r"(?is)<think>.*?</think>",
        "(?is)" + re.escape(THINK_OPEN) + r".*?" + re.escape(THINK_CLOSE),
        r"(?is)<thinking>.*?</thinking>",
        r"(?is)<reasoning>.*?</reasoning>",
    ]
    for pattern in thinking_patterns:
        cleaned = re.sub(pattern, " ", cleaned)

    unclosed_patterns = [
        r"(?is)<think>.*$",
        "(?is)" + re.escape(THINK_OPEN) + r".*$",
        r"(?is)<thinking>.*$",
        r"(?is)<reasoning>.*$",
    ]
    for pattern in unclosed_patterns:
        cleaned = re.sub(pattern, " ", cleaned)

    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = cleaned.replace("\\n", " ").replace("\n", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def looks_like_reasoning_only(text):
    """Detect responses that are still internal reasoning, not customer speech."""
    if not text:
        return True

    text_lower = text.lower()
    reasoning_starts = [
        "okay, let's",
        "okay lets",
        "let me ",
        "the user is asking",
        "the customer is asking",
        "the user asked",
        "first, looking at",
        "i need to go through",
        "i need to check",
        "looking at the",
        "let's tackle",
        "the brochure mentions",
        "the brochure doesn't",
        "the question is",
    ]
    if any(text_lower.startswith(prefix) for prefix in reasoning_starts):
        return True

    reasoning_markers = [
        "the user is asking",
        "the customer is asking",
        "brochure details",
        "provided brochure",
        "i need to go through",
        "let's tackle this",
    ]
    marker_hits = sum(1 for marker in reasoning_markers if marker in text_lower)
    return marker_hits >= 2


def clean_response(text):
    """Remove reasoning artifacts and keep the answer customer-ready."""
    if not text:
        return None

    text = strip_reasoning_blocks(text)

    if not text:
        return None

    if looks_like_reasoning_only(text):
        return None

    bad_phrases = [
        "according to the brochure",
        "based on the brochure",
        "from the context",
        "the context says",
        "as an ai",
        "as an assistant",
        "let me check",
        "let me look",
    ]
    text_lower = text.lower()
    if any(phrase in text_lower for phrase in bad_phrases):
        return None

    return text.strip()


def fit_spoken_length(text, limit=320):
    """Keep whole sentences. A limit must not stop in the middle of a word or a question."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    kept = []
    total = 0
    for sentence in split_sentences(text):
        extra = len(sentence) + (1 if kept else 0)
        if total + extra > limit:
            break
        kept.append(sentence)
        total += extra
    if kept:
        return " ".join(kept)
    words = []
    for word in text.split():
        candidate = " ".join(words + [word])
        if len(candidate) > limit:
            break
        words.append(word)
    return " ".join(words).rstrip(",;:—-")


def fallback_response(intent):
    """Return answer from project knowledge base when brochure/LLM fails."""
    return answer_from_kb(intent)


def asks_about_offer(text):
    """True when the customer is asking for a commercial offer."""
    return re.search(r"\b(offer|discount|cashback)\b", (text or "").lower()) is not None


def utterance_needs_point_first(text):
    """Customer stated a constraint or concern, not a generic topic request."""
    return re.search(
        r"\b(too far|how far|distance|offer|discount|expensive|investment|own use|end use)\b",
        (text or "").lower(),
    ) is not None


def limit_to_one_question(text):
    """Keep at most the first spoken question."""
    if not text or text.count("?") <= 1:
        return text
    return text[: text.find("?") + 1].strip()


def contains_invented_commercial_claim(answer, supplied_context):
    """Reject discounts or offers that are not in the supplied project text."""
    banned = (
        "discount",
        "cashback",
        "free parking",
        "free registration",
        "launch offer",
        "limited-time offer",
        "special price",
        "appreciation",
    )
    low = (answer or "").lower()
    ctx = (supplied_context or "").lower()
    return any(term in low and term not in ctx for term in banned)


def point_first_fallback(user_query):
    """Grounded reply when a specific concern must not become a project dump."""
    text = (user_query or "").lower()
    if asks_about_offer(text):
        return (
            "I don't have a confirmed offer in the details I have. "
            "I can share the available project details if that would help."
        )
    if re.search(r"\b(too far|how far|distance)\b", text):
        return (
            "I understand, distance is the concern. "
            f"SOBHA Townpark is located {PROJECT_KB['location']}. "
            "I don't have a confirmed distance from the place you mentioned."
        )
    if "expensive" in text:
        return (
            "I understand, price is the concern. "
            f"SOBHA Townpark starts from {PROJECT_KB['starting_price']}. "
            "I don't have a confirmed offer or discount in the details I have."
        )
    if "investment" in text:
        return (
            "I understand, you are looking at this as an investment. "
            f"SOBHA Townpark starts from {PROJECT_KB['starting_price']}."
        )
    if re.search(r"\b(own use|end use)\b", text):
        return (
            "I understand, this is for your own use. "
            f"SOBHA Townpark is located {PROJECT_KB['location']}."
        )
    return (
        "I don't have that confirmed in the details I have. "
        "I can share the available project details if that would help."
    )


def safe_spoken_fallback(user_query, intent):
    """LLM failure path. Specific concerns stay specific. Other topics use the KB."""
    if asks_about_offer(user_query) or utterance_needs_point_first(user_query):
        print("USING POINT-FIRST FALLBACK")
        return point_first_fallback(user_query)
    print("USING PROJECT KB FALLBACK")
    return answer_from_kb(intent)


def generate_response(user_query, intent, brochure_context, top_score):
    """Answer the customer's point from supplied facts. Weak retrieval does not skip the model."""
    kb_section = kb_context_for_intent(intent)
    combined_context = f"Project knowledge:\n{kb_section}\n\nBrochure excerpts:\n{brochure_context}"
    if should_use_kb_primary(intent, top_score, brochure_context):
        print("WEAK BROCHURE MATCH — model must stay inside supplied facts")

    known = []
    if conversation_memory.get("customer_locality"):
        known.append(f"Locality already stated: {conversation_memory['customer_locality']}")
    if conversation_memory.get("customer_configuration"):
        known.append(f"Configuration already stated: {conversation_memory['customer_configuration']}")
    elif "configuration" in (conversation_memory.get("open_topics") or []) or conversation_memory.get(
        "configuration_skipped"
    ):
        known.append("Configuration was left open. Do not ask which bedroom count again.")
    if conversation_memory.get("size_decided") and conversation_memory.get("customer_variant"):
        config = conversation_memory.get("customer_configuration") or "home"
        variant = conversation_memory["customer_variant"]
        size_line = UNIT_SIZES.get(config, "")
        known.append(
            f"Size already chosen: {variant} {config}. That choice is closed. {size_line} "
            "This is one range, not two separate sizes."
        )
    elif "size" in (conversation_memory.get("open_topics") or []):
        known.append("Size was left open. Do not ask about size, Luxe, Grande, or square footage again.")
    if "budget" in (conversation_memory.get("open_topics") or []):
        known.append("Budget was left open. Do not ask about budget or price.")
    known_line = "\n".join(known) if known else "No locality or configuration has been stated yet."
    last_question = conversation_memory.get("last_agent_question")
    if (
        conversation_memory.get("size_decided")
        and conversation_memory.get("size_closed_before_turn")
        and not customer_reopens_size(user_query)
    ):
        continuation = (
            f"You just asked: {last_question}\n"
            "The size is already decided. Do not ask about size, Luxe, Grande, layout, or square footage. "
            "Do not describe the home as two sizes. "
            "Acknowledge the customer and ask about a different point."
        )
    elif last_question and answers_size_question(user_query):
        continuation = (
            f"You just asked: {last_question}\n"
            "The customer is choosing one of those sizes. Confirm only that choice. "
            "Do not mention price or payment plans."
        )
    elif last_question and declining_last_offer(user_query):
        continuation = (
            f"You just asked: {last_question}\n"
            "The customer declined that. Acknowledge it and do not ask it again. "
            "Do not offer a site visit."
        )
    elif last_question and answering_last_question(user_query):
        continuation = (
            f"You just asked: {last_question}\n"
            "The customer is answering that question. "
            "Give the detail that question offered. Do not ask it again."
        )
    elif last_question:
        continuation = (
            f"You just asked: {last_question}\n"
            "Do not ask that question again. "
            "If the customer asked you to wait, say you will wait. Do not repeat the question."
        )
    else:
        continuation = "You have not asked a question yet."

    headers = {
        "Authorization": f"Bearer {SARVAM_API_KEY}",
        "Content-Type": "application/json",
    }

    system_prompt = (
        "You are a conversational Indian real estate advisor on a phone call for the Sobha project in focus. "
        "Respond to the customer's actual point before any other project information. "
        "When it helps, begin with a brief acknowledgement of that point. "
        "Then answer only that point, using the project knowledge and brochure excerpts below. "
        "Add at most one relevant follow-up question, and only when a question is useful. "
        "A simple factual question can be only the answer. "
        "An objection needs acknowledgement, the grounded answer, and at most one question. "
        "If the customer needs time, acknowledge that and offer to share the available details. Do not push a site visit. "
        "If the customer asks you to wait, say you will wait. Do not repeat the question. "
        "Do not say goodbye and do not switch to the BHK menu. "
        "If they ask about an offer and the supplied information has no offer, say no confirmed offer is available. "
        "If a requested fact is not in the supplied information, say it is not confirmed. Do not guess. "
        "Do not invent discounts, launch offers, cashback, free parking, free registration, special prices, appreciation, or competitor comparisons. "
        "SOBHA Townpark is already located near Electronic City on Hosur Road. "
        "Do not ask which Bengaluru area they want unless they raise a commute or location concern. "
        "If they have already stated a configuration, do not ask for BHK again. "
        "If the customer is answering the question you just asked, continue that point. "
        "Do not ask that question again. A later question must be a different point. "
        "Use only the sizes listed for the configuration they already stated. "
        "If a size has already been chosen, do not ask about size again. "
        "Each Luxe or Grande line is one range, not two separate sizes. "
        "Do not mention price or payment plans unless the customer asked about price or payment. "
        "Do not give a generic amenities list unless they asked about amenities. "
        "Do not ask about open spaces, the clubhouse, or the swimming pool unless the customer asked about them. "
        "Speak a percent only when that percent is written in the project knowledge or the brochure excerpts. "
        "Do not say 'certainly' or 'I would be happy to'. "
        "Use short spoken sentences, not a written paragraph. "
        "At most three short sentences and at most one question mark. "
        "Reply with ONLY the words you will speak. No thinking tags, no bullet points. "
        "Do not mention brochures, documents, context, or AI. "
        "Do not invent facts that are not in the supplied information. "
        "You cannot book a site visit. Do not say a visit is booked or confirmed."
    )
    focus = _focused_projects()
    if len(focus) == 1 and focus[0]["id"] != "sobha-townpark":
        system_prompt = system_prompt.replace(
            "SOBHA Townpark is already located near Electronic City on Hosur Road.",
            f"{focus[0]['spoken']} is already located {focus[0]['location']}.",
        )
    elif len(focus) > 1:
        system_prompt = system_prompt.replace(
            "SOBHA Townpark is already located near Electronic City on Hosur Road. ",
            "Use one sentence per project. Do not mix their prices or sizes. ",
        )

    stage = conversation_memory.get("stage") or "greeting"
    cards = "\n".join(catalog.card(project) for project in _focused_projects())
    card_block = f"Project card:\n{cards}\n\n" if cards else ""
    user_prompt = (
        f"Customer said: {user_query}\n"
        f"Detected topic: {intent}\n"
        f"Current stage: {stage}\n"
        f"{known_line}\n"
        f"{continuation}\n\n"
        f"{_previous_call_block()}"
        f"{card_block}"
        f"{combined_context}\n\n"
        "Speak only the reply to this customer."
    )

    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
        "max_tokens": 180,
        "top_p": 1,
        "reasoning_effort": None,
    }

    try:
        from local_call.usage_note import tag_model
        tag_model("generate_response")
        response = requests.post(
            SARVAM_URL,
            headers=headers,
            json=payload,
            timeout=20
        )
        response.raise_for_status()

        result = response.json()

        print("SARVAM RAW RESPONSE:")
        print(result)

        raw_answer = result["choices"][0]["message"]["content"]
        finish_reason = result["choices"][0].get("finish_reason", "stop")

        print("FINISH REASON:", finish_reason)
        print("RAW ANSWER PREVIEW:", raw_answer[:500])

        cleaned_answer = clean_response(raw_answer)

        if (
            not cleaned_answer
            or finish_reason == "length"
            or contains_invented_commercial_claim(cleaned_answer, combined_context)
        ):
            print("UNUSABLE MODEL REPLY -> SAFE FALLBACK")
            return safe_spoken_fallback(user_query, intent)

        spoken = leave_closed_size(user_query, drop_unasked_payment(user_query, cleaned_answer))
        spoken = drop_unsupported_percent(spoken, f"{kb_section}\n{brochure_context}")
        if intent == "amenities" and _amenities_come_from_brochure():
            cards = " ".join(catalog.card(project) for project in _focused_projects())
            spoken = drop_unsupported_amenity_claims(
                spoken, f"{brochure_context}\n{cards}"
            )
            spoken = _amenity_facts_only(spoken) or AMENITY_NOT_CONFIRMED
        spoken = drop_unasked_amenity_question(user_query, spoken)
        spoken = drop_unasked_place_question(user_query, spoken)
        if intent != "amenities":
            spoken = keep_written_facts(spoken, _project_fact_source(brochure_context))
        spoken = leave_closed_configuration(user_query, spoken)
        spoken = drop_false_configuration_claim(spoken)
        spoken = leave_blocked_topics(spoken)
        spoken = drop_restated_location(spoken)
        spoken = drop_restated_theme(spoken)
        spoken = drop_question_just_answered(spoken)
        spoken = use_unit_sizes(user_query, spoken)
        spoken = restore_denied_sizes(spoken)
        spoken = drop_invented_floor_plan(spoken)
        spoken = limit_to_one_question(spoken) if spoken else ""
        spoken = fit_spoken_length(spoken) if spoken else ""
        spoken = drop_known_purpose_recap(spoken) if spoken else ""
        return spoken or move_on_line()

    except Exception as exc:
        print("SARVAM ERROR:", str(exc))
        return safe_spoken_fallback(user_query, intent)

def contains_word(text, word):
    """Whole-word match so 'not' does not match inside 'configurations'."""
    return re.search(rf"\b{re.escape(word)}\b", text.lower()) is not None


def is_clear_negative(text):
    """Detect explicit refusal only (not substring matches)."""
    text_lower = text.lower().strip()
    if contains_word(text_lower, "no") and len(text_lower.split()) <= 3:
        return True
    negative_phrases = [
        "nope", "nah", "not now", "no thanks", "not really", "not interested",
        "no more questions", "nothing else", "that's all", "thats all",
    ]
    return any(phrase in text_lower for phrase in negative_phrases)


def is_not_interested(text):
    """The customer is declining the project, not asking to book a visit."""
    return re.search(r"\bnot interested\b", (text or "").lower()) is not None


def is_bare_okay(text):
    """A bare okay is not consent to book a visit."""
    cleaned = re.sub(r"[^\w\s]", "", (text or "").lower()).strip()
    return cleaned in {
        "ok", "okay", "ah okay", "ah ok", "okay okay", "ok ok", "ok okay", "okay ok",
    }


def is_script_acknowledgement(text):
    """Okay, fine, or you can proceed, with no new question in the same turn."""
    raw = text or ""
    if "?" in raw:
        return False
    if re.search(
        r"\b(what|where|when|which|how|who|why|tell|about|price|size|area|"
        r"location|project|bhk|visit)\b",
        raw,
        re.I,
    ):
        return False
    cleaned = re.sub(r"[^a-z\s]", " ", raw.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if re.fullmatch(
        r"(?:(?:yeah|yes|yep|ok|okay|sure|alright|fine)\s+)*you can proceed",
        cleaned,
    ):
        return True
    words = cleaned.split()
    if not words or len(words) > 4:
        return False
    allowed = {"ok", "okay", "fine", "yeah", "yes", "yep", "sure", "alright"}
    if not all(word in allowed for word in words):
        return False
    return any(word in {"ok", "okay", "fine"} for word in words)


def approves_the_price(text):
    """A short approval of the price. This is not a request for another topic."""
    if is_bare_okay(text):
        return True
    cleaned = re.sub(r"[^\w\s]", "", (text or "").lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return re.fullmatch(
        r"(?:(?:okay|ok|yeah|yes)\s+)?(?:and\s+)?"
        r"(?:thats|that is|sounds|this is)\s+(?:good|great|fine|nice)",
        cleaned,
    ) is not None


AGREEMENT_WORDS = {
    "yes", "yeah", "yea", "ya", "yah", "yep", "yup",
    "sure", "ok", "okay", "fine", "great", "alright",
}
WHOLE_REPLY_YES = {"right", "correct"}


def _cleaned_reply(text):
    """Letters only, so a trailing period does not hide a one-word yes."""
    cleaned = re.sub(r"[^a-z\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def agrees(text):
    """A yes. Right and correct count only when the whole reply is that word."""
    if _cleaned_reply(text) in WHOLE_REPLY_YES:
        return True
    return any(contains_word(text or "", word) for word in AGREEMENT_WORDS)


def is_positive(text):
    """Detect whether the customer gave a positive response."""
    text_lower = text.lower()
    if is_unsure(text_lower) or is_flexible_about_size(text_lower):
        return False
    if is_clear_negative(text_lower):
        return False
    if re.search(r"\b(i would like|tell me|what about|how about|know about)\b", text_lower):
        return False
    return agrees(text)


def available_to_talk(text):
    """Greeting replies that mean the customer can continue, without the word yes."""
    text_lower = (text or "").lower()
    if is_clear_negative(text_lower) or asks_to_call_later(text_lower):
        return False
    phrases = (
        "can speak", "can talk", "speak now", "talk now", "good time",
        "go ahead", "i'm free", "im free", "i am free", "i'm available",
        "i am available", "listening", "carry on", "go on",
    )
    return any(phrase in text_lower for phrase in phrases)


def agrees_to_talk_now(text):
    """A greeting yes such as 'you can tell me now'. A later 'tell me about the price' is not one."""
    low = (text or "").lower()
    if is_a_hold(low) or asks_to_call_later(low) or is_clear_negative(low):
        return False
    if re.search(r"\b(?:tell me now|you can tell me)\b", low):
        return True
    return agrees(low) and re.search(r"\bnow\b", low) is not None


def asks_to_call_later(text):
    """The customer cannot continue this call. A short hold is not a callback."""
    low = (text or "").lower()
    return re.search(
        r"\bbusy\b"
        r"|\bcall(?:\s+me)?\s+(?:later|back)\b"
        r"|\bcallback\b"
        r"|\bnot a good time\b"
        r"|\bin a meeting\b"
        r"|\bdriving\b"
        r"|\b(?:can(?:not|'t)|can not)\s+(?:talk|speak)\b",
        low,
    ) is not None


def _tidy_clock(raw):
    match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)", raw or "", re.I)
    if not match:
        return ""
    hour, minute, meridiem = match.group(1), match.group(2), match.group(3)
    suffix = "AM" if meridiem.lower().startswith("a") else "PM"
    if minute:
        return f"{hour}:{minute} {suffix}"
    return f"{hour} {suffix}"


def callback_time_named(text):
    """A clock time or a part of the day. Later and sometime are not a time."""
    low = (text or "").lower()
    clock = re.search(r"\b(\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?))\b", low)
    daypart = re.search(r"\b(morning|afternoon|evening|tonight)\b", low)
    tomorrow = re.search(r"\btomorrow\b", low) is not None
    relative = re.search(r"\bin\s+(?:an?\s+)?(?:\d+\s+)?(?:hours?|minutes?)\b", low)
    clock_text = _tidy_clock(clock.group(1)) if clock else ""
    part = daypart.group(1) if daypart else ""
    if tomorrow and clock_text:
        return f"tomorrow at {clock_text}"
    if tomorrow and part:
        return f"tomorrow {part}"
    if tomorrow:
        return "tomorrow"
    if clock_text:
        return clock_text
    if part:
        return part
    if relative:
        return re.sub(r"\s+", " ", relative.group(0)).strip()
    return ""


def wants_a_callback(text):
    """Busy, call later, or call me at a named time."""
    if asks_to_call_later(text):
        return True
    return bool(callback_time_named(text) and re.search(r"\bcall(?:\s+me)?\b", text or "", re.I))


def _callback_phrase(when):
    if when in {"morning", "afternoon", "evening"}:
        return f"in the {when}"
    if when in {"tonight", "tomorrow", "later"} or when.startswith(("tomorrow ", "in ")):
        return when
    return f"at {when}"


def confirm_callback(when):
    """Agree the time and end the call. This does not dial."""
    conversation_memory["callback_when"] = when
    conversation_memory["awaiting_callback_time"] = False
    conversation_memory["stage"] = "closed"
    line = f"Sure, I will call you back {_callback_phrase(when)}. Have a good day."
    return Response(content=polite_exit_twiml(line), media_type="application/xml")


def ask_or_confirm_callback(user_text):
    """Ask once for a time, or confirm a time already spoken."""
    when = callback_time_named(user_text)
    if when:
        return confirm_callback(when)
    conversation_memory["awaiting_callback_time"] = True
    return Response(
        content=qualification_twiml("Sure. What time should I call you back?"),
        media_type="application/xml",
    )


def wants_site_visit(text):
    """Detect whether the customer wants to schedule a visit."""
    text_lower = text.lower()
    visit_clues = [
        "site visit", "schedule", "book a visit", "appointment",
        "come and see", "visit the site", "book a slot",
    ]
    if any(clue in text_lower for clue in visit_clues):
        return True
    if contains_word(text_lower, "visit") and not re.search(r"\b(know|about|tell)\b", text_lower):
        return True
    return False


def asks_about_the_visit(text):
    """A question about the visit. A clear booking still uses wants_site_visit."""
    if wants_site_visit(text):
        return False
    low = (text or "").lower()
    if not re.search(r"\bvisit\b", low):
        return False
    if (
        is_clear_negative(text)
        or defers_the_visit(text)
        or declines_offered_topic(text)
        or declines_the_project(text)
    ):
        return False
    return True


def is_a_hold(text):
    """The customer is pausing. This is not an answer to the last question."""
    return re.search(
        r"\b(?:please wait|wait for|one minute|just a minute|a minute|hold on)\b",
        text or "",
        re.I,
    ) is not None


def greeting_starts_with_no(text):
    """A leading no to the greeting. A who or why question is not one."""
    if re.search(r"\b(?:who|why|what|how)\b", text or "", re.I):
        return False
    return re.match(r"\s*(?:no|nope|nah)\b", text or "", re.I) is not None


def is_new_faq_question(text):
    """Detect that the customer is asking another project question."""
    if is_a_hold(text) or defers_the_visit(text) or needs_time(text):
        return False
    text_lower = text.lower()
    question_clues = [
        "tell me", "i would like", "what about", "how about", "know about",
        "more about", "details on", "information on",
    ]
    if any(clue in text_lower for clue in question_clues):
        return True
    return detect_intent(text) != "general"


def is_done_with_questions(text):
    """Detect whether the customer has no more FAQ questions."""
    text_lower = text.lower()
    done_clues = [
        "no more questions", "nothing else", "that's all", "thats all",
        "i'm good", "im good", "all good", "enough questions",
    ]
    return any(clue in text_lower for clue in done_clues)


def needs_time(text):
    """Customer wants to decide later. Do not treat this as a visit request."""
    text_lower = (text or "").lower()
    clues = (
        "need to check",
        "i'll think",
        "i will think",
        "think about it",
        "discuss with my family",
        "check with my family",
        "talk to my family",
        "let me decide",
        "need some time",
    )
    return any(clue in text_lower for clue in clues)


ADVISOR_CLOSE = "Okay. I will call you back regarding this. Have a good day."
DATE_CALLBACK_CLOSE = "Okay. I will call you back to fix a date and time. Have a good day."
SALES_ADVISOR_CLOSE = "I will have our sales advisor get in touch with you. Have a good day."
SHARE_CLOSE = "I will arrange to share the details of the project with you. Have a good day."


def refuses_details(text):
    """The customer does not want documents or any further project details."""
    return re.search(
        r"\b(don'?t need|do not need|no need|not need|don'?t want|do not want)"
        r".{0,24}\bdetails\b|\bno details\b",
        (text or "").lower(),
    ) is not None


def not_ready_for_the_visit(text):
    """'Not now' or an undecided visit puts it off. It is not a refusal of the project."""
    low = re.sub(r"[^a-z'\s]", " ", (text or "").lower())
    low = re.sub(r"\s+", " ", low).strip()
    if is_not_interested(low) or "no thanks" in low or "not interested" in low:
        return False
    if defers_the_visit(text):
        return False
    if low in {"not now", "no not now", "not yet", "no not yet"}:
        return True
    if needs_time(text) or catalog.undecided(text):
        return True
    if re.search(r"\blook(?:ing)? into (?:it|the projects?|this)\b", low):
        return True
    return re.search(
        r"\b(?:still\s+)?need(?:s)?(?:\s+(?:more|some|a little|a bit))?\s+time\b",
        low,
    ) is not None


def defers_the_visit(text):
    """The customer is putting the visit off, not asking for another topic."""
    low = (text or "").lower()
    if re.search(r"\bi (?:will|'ll) check and tell you\b", low):
        return True
    if re.search(
        r"\b(let you know later|let me know later|i'?ll let you know|i will let you know|"
        r"(?:come|get) back(?: to you)? later|"
        r"decide(?:\s+\w+){0,6}\s+later|"
        r"plan(?:\s+\w+){0,6}\s+later)\b",
        low,
    ):
        return True
    return "later" in low and re.search(
        r"\blook(?:ing)? into (?:it|the projects?|this)\b",
        low,
    ) is not None


def unstored_detail_named(text):
    """A fact the project card does not store. Price words do not move this to the price."""
    return re.search(
        r"\b(maintenance|parking|rera|possession|approval|builder)\b",
        text or "",
        re.I,
    ) is not None


def unstored_detail_line():
    return "That detail is not confirmed. Our sales advisor can share it."


_UNSTORED_LABELS = {
    "maintenance": "maintenance",
    "parking": "parking",
    "rera": "RERA",
    "possession": "possession",
    "approval": "approval",
    "builder": "builder",
}


def _keep_unstored_topic(text):
    """Remember a card gap once, for the sales sheet. The spoken line stays the same."""
    found = re.findall(
        r"\b(maintenance|parking|rera|possession|approval|builder)\b",
        text or "",
        re.I,
    )
    kept = conversation_memory.setdefault("unstored_topics", [])
    for word in found:
        label = _UNSTORED_LABELS[word.lower()]
        if label not in kept:
            kept.append(label)


def _remember_visit(user_text, outcome):
    """Store the visit result, and a day or time only when this sentence names one."""
    conversation_memory["visit_outcome"] = outcome
    day = chosen_day(user_text)
    if day:
        conversation_memory["visit_day"] = day
    slot = parse_bookable_slot(user_text)
    if slot:
        conversation_memory["selected_slot"] = slot


def has_not_finalized(text):
    """The customer has not settled the fact just asked."""
    return re.search(
        r"\b(haven'?t finalized|not finalized|yet to finalize)\b",
        (text or "").lower(),
    ) is not None


def is_good_for_now(text):
    """The customer is finished with the current topic, not necessarily the project."""
    return re.search(
        r"\b(i'm good|im good|i am good|good for now|all good)\b",
        (text or "").lower(),
    ) is not None


def finished_this_topic(text):
    return is_done_with_questions(text) or is_good_for_now(text)


def last_question_is_visit():
    """A yes books a day only when the question just asked was the visit."""
    last = (conversation_memory.get("last_agent_question") or "").lower()
    return re.search(r"\b(visit|schedule|which day|what time)\b", last) is not None


def accepts_the_offered_visit(text):
    """A yes to the visit. 'I would like to see' counts. A price question does not."""
    if not last_question_is_visit():
        return False
    if needs_time(text) or defers_the_visit(text) or is_clear_negative(text):
        return False
    if wants_site_visit(text):
        return True
    return agrees(text)


def last_question_offers_materials():
    """Highlights, documents, or details are not a visit question."""
    last = (conversation_memory.get("last_agent_question") or "").lower()
    if re.search(r"\b(visit|schedule|which day)\b", last):
        return False
    return re.search(
        r"\b(highlights|documents?|brochure|details|share)\b",
        last,
    ) is not None


def agrees_to_materials(text):
    return re.search(
        r"\b(share|send|documents?|brochure|highlights|details)\b",
        (text or "").lower(),
    ) is not None


def is_direct_project_question(text):
    """A specific project question should be answered, not replaced by qualification."""
    text_lower = (text or "").lower()
    if asks_about_offer(text_lower) or utterance_needs_point_first(text_lower):
        return True
    return re.search(
        r"\b(price|cost|how much|possession|amenities|configuration)\b",
        text_lower,
    ) is not None


def is_purpose_statement(text):
    """Investment or living in the home. A named area is a location, not this."""
    text_lower = (text or "").lower()
    if re.search(r"\b(investment|own use|end use|for myself|for my own)\b", text_lower):
        return True
    if not re.search(r"\b(to live|live in|for living)\b", text_lower):
        return False
    if extract_locality(text):
        return False
    last = (conversation_memory.get("last_agent_question") or "").lower()
    return "live in" in last or "investment" in last or "own use" in last


def is_bare_configuration_word(text):
    """BHK or configuration with no number is not a chosen home."""
    cleaned = re.sub(r"[^a-z\s]", " ", (text or "").lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned not in {"bhk", "bhks", "configuration", "configurations"}:
        return False
    if extract_configuration(text):
        return False
    if cleaned in {"configuration", "configurations"} and conversation_memory.get(
        "customer_configuration"
    ):
        return False
    return True


def extract_configuration(text):
    """Pull a BHK requirement from the current utterance. Returns a short label or None."""
    labels = {
        "1": "1 BHK", "one": "1 BHK",
        "2": "2 BHK", "two": "2 BHK",
        "3": "3 BHK", "three": "3 BHK",
        "4": "4 BHK", "four": "4 BHK",
    }
    match = re.search(
        r"\b([1-4]|one|two|three|four)\s*-?\s*(?:bhk|bedroom)",
        (text or "").lower(),
    )
    if match:
        return labels.get(match.group(1))
    last = (conversation_memory.get("last_agent_question") or "").lower()
    if not re.search(r"\b(configuration|bhk|bedroom)\b", last):
        return None
    low = (text or "").lower()
    if re.search(r"\b(minute|second|moment|wait|hour)\b", low):
        return None
    words = re.findall(r"[a-z0-9]+", low)
    if not words or len(words) > 4:
        return None
    numbers = [word for word in words if word in labels]
    if len(numbers) != 1:
        return None
    return labels[numbers[0]]


def extract_locality(text):
    """Pull a locality the customer named. Does not store the rest of the utterance."""
    text_lower = (text or "").lower()
    named = (
        (r"\bsouth\s+bengaluru\b", "South Bengaluru"),
        (r"\bsouth\s+bangalore\b", "South Bengaluru"),
        (r"\bwhitefield\b", "Whitefield"),
        (r"\belectronic city\b", "Electronic City"),
        (r"\bhosur road\b", "Hosur Road"),
    )
    for pattern, label in named:
        if re.search(pattern, text_lower):
            return label
    return None


def note_purpose(text):
    """Remember a purpose the customer actually stated."""
    low = (text or "").lower()
    if re.search(r"\binvestment\b", low):
        conversation_memory["customer_purpose"] = "investment"
    elif re.search(r"\b(own use|end use|to live|live in|for living)\b", low):
        conversation_memory["customer_purpose"] = "live"
    if conversation_memory.get("customer_purpose"):
        close_open_topic("purpose")


def close_open_topic(topic):
    topics = conversation_memory.setdefault("open_topics", [])
    if topic in topics:
        topics.remove(topic)


def remember_open(topic):
    topics = conversation_memory.setdefault("open_topics", [])
    if topic not in topics:
        topics.append(topic)
    if topic == "configuration":
        conversation_memory["configuration_asked"] = True


def remember_covered(topic):
    topics = conversation_memory.setdefault("covered_topics", [])
    if topic not in topics:
        topics.append(topic)


def remember_declined(topic):
    topics = conversation_memory.setdefault("declined_topics", [])
    if topic not in topics:
        topics.append(topic)


def note_customer_requirements(text):
    """Remember only the latest locality and configuration stated on this call."""
    configuration = extract_configuration(text)
    if configuration:
        conversation_memory["customer_configuration"] = configuration
        close_open_topic("configuration")
    note_variant(text)
    accept_offered_size(text)
    note_purpose(text)
    locality = extract_locality(text)
    if locality:
        conversation_memory["customer_locality"] = locality


CONFIGURATION_QUESTION = (
    "This is regarding SOBHA Townpark. "
    "We have one, two, three, and four BHK homes. "
    "Which configuration are you looking for?"
)
CONFIGURATION_FOLLOWUP = "One, two, three, or four BHK?"


def remember_spoken(text):
    """Keep the latest question only. This is not a transcript."""
    conversation_memory["last_spoken_reply"] = text
    questions = [part.strip() for part in re.findall(r"[^?]*\?", text or "") if part.strip()]
    question = questions[-1] if questions else None
    if question:
        pieces = split_sentences(question)
        question = pieces[-1] if pieces else question
        conversation_memory["open_question"] = question
        if re.search(r"which configuration|one, two, three", question, re.I):
            conversation_memory["configuration_asked"] = True
    conversation_memory["last_agent_question"] = question
    if re.search(r"\b(electronic city|hosur road)\b", text or "", re.I):
        remember_covered("location")
    if re.search(r"\bnew york\b", text or "", re.I):
        conversation_memory["theme_spoken"] = True
        remember_covered("home")
    if re.search(r"\bkind of home\b", text or "", re.I):
        remember_covered("home")
    if re.search(r"\bstarting price\b", text or "", re.I):
        remember_covered("price")
    if re.search(r"\bamenities\b", text or "", re.I):
        remember_covered("amenities")
    if re.search(
        r"\bwhat else (?:can i help you with|would you like to know)\b",
        text or "",
        re.I,
    ):
        conversation_memory["fallback_asked"] = True
    if re.search(r"\banything else about the project\b", text or "", re.I):
        conversation_memory["open_project_asked"] = True


def is_short_continuation(text):
    """Yes, okay, or a one-word reply to the question just asked."""
    cleaned = re.sub(r"[^\w\s]", "", (text or "").lower()).strip()
    if not cleaned or len(cleaned.split()) > 3 or is_clear_negative(cleaned):
        return False
    if cleaned in AGREEMENT_WORDS | WHOLE_REPLY_YES | {"yes please", "okay sure", "ok sure"}:
        return True
    if cleaned in {"configuration", "configurations"}:
        last_question = (conversation_memory.get("last_agent_question") or "").lower()
        return re.search(r"\b(configuration|luxe|grande|layout)\b", last_question) is not None
    return False


def declining_last_offer(text):
    """No to the question just asked. A visit question is handled by the visit stages."""
    last_question = (conversation_memory.get("last_agent_question") or "").lower()
    if not last_question or re.search(r"\b(visit|schedule)\b", last_question):
        return False
    return is_clear_negative(text)


def answers_size_question(text):
    """A size or variant reply belongs to the layout question, not a new price question."""
    last_question = (conversation_memory.get("last_agent_question") or "").lower()
    if not re.search(r"\b(size|sizes|range|luxe|grande|sq)\b", last_question):
        return False
    normalized = (text or "").lower().replace("granded", "grande")
    return re.search(r"\b(luxe|grande|\d{3,4}|square|sq)\b", normalized) is not None


def note_variant(text):
    normalized = (text or "").lower().replace("granded", "grande")
    if re.search(r"\bgrande\b", normalized):
        conversation_memory["customer_variant"] = "Grande"
    elif re.search(r"\bluxe\b", normalized):
        conversation_memory["customer_variant"] = "Luxe"


def is_unsure(text):
    """Hesitation. This is not a yes and not a new size choice."""
    return re.search(
        r"\b(not sure|unsure|don'?t know|do not know|not certain|no idea)\b",
        (text or "").lower(),
    ) is not None


def is_flexible_about_size(text):
    """The customer will take whichever size is offered."""
    if is_unsure(text):
        return False
    return re.search(
        r"\b(anything|either|any size|whatever|flexible|doesn'?t matter|dont matter|"
        r"don'?t mind|do not mind|both are fine|either is fine|"
        r"fine with both|fine with either)\b",
        (text or "").lower(),
    ) is not None


def agrees_to_offered_size(text):
    """Yes to the size just spoken. A choice between two names is not a yes to one of them."""
    if is_unsure(text) or is_clear_negative(text) or is_flexible_about_size(text):
        return False
    if re.search(r"\b(i would like|tell me|what about|how about|know about)\b", (text or "").lower()):
        return False
    return is_positive(text)


def _variant_alone(text):
    low = (text or "").lower().replace("granded", "grande")
    has_luxe = re.search(r"\bluxe\b", low) is not None
    has_grande = re.search(r"\bgrande\b", low) is not None
    if has_grande and not has_luxe:
        return "Grande"
    if has_luxe and not has_grande:
        return "Luxe"
    return None


def larger_variant(config):
    """The bigger named option in the stored size line."""
    line = UNIT_SIZES.get(config) or ""
    found = re.findall(r"\b(Luxe|Grande)\b[^.]{0,40}?(\d{3,4})", line)
    if not found:
        return None
    return max(found, key=lambda item: int(item[1]))[0]


def variant_for_number(config, number):
    """Match a spoken square footage to Luxe or Grande."""
    line = UNIT_SIZES.get(config) or ""
    current = None
    for part in re.split(r"\b(Luxe|Grande)\b", line):
        if part in ("Luxe", "Grande"):
            current = part
        elif current and number in re.findall(r"\d{3,4}", part):
            return current
    return None


def single_offered_variant():
    """The one size named in the last reply. Both names means the customer still has to choose."""
    question = conversation_memory.get("last_agent_question") or ""
    reply = conversation_memory.get("last_spoken_reply") or ""
    for text in (question, reply):
        named = _variant_alone(text)
        if named:
            return named
    config = conversation_memory.get("customer_configuration")
    number = re.search(r"\b(\d{3,4})\b", question)
    if number:
        return variant_for_number(config, number.group(1))
    if re.search(r"\blarger\b", question, re.I):
        return conversation_memory.get("customer_variant") or larger_variant(config)
    return None


def size_topic_open():
    topic = " ".join(
        part for part in (
            conversation_memory.get("last_spoken_reply") or "",
            conversation_memory.get("last_agent_question") or "",
        ) if part
    )
    return re.search(r"\b(size|sizes|range|luxe|grande|sq|layout|square)\b", topic, re.I) is not None


def customer_reopens_size(text):
    """A new size question. Agreement, flexibility, and 'not sure' do not reopen it."""
    if is_unsure(text) or is_flexible_about_size(text) or agrees_to_offered_size(text):
        return False
    return re.search(
        r"\b(size|sizes|luxe|grande|sq|square|layout|how big)\b",
        (text or "").lower(),
    ) is not None


def accept_offered_size(text):
    """Store a size the customer accepted, including a yes to the size just offered."""
    if not size_topic_open() or is_unsure(text):
        return
    config = conversation_memory.get("customer_configuration")
    if is_flexible_about_size(text):
        reply = conversation_memory.get("last_spoken_reply") or ""
        both_named = re.search(r"\bluxe\b", reply, re.I) and re.search(r"\bgrande\b", reply, re.I)
        both_accepted = re.search(
            r"\b(fine with both|fine with either|both are fine|either is fine)\b",
            (text or "").lower(),
        )
        if both_named and both_accepted:
            return
        variant = _variant_alone(reply) or larger_variant(config)
        if variant:
            conversation_memory["customer_variant"] = variant
            conversation_memory["size_decided"] = True
        return
    if answers_size_question(text) and conversation_memory.get("customer_variant"):
        conversation_memory["size_decided"] = True
        return
    if agrees_to_offered_size(text):
        variant = single_offered_variant()
        if variant:
            conversation_memory["customer_variant"] = variant
            conversation_memory["size_decided"] = True


def reply_asks_about_size(answer):
    if "?" not in (answer or ""):
        return False
    return asks_customer_to_choose_size(answer)


def split_sentences(text):
    """Split on sentence ends. The periods inside 'sq. ft.' stay in the sentence."""
    protected = re.sub(
        r"\bsq\.",
        lambda match: match.group(0)[:-1] + "\u2024",
        text or "",
        flags=re.IGNORECASE,
    )
    protected = re.sub(
        r"\b(?i:ft)\.(?=\s+[a-z])",
        lambda match: match.group(0)[:-1] + "\u2024",
        protected,
    )
    parts = re.split(r"(?<=[.?!])\s+", protected)
    return [part.replace("\u2024", ".").strip() for part in parts if part.strip()]


def asks_customer_to_choose_size(sentence):
    """A question that asks for a size. Mentioning a range while asking something else is not one."""
    if "?" not in (sentence or ""):
        return False
    if re.search(
        r"\b(larger|smaller|compact|luxe or grande|which size|what size|"
        r"specific size|size range|within this|which of these sizes)\b",
        sentence,
        re.I,
    ):
        return True
    mentions_size = re.search(r"\b(sq\.?\s*ft|square feet|\d{3,4})\b", sentence, re.I)
    other_topic = re.search(
        r"\b(inventory|amenities|amenity|open space|location|payment|price|"
        r"visit|investment|live)\b",
        sentence,
        re.I,
    )
    return bool(mentions_size and not other_topic)


PURPOSE_QUESTION = "Are you looking at this for your own use, or as an investment?"
LOCATION_QUESTION = "Would you like to know about the location?"
HOME_QUESTION = "Would you like to hear about the kind of home?"
PRICE_QUESTION = "Would you like to know the starting price?"
AMENITIES_QUESTION = "Would you like to hear about the amenities?"
OPEN_PROJECT_QUESTION = "Would you like to know anything else about the project?"
OPEN_PROJECTS_QUESTION = "Would you like to know anything else about the projects?"
CALLBACK_QUESTION = (
    "That's completely fine. We do have other projects that can suit that. "
    "Can I arrange a call back from our sales representative?"
)


def blocked_topics():
    """Topics already spoken, declined, or left open. The next question must not use them."""
    blocked = set(conversation_memory.get("covered_topics") or [])
    blocked.update(conversation_memory.get("declined_topics") or [])
    blocked.update(conversation_memory.get("open_topics") or [])
    return blocked


def _open_project_question():
    """One project stays singular. Two projects use the plural."""
    if len(conversation_memory.get("active_project_ids") or []) > 1:
        return OPEN_PROJECTS_QUESTION
    return OPEN_PROJECT_QUESTION


def next_question():
    """One next question that is not the question just asked and not a parked topic."""
    last = conversation_memory.get("last_agent_question") or ""
    if conversation_memory.get("active_project_ids"):
        question = _open_project_question()
        if last != question:
            return question
        return FALLBACK_QUESTION
    blocked = blocked_topics()
    choices = []
    if not conversation_memory.get("customer_purpose") and "purpose" not in blocked:
        choices.append(PURPOSE_QUESTION)
    if "location" not in blocked:
        choices.append(LOCATION_QUESTION)
    if "home" not in blocked:
        choices.append(HOME_QUESTION)
    if "price" not in blocked and "budget" not in blocked:
        choices.append(PRICE_QUESTION)
    if "amenities" not in blocked:
        choices.append(AMENITIES_QUESTION)
    for question in choices:
        if question != last:
            return question
    return "What else would you like to know?"


FALLBACK_QUESTION = "What else would you like to know?"
OFFER_THE_VISIT = object()


def question_after_purpose():
    """After a purpose answer, do not return to the location or the kind of home."""
    topics = conversation_memory.setdefault("covered_topics", [])
    added = [topic for topic in ("location", "home") if topic not in topics]
    topics.extend(added)
    try:
        return next_question()
    finally:
        for topic in added:
            if topic in topics:
                topics.remove(topic)


def follow_on(lead, question=None):
    """One next question. A second 'what else' offers the visit instead."""
    chosen = next_question() if question is None else question
    if (
        chosen == FALLBACK_QUESTION
        and conversation_memory.get("fallback_asked")
        and not conversation_memory.get("visit_offered")
    ):
        return OFFER_THE_VISIT
    return f"{lead} {chosen}".strip()


def reply_for_purpose(user_text):
    """An investment or own-use answer is acknowledged here. The model is not called."""
    if not is_purpose_statement(user_text):
        return None
    if re.search(
        r"\b(price|cost|how much|possession|amenities|configuration|how far|distance|offer)\b",
        user_text or "",
        re.I,
    ):
        return None
    note_purpose(user_text)
    if conversation_memory.get("customer_purpose") == "live":
        lead = "Got it. You're looking at this for your own use."
    else:
        lead = "Got it. You're looking at this as an investment."
    conversation_memory["stage"] = "answer_faq"
    if conversation_memory.get("price_stated") or "price" in (
        conversation_memory.get("covered_topics") or []
    ):
        conversation_memory["open_project_asked"] = True
        return f"{lead} {OPEN_PROJECT_QUESTION}"
    return f"{lead} {price_statement()}"


def price_statement():
    """The stored starting price, spoken once, with no permission question."""
    remember_covered("price")
    conversation_memory["price_stated"] = True
    sentences = []
    for project in _focused_projects():
        if project["price_known"]:
            sentences.append(f"{project['spoken']} starts from {project['price_spoken']}.")
        else:
            sentences.append(
                f"The price for {project['spoken']} will be discussed by our sales advisor."
            )
    return " ".join(sentences)


def payment_and_open():
    """Payment, then one open question. Amenities are not offered here."""
    conversation_memory["payment_stated"] = True
    conversation_memory["open_project_asked"] = True
    return (
        f"{PROJECT_KB['payment']}. "
        "Our sales advisor can explain the current plans. "
        f"{OPEN_PROJECT_QUESTION}"
    )


def asks_about_payment(text):
    """They asked about payment. A no to that topic is not a request."""
    low = (text or "").lower()
    if not re.search(r"\bpayment\b", low):
        return False
    if re.search(r"\b(no|not|don't|dont|do not|without)\b", low):
        return False
    return True


def callback_offer():
    conversation_memory["awaiting_callback"] = True
    conversation_memory["stage"] = "answer_faq"
    return CALLBACK_QUESTION


def open_project_or_visit(lead):
    """Ask once if they want anything else. The next no offers the visit."""
    if conversation_memory.get("open_project_asked"):
        return OFFER_THE_VISIT
    conversation_memory["open_project_asked"] = True
    return f"{lead} {_open_project_question()}".strip()


def budget_in_crore(text):
    low = (text or "").lower().replace(",", "")
    crore = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", low)
    if crore:
        return float(crore.group(1))
    lakh = re.search(r"(\d+(?:\.\d+)?)\s*lakh", low)
    if lakh:
        return float(lakh.group(1)) / 100.0
    return None


def price_is_too_high(text):
    """A budget at or below 1.8 crore, or a line that the price is too high."""
    if re.search(r"\btoo expensive\b", text or "", re.I):
        return True
    amount = budget_in_crore(text)
    return amount is not None and amount <= 1.8


def accepts_named_topic(user_text):
    """A longer yes still accepts the price or the payment that was just offered."""
    topic = topic_just_asked()
    low = (user_text or "").lower()
    if topic == "price" and re.search(r"\b(would like|want|like) to know\b", low):
        return True
    if topic == "payment" and re.search(r"\b(let me know|go ahead)\b", low):
        return True
    return False


def last_question_is_open_project():
    last = (conversation_memory.get("last_agent_question") or "").lower()
    return "anything else" in last and "project" in last


def _politely_finished(text):
    """A no with thanks, or 'not that much', is finished. A bare no is not."""
    low = (text or "").lower()
    if re.search(r"\bnot that much\b", low):
        return True
    return (
        re.search(r"\bthank you\b", low) is not None
        and re.search(r"\b(no|nothing|that'?s all|thats all)\b", low) is not None
    )


def thanks_without_a_question(text):
    """Thanks with no new question. It is not a yes to the visit."""
    low = (text or "").lower()
    if re.search(r"\bthanks?\b|\bthank you\b", low) is None:
        return False
    if "?" in (text or ""):
        return False
    if is_new_faq_question(text) or wants_site_visit(text):
        return False
    return True


def reply_for_open_project(user_text):
    """A yes invites their question. A bare no offers the visit. Thanks closes."""
    if not last_question_is_open_project():
        return None
    if _politely_finished(user_text):
        return OFFER_THE_VISIT
    if is_direct_project_question(user_text) or is_new_faq_question(user_text):
        return None
    if thanks_without_a_question(user_text):
        return OFFER_THE_VISIT
    low = (user_text or "").lower()
    if (
        is_clear_negative(user_text)
        or declines_offered_topic(user_text)
        or is_unsure(user_text)
        or re.search(r"\b(nothing|no)\b", low)
    ):
        return OFFER_THE_VISIT
    if is_positive(user_text) or is_bare_okay(user_text):
        return "Sure, what would you like to know?"
    return None


def known_transition(user_text):
    """Price, payment, a lower budget, or the one open question. None leaves the turn alone."""
    if conversation_memory.get("awaiting_callback"):
        if is_direct_project_question(user_text) or is_new_faq_question(user_text):
            conversation_memory["awaiting_callback"] = False
            return None
        conversation_memory["awaiting_callback"] = False
        if is_clear_negative(user_text) or declines_offered_topic(user_text):
            return OFFER_THE_VISIT
        if is_positive(user_text):
            return "ADVISOR"
        return None
    if price_is_too_high(user_text):
        return budget_suggestion(user_text)
    if asks_about_payment(user_text):
        conversation_memory["stage"] = "answer_faq"
        return payment_and_open()
    if approves_the_price(user_text) and (
        conversation_memory.get("price_stated")
        or conversation_memory.get("active_project_ids")
    ):
        if not last_question_is_open_project():
            conversation_memory["stage"] = "answer_faq"
            conversation_memory["open_project_asked"] = True
            return f"Understood. {_open_project_question()}"
    return reply_for_open_project(user_text)


def route_known(reply):
    if reply == "ADVISOR":
        return advisor_followup_twiml()
    return response_for(reply)


def drop_restated_location(answer):
    """Once the greeting has given the location, do not say Electronic City again."""
    if "location" not in (conversation_memory.get("covered_topics") or []):
        return answer
    kept = [
        sentence
        for sentence in split_sentences(answer)
        if not re.search(r"\b(electronic city|hosur road)\b", sentence, re.I)
    ]
    return " ".join(kept)


def drop_restated_theme(answer):
    """Once the greeting has given the theme, do not say New York again."""
    if not conversation_memory.get("theme_spoken") or not answer:
        return answer
    kept = [
        sentence
        for sentence in split_sentences(answer)
        if not re.search(r"\bnew york\b", sentence, re.I)
    ]
    return " ".join(kept)


def asks_what_it_means(text):
    return re.search(r"\bwhat does (?:it|that|this) mean\b", text or "", re.I) is not None


def asks_for_a_floor_plan(text):
    """A layout question. A bare 'what does it mean' counts only after a layout line."""
    low = (text or "").lower()
    if re.search(
        r"\b(layout|floor\s*plans?|floorplan|internal (?:zoning|joining)|zoning)\b",
        low,
    ):
        return True
    if not asks_what_it_means(text):
        return False
    last = " ".join(
        part for part in (
            conversation_memory.get("last_agent_question") or "",
            conversation_memory.get("last_spoken_reply") or "",
        ) if part
    ).lower()
    return re.search(r"\b(layout|floor\s*plans?|floorplan|zoning|joining)\b", last) is not None


def drop_invented_floor_plan(answer):
    """Drop a model question about a layout, a floor plan, or zoning."""
    kept = []
    for sentence in split_sentences(answer or ""):
        if "?" in sentence and re.search(
            r"\b(layout|floor\s*plans?|floorplan|zoning|joining)\b",
            sentence,
            re.I,
        ):
            continue
        if re.search(r"\b(internal zoning|internal joining|zoning)\b", sentence, re.I):
            continue
        kept.append(sentence)
    return " ".join(kept)


def reply_for_floor_plan(user_text):
    """The stored size is the floor-plan fact. The model does not invent one."""
    if not asks_for_a_floor_plan(user_text):
        return None
    parts = []
    config = conversation_memory.get("customer_configuration")
    size = UNIT_SIZES.get(config or "")
    last = conversation_memory.get("last_spoken_reply") or ""
    numbers = re.findall(r"\d{3,4}", size or "")
    if size and (not numbers or not all(number in last for number in numbers)):
        parts.append(size.rstrip("."))
    parts.append("Our sales advisor can share the floor plans.")
    will_decide = defers_the_visit(user_text) or re.search(
        r"\bi will decide\b", user_text or "", re.I
    )
    if conversation_memory.get("visit_offered") and will_decide:
        conversation_memory["stage"] = "closed"
        return f"{' '.join(parts)} {ADVISOR_CLOSE}"
    if not conversation_memory.get("visit_offered"):
        conversation_memory["stage"] = "answer_faq"
    return " ".join(parts)


def move_on_line():
    """One next question. A second 'what else' offers the visit instead."""
    return follow_on("That's alright.")


def _script_question_line():
    """The next script question. A second fallback offers the visit."""
    line = follow_on("")
    if line is OFFER_THE_VISIT:
        conversation_memory["visit_offered"] = True
        conversation_memory["stage"] = "propose_slot"
        return visit_schedule_question()
    return line


def _spoken_acknowledgement():
    """Okay, fine, or you can proceed moves to the next script question."""
    line = move_on_line()
    if line is OFFER_THE_VISIT:
        conversation_memory["visit_offered"] = True
        conversation_memory["stage"] = "propose_slot"
        return visit_schedule_question()
    return line


_FACT_MONTHS = (
    "january|february|march|april|may|june|july|august|"
    "september|october|november|december"
)
FACT_NOT_CONFIRMED = "That is not confirmed."


def _strict_fact_question(text):
    """A question about area, an unnamed place, a time, or a date."""
    raw = text or ""
    if re.search(r"\b(visit|callback|call me back|call back)\b", raw, re.I):
        return None
    asks = re.search(r"\b(what|which|how|when|where)\b|\?", raw, re.I) is not None
    if not asks and not re.search(r"\b(metro|mall|landmark)\b", raw, re.I):
        return None
    if catalog.part_of_city(raw) and not re.search(
        r"\b(metro|mall|landmark|how far|how long)\b", raw, re.I
    ):
        return None
    if re.search(r"\bexact location\b", raw, re.I):
        return None
    if re.search(
        r"\b(carpet|built[\s-]?up|building area|super area|unit size|size range|"
        r"how big|how large|square feet|sq\.?\s*ft|carpet area|exact area|building size)\b",
        raw,
        re.I,
    ) or re.search(r"\b(?:what|which)\b.{0,40}\b(?:size|area)\b", raw, re.I):
        return "area"
    if re.search(
        r"\b(when|what date|which date|how long|how many minutes|possession date)\b",
        raw,
        re.I,
    ) or re.search(rf"\b(?:{_FACT_MONTHS}|20\d{{2}})\b", raw, re.I):
        return "date"
    if re.search(r"\b\d+\s*-?\s*(?:minutes?|hours?)\b", raw, re.I):
        return "time"
    if _specific_names(raw) or re.search(r"\b(metro|mall|landmark|landmarks)\b", raw, re.I):
        return "place"
    return None


def _stored_place_text():
    parts = []
    for project in catalog.PROJECTS:
        for value in (
            project.get("spoken"),
            project.get("place"),
            project.get("location"),
            project.get("theme"),
        ):
            if value:
                parts.append(value.lower())
        if project.get("part"):
            parts.append(f"{project['part']} bengaluru")
    parts.append(str(PROJECT_KB.get("location") or "").lower())
    return parts


def _specific_names(text):
    """Place names in the customer's words that are not already on a project card."""
    found = re.findall(
        r"\b(?:[A-Z]{2,}|[A-Z][a-z]+)(?:\s+(?:[A-Z]{2,}|[A-Z][a-z]+))+\b",
        text or "",
    )
    stored = _stored_place_text()
    names = []
    for name in found:
        low = name.lower()
        if re.search(r"\b(bhk|luxe|grande)\b", low):
            continue
        if any(low in item or item in low for item in stored):
            continue
        names.append(low)
    return names


def _unguarded_place_words(text):
    """Lower-case place words the customer used that are not already on a card."""
    skip = {
        "metro", "mall", "landmark", "landmarks", "where", "location", "located",
        "near", "nearby", "distance", "walk", "walking", "connectivity", "road",
        "minute", "minutes", "hour", "hours", "about", "there", "project",
        "would", "could", "please", "which", "what", "when", "from", "close",
        "closer", "around", "going", "looking", "building", "exact", "area",
        "size", "sobha", "bengaluru", "bangalore", "magnus", "homes", "home",
    }
    stored = " ".join(_stored_place_text())
    words = []
    for word in re.findall(r"[a-z]{5,}", (text or "").lower()):
        if word in STOPWORDS or word in skip or word in stored:
            continue
        words.append(word)
    return words


def _norm_fact(text):
    text = (text or "").lower()
    text = text.replace("sq. ft.", "sq ft").replace("sq.ft.", "sq ft")
    text = text.replace("square feet", "sq ft").replace("square foot", "sq ft")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _fact_markers(sentence):
    markers = re.findall(r"\b\d{3,5}\b", sentence or "")
    markers += [
        item.lower()
        for item in re.findall(rf"\b(?:{_FACT_MONTHS}|20\d{{2}})\b", sentence or "", flags=re.I)
    ]
    for match in re.finditer(r"\b(\d+)\s*-?\s*(minutes?|hours?)\b", sentence or "", re.I):
        markers.append(match.group(1))
        markers.append(match.group(2).lower()[:6])
    markers += _specific_names(sentence)
    for word in ("metro", "mall", "landmark", "landmarks"):
        if re.search(rf"\b{word}\b", sentence or "", re.I):
            markers.append(word)
    return markers


def _checked_fact(sentence):
    if re.search(r"\b(sq\.?\s*ft|square feet|carpet|built[\s-]?up|acres?)\b", sentence or "", re.I) and re.search(
        r"\d{3,5}", sentence or ""
    ):
        return "area"
    if re.search(r"\b\d+\s*-?\s*(?:minutes?|hours?)\b", sentence or "", re.I):
        return "time"
    if re.search(rf"\b(?:{_FACT_MONTHS}|20\d{{2}})\b", sentence or "", re.I):
        return "date"
    if _specific_names(sentence) or re.search(r"\b(metro|mall|landmark|landmarks)\b", sentence or "", re.I):
        return "place"
    return None


def _sentence_appears(sentence, source):
    needle = _norm_fact(sentence)
    if len(needle) < 12:
        return False
    return needle in _norm_fact(source)


def _facts_are_written(sentence, source):
    """The area, place, time, or date in this sentence is written in the source."""
    if _sentence_appears(sentence, source):
        return True
    needed = _fact_markers(sentence)
    if not needed:
        return False
    blob = (source or "").lower()
    return all(item in blob for item in needed)


def drop_known_purpose_recap(answer):
    """A size or fact answer should not add 'Got it, Name' or restate the purpose."""
    kept = []
    for sentence in split_sentences(answer or ""):
        low = sentence.lower().strip()
        if re.match(r"^got it\b", low):
            continue
        if re.search(r"\b(since you are|you are looking at this|you're looking at this)\b", low) and re.search(
            r"\b(own use|investment)\b", low
        ):
            continue
        kept.append(sentence)
    return " ".join(kept).strip()


def keep_written_facts(answer, source):
    """Drop an area, place, time, or date sentence that is not written in the source."""
    kept = []
    dropped = False
    for sentence in split_sentences(answer or ""):
        if not _checked_fact(sentence):
            kept.append(sentence)
            continue
        if _facts_are_written(sentence, source):
            kept.append(sentence)
        else:
            dropped = True
    leftover = " ".join(kept).strip()
    if dropped and not any(_checked_fact(sentence) for sentence in kept):
        if leftover:
            return f"{leftover} {FACT_NOT_CONFIRMED}"
        return FACT_NOT_CONFIRMED
    return leftover


def drop_unasked_place_question(user_query, answer):
    """Drop a follow-up question about a place the customer did not name."""
    asked_names = set(_specific_names(user_query))
    asked_words = set()
    for word in (
        "metro", "mall", "landmark", "landmarks", "where", "location",
        "located", "near", "distance", "walk", "connectivity",
    ):
        if re.search(rf"\b{word}\b", user_query or "", re.I):
            asked_words.add(word)
    place_words = (
        "metro", "mall", "landmark", "landmarks", "where", "location",
        "located", "near", "nearby", "distance", "walk", "walking",
        "connectivity", "road",
    )
    kept = []
    for sentence in split_sentences(answer or ""):
        if "?" not in sentence:
            kept.append(sentence)
            continue
        names = set(_specific_names(sentence))
        words = {
            word for word in place_words if re.search(rf"\b{word}\b", sentence, re.I)
        }
        if names - asked_names or words - asked_words:
            continue
        kept.append(sentence)
    return " ".join(kept).strip()


def _written_area_from_cards():
    lines = []
    for project in _focused_projects():
        if (project.get("size_band") or "").strip():
            lines.append(_home_line(project, include_size=True))
    return " ".join(lines).strip()


def _project_fact_source(brochure_context):
    cards = "\n".join(catalog.card(project) for project in _focused_projects())
    kb = ""
    if any(project["id"] == "sobha-townpark" for project in _focused_projects()):
        kb = " ".join(str(value) for value in PROJECT_KB.values())
    return f"{brochure_context or ''}\n{cards}\n{kb}"


def _spaced_map(text):
    """A brochure map read as single capitals, not a spoken sentence."""
    return len(re.findall(r"\b[A-Z]\b", text or "")) >= 6


def _collapse_map_tokens(text):
    """Join letters and digits that the map split apart. Real words stay separate."""
    out = []
    buf = ""

    def flush():
        nonlocal buf
        if buf:
            out.append(buf)
            buf = ""

    for token in (text or "").split():
        if len(token) == 1 and token.isalnum():
            buf += token
        elif buf and token.isupper() and token.isalpha() and len(token) <= 3:
            buf += token
        else:
            flush()
            out.append(token)
    flush()
    words = []
    for token in out:
        if any(char.isdigit() for char in token) or (token.isupper() and len(token) > 3):
            for word in ("MINUTES", "MINUTE", "WALK", "DRIVE", "MIN", "TO"):
                token = re.sub(word, f" {word} ", token)
            words.extend(token.split())
        else:
            words.append(token)
    return " ".join(words)


def _distance_phrases(text):
    """Walk and drive times written on a location map."""
    collapsed = _collapse_map_tokens(text)
    found = []
    for match in re.finditer(
        r"(\d+)\s+MIN\s+(WALK|DRIVE)\s+TO\s+(.+?)(?=\s+\d+\s+MIN\b|$)",
        collapsed,
    ):
        minutes, mode, place = match.groups()
        place = re.split(r"\s+(?:LO|GREEN|YELLOW|PINK|LOCATION)\b", place, maxsplit=1)[0]
        place = re.sub(r"\s+", " ", place).strip(" .")
        if place and len(place) < 80:
            found.append((minutes, mode.lower(), place))
    return found


def _spoken_distance(user_text, source):
    """One distance sentence. A metro question prefers the metro station."""
    phrases = _distance_phrases(source)
    if not phrases:
        return None
    metro = [item for item in phrases if "metro" in item[2].lower()]
    if re.search(r"\bmetro\b", user_text or "", re.I) and metro:
        minutes, mode, place = metro[0]
    else:
        minutes, mode, place = phrases[0]
    project = _known_project_phrase() or "The project"
    return f"{project} is a {minutes} minute {mode} from {place}."


def _written_fact(kind, user_text, source):
    """One sentence copied from the brochure or the card, or nothing."""
    if kind == "area":
        written = _written_area_from_cards()
        if written:
            return written
    sentences = [item.strip() for item in split_sentences(source or "") if item.strip()]
    needed = [item.lower() for item in _specific_names(user_text)]
    needed += _unguarded_place_words(user_text)
    needed += [
        item.lower()
        for item in re.findall(rf"\b(?:{_FACT_MONTHS}|20\d{{2}})\b", user_text or "", flags=re.I)
    ]
    for match in re.finditer(r"\b(\d+)\s*-?\s*(minutes?|hours?)\b", user_text or "", re.I):
        needed.append(match.group(1))
        needed.append(match.group(2).lower()[:6])
    for word in ("metro", "mall", "landmark", "landmarks"):
        if re.search(rf"\b{word}\b", user_text or "", re.I):
            needed.append(word)
    if kind == "area":
        for sentence in sentences:
            if re.search(r"\b(size|sq\.?\s*ft|carpet|area)\b", sentence, re.I) and re.search(
                r"\d{3,5}", sentence
            ):
                return sentence
        return None
    if not needed:
        return None
    blob = _norm_fact(source)
    if any(item not in blob for item in needed):
        return None
    for sentence in sentences:
        low = sentence.lower()
        if all(item in low for item in needed):
            return sentence
    return None


def _answer_strict_fact(user_text, kind):
    """Speak the written sentence. An unwritten area, place, time, or date is not confirmed."""
    if kind == "area":
        written = _written_area_from_cards()
        if written:
            return written
    _load_focus_brochures(_focused_projects())
    brochure_context, _score = retrieve_context(
        "floorplan" if kind == "area" else "location",
        turn_query(user_text),
    )
    source = _project_fact_source(brochure_context)
    if kind == "place" and re.search(
        r"\b(metro|distance|how far|how long|walk)\b", user_text or "", re.I
    ):
        spoken = _spoken_distance(user_text, source)
        if spoken:
            followed = follow_on(spoken)
            return spoken if followed is OFFER_THE_VISIT else followed
    written = _written_fact(kind, user_text, source) or FACT_NOT_CONFIRMED
    if _spaced_map(written):
        return FACT_NOT_CONFIRMED
    return written


def _statement(text):
    return " ".join(sentence for sentence in split_sentences(text or "") if "?" not in sentence)


def repeats_previous_answer(answer):
    """The same fact as the line just spoken."""
    new_text = _norm_fact(_statement(answer))
    old_text = _norm_fact(_statement(conversation_memory.get("last_spoken_reply") or ""))
    if not new_text or not old_text:
        return False
    if new_text == old_text:
        return True
    new = _content_words(new_text)
    old = _content_words(old_text)
    if len(new) < 4 or not old:
        return False
    if len(old) > int(len(new) * 1.5) + 2:
        return False
    shared = sum(1 for word in new if word in set(old))
    return shared / len(new) >= 0.75


def topic_of_text(text):
    """The fact a line is about, if it is one of these."""
    last = (text or "").lower()
    if not last:
        return None
    if re.search(r"\bbudget\b", last):
        return "budget"
    if re.search(r"\bpayment\b", last):
        return "payment"
    if re.search(r"\b(price|cost|spend|crore)\b", last):
        return "price"
    if re.search(r"\b(amenities|amenity)\b", last):
        return "amenities"
    if re.search(r"\blocation\b", last):
        return "location"
    if re.search(r"\bkind of home\b", last):
        return "home"
    if re.search(
        r"\b(size|sizes|range|luxe|grande|sq|larger|smaller|layout|square)\b",
        last,
    ):
        return "size"
    if re.search(r"\b(configurations?|bhk|bedroom)\b", last):
        return "configuration"
    if re.search(r"\b(investment|live in|own use)\b", last):
        return "purpose"
    if re.search(r"\b(visit|schedule)\b", last):
        return "visit"
    return None


def _amenities_come_from_brochure():
    """Townpark amenities stay written. Every other focused project uses its brochure."""
    ids = conversation_memory.get("active_project_ids") or []
    focus = [catalog.BY_ID[item] for item in ids if item in catalog.BY_ID]
    if not focus:
        return False
    return not (len(focus) == 1 and focus[0]["id"] == "sobha-townpark")


def fact_for_offered_topic(topic):
    """The stored project fact for a topic the customer agreed to hear."""
    ids = conversation_memory.get("active_project_ids") or []
    focus = [catalog.BY_ID[item] for item in ids if item in catalog.BY_ID]
    if topic == "amenities" and _amenities_come_from_brochure():
        return None
    if len(focus) > 1 or (focus and focus[0]["id"] != "sobha-townpark"):
        if topic == "home":
            return " ".join(f"{project['spoken']} is {project['theme']}." for project in focus)
        if topic == "price":
            return price_statement()
        if topic == "location":
            return catalog.location_line(focus, name_projects=True)
    if topic == "home":
        return "SOBHA Townpark is a New York-themed luxury community."
    if topic == "price":
        return price_statement()
    if topic == "payment":
        return PROJECT_KB["payment"] + "."
    if topic == "amenities":
        return f"SOBHA Townpark offers {PROJECT_KB['amenities']}."
    if topic == "location":
        return f"SOBHA Townpark is located {PROJECT_KB['location']}."
    return None


def reply_for_accepted_topic(user_text):
    """A yes to an offered topic is answered here. A yes to a visit is not."""
    heard = is_positive(user_text) or asks_what_it_means(user_text) or accepts_named_topic(user_text)
    if not heard or not conversation_memory.get("last_agent_question"):
        return None
    topic = topic_just_asked()
    if topic == "home" and conversation_memory.get("theme_spoken"):
        conversation_memory["stage"] = "answer_faq"
        conversation_memory["awaiting_visit_decision"] = False
        return follow_on("Understood.")
    if topic == "price":
        conversation_memory["stage"] = "answer_faq"
        conversation_memory["awaiting_visit_decision"] = False
        return price_statement()
    if topic == "payment":
        conversation_memory["stage"] = "answer_faq"
        conversation_memory["awaiting_visit_decision"] = False
        return payment_and_open()
    if topic == "amenities" and _amenities_come_from_brochure():
        conversation_memory["stage"] = "answer_faq"
        conversation_memory["awaiting_visit_decision"] = False
        answer = (grounded_reply(user_text) or "").strip()
        if not answer:
            return None
        remember_covered("amenities")
        if "?" in answer:
            return answer
        return follow_on(answer)
    fact = fact_for_offered_topic(topic)
    if not fact:
        return None
    remember_covered(topic)
    conversation_memory["stage"] = "answer_faq"
    conversation_memory["awaiting_visit_decision"] = False
    return follow_on(fact)


def topic_just_asked():
    """The fact the last question was waiting for, if it was one of these."""
    return topic_of_text(conversation_memory.get("last_agent_question") or "")


def leaves_any_configuration(text):
    """Any configuration is an open answer. It does not choose Luxe or Grande."""
    return re.search(
        r"\bany configuration\b|\bokay with any\b|\bfine with any\b",
        (text or "").lower(),
    ) is not None


def asks_to_hear_about_the_project(text):
    """They asked to hear about the project, not about one size."""
    return re.search(
        r"\b(?:about|regarding) the project\b",
        (text or "").lower(),
    ) is not None


def leaves_fact_open(text):
    """The customer is not supplying the fact just asked."""
    if is_unsure(text) or is_flexible_about_size(text) or leaves_any_configuration(text):
        return True
    return re.search(
        r"\b(no preference|not decided|haven'?t decided|haven'?t finalized|"
        r"not finalized|yet to finalize|you tell me|you decide|"
        r"decide(?:\s+this)?\s+later|"
        r"skip that|whatever you (?:think|suggest)|either way)\b",
        (text or "").lower(),
    ) is not None


def acknowledge_open(topic):
    """One acknowledgement and one different question."""
    if topic == "budget":
        nxt = next_question() if "location" in blocked_topics() else (
            HOME_QUESTION
            if (conversation_memory.get("last_agent_question") or "") == LOCATION_QUESTION
            else LOCATION_QUESTION
        )
        return f"That's alright, we can leave the budget for now. {nxt}"
    if topic == "size" and conversation_memory.get("size_decided"):
        variant = conversation_memory.get("customer_variant") or "selected"
        config = conversation_memory.get("customer_configuration") or "home"
        lead = f"That's alright, we'll keep the {variant} {config} range."
    elif topic == "size":
        lead = "That's alright, we can leave the size open."
    elif topic == "configuration":
        lead = "That's alright, we can leave the configuration open."
    else:
        lead = "That's alright."
    return f"{lead} {next_question()}"


def reply_for_open_answer(user_text):
    """Acknowledge an open answer before the model writes a reply. None when the model should answer."""
    if asks_about_an_amenity(user_text):
        return None
    if leaves_any_configuration(user_text):
        remember_open("configuration")
        lead = "That's alright, we can leave the configuration open."
        if asks_to_hear_about_the_project(user_text):
            conversation_memory["stage"] = "answer_faq"
            if conversation_memory.get("price_stated"):
                return f"{lead} {OPEN_PROJECT_QUESTION}"
            return f"{lead} {price_statement()}"
        return acknowledge_open("configuration")
    if not leaves_fact_open(user_text) or not conversation_memory.get("last_agent_question"):
        return None
    topic = topic_just_asked()
    if not topic and size_topic_open():
        topic = "size"
    if topic == "size":
        if conversation_memory.get("size_decided"):
            conversation_memory["size_closed_before_turn"] = True
            close_open_topic("size")
        else:
            remember_open("size")
        return acknowledge_open("size")
    if topic:
        remember_open(topic)
        return acknowledge_open(topic)
    if is_unsure(user_text) or is_flexible_about_size(user_text):
        return move_on_line()
    return None


def unmatched_reply_kind(text):
    """Positive, negative, neutral, or ambiguous, once the specific handlers have passed."""
    if (
        is_new_faq_question(text)
        or is_direct_project_question(text)
        or asks_for_a_floor_plan(text)
        or is_purpose_statement(text)
        or extract_configuration(text)
    ):
        return None
    low = (text or "").lower()
    if re.search(r"\b(maybe|perhaps|either|whatever)\b", low):
        return "ambiguous"
    if re.search(r"\b(sounds good|go ahead|that works)\b", low):
        return "positive"
    cleaned = re.sub(r"[^a-z\s]", "", low)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned in {"hmm", "hm", "i see", "go on", "uh", "um"} or re.fullmatch(r"h+m+", cleaned):
        return "neutral"
    if is_clear_negative(text) and not declines_the_project(text):
        return "negative"
    return None


def reply_for_unmatched(user_text):
    """A fixed line for a reply that would otherwise call the model."""
    kind = unmatched_reply_kind(user_text)
    if not kind:
        return None
    if conversation_memory.get("stage") == "qualify":
        conversation_memory["stage"] = "answer_faq"
    if kind == "positive":
        accepted = reply_for_accepted_topic("Yes.")
        if accepted:
            return accepted
        return move_on_line()
    if kind == "neutral":
        return move_on_line()
    if kind == "ambiguous":
        topic = topic_just_asked()
        if not topic and size_topic_open():
            topic = "size"
        if topic:
            remember_open(topic)
            return acknowledge_open(topic)
        return move_on_line()
    topic = topic_just_asked()
    if topic:
        remember_declined(topic)
    return follow_on("That's alright.")


def unmatched_visit_response(user_text):
    """The visit question has its own line for each unmatched reply kind."""
    kind = unmatched_reply_kind(user_text)
    if kind in ("positive", "ambiguous"):
        _remember_visit(user_text, "Clear yes")
        return ask_for_the_visit_time()
    if kind == "neutral":
        return visit_needs_a_clear_yes_twiml()
    return None


def leave_closed_size(user_query, answer):
    """Once a size is stored, drop a later size question and keep the rest of the answer."""
    if not (
        conversation_memory.get("size_decided")
        and conversation_memory.get("size_closed_before_turn")
        and not customer_reopens_size(user_query)
    ):
        return answer
    kept = [
        sentence
        for sentence in split_sentences(answer)
        if not asks_customer_to_choose_size(sentence)
    ]
    if not kept:
        return ""
    return " ".join(kept)


def customer_asks_about_configuration(text):
    """The customer asked to hear configurations. A parked topic stays parked otherwise."""
    return re.search(
        r"\b(configuration|configurations|floor plan|floorplan|bhk|bedroom|layout|sizes|size)\b",
        text or "",
        re.I,
    ) is not None


def sentence_asks_to_pick_configuration(sentence):
    """Any question that brings configurations back, including 'available configurations'."""
    if "?" not in (sentence or ""):
        return False
    return re.search(
        r"\b(configurations?|which bhk|specific configuration|specific sizes|"
        r"available configuration|available sizes|"
        r"one, two, three|smaller or larger|larger or smaller|"
        r"bedroom count|particular bedroom|specific bedroom|which bedroom|"
        r"bedroom or|prefer the \d|or the \d bedroom)\b",
        sentence,
        re.I,
    ) is not None


def sentence_lists_bhk_menu(sentence):
    """A recital of the 1 to 4 BHK menu, not one home's size."""
    if re.search(r"\b1\s*bhk\s*to\s*4\s*bhk\b", sentence or "", re.I):
        return True
    if re.search(r"\b(1|one)\s+to\s+(4|four)\s+bhk\b", sentence or "", re.I):
        return True
    if re.search(r"\b(one|1)\s+to\s+(four|4)\s+bedrooms?\b", sentence or "", re.I):
        return True
    if re.search(
        r"\b(1|one)\b.{0,40}\b(2|two)\b.{0,40}\b(3|three)\b.{0,40}\b(4|four)\b",
        sentence or "",
        re.I,
    ):
        return True
    labels = []
    for item in re.findall(r"\b[1-4]\s*bhk\b", sentence or "", re.I):
        key = re.sub(r"\s+", " ", item.lower())
        if key not in labels:
            labels.append(key)
    return len(labels) >= 3


_PERCENT_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
}
_PERCENT_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}


def _words_to_int(phrase):
    """A percent spoken as words, such as sixty seven. None when it is not a number."""
    parts = re.split(r"[-\s]+", (phrase or "").lower().strip())
    if len(parts) == 1 and parts[0] in _PERCENT_ONES:
        return _PERCENT_ONES[parts[0]]
    if len(parts) == 1 and parts[0] in _PERCENT_TENS:
        return _PERCENT_TENS[parts[0]]
    if len(parts) == 2 and parts[0] in _PERCENT_TENS and parts[1] in _PERCENT_ONES:
        return _PERCENT_TENS[parts[0]] + _PERCENT_ONES[parts[1]]
    return None


def _spoken_percent_numbers(sentence):
    """The percents in one sentence, as digit strings."""
    numbers = []
    for match in re.finditer(r"\d+\s*(?:%|percent)", sentence or "", re.I):
        digits = re.sub(r"\D", "", match.group(0))
        if digits:
            numbers.append(digits)
    ones = "|".join(_PERCENT_ONES)
    tens = "|".join(_PERCENT_TENS)
    pattern = rf"\b((?:{tens})(?:[-\s](?:{ones}))?|(?:{ones}))\s+percent\b"
    for match in re.finditer(pattern, sentence or "", re.I):
        number = _words_to_int(match.group(1))
        if number is not None:
            numbers.append(str(number))
    return numbers


def _percent_in_source(number, source):
    compact = re.sub(r"\s+", "", (source or "").lower())
    return f"{number}%" in compact or f"{number}percent" in compact


def drop_unsupported_percent(answer, source=None):
    """Drop a percent the project facts and the retrieved brochure passage do not contain."""
    facts = source if source is not None else " ".join(
        str(value) for value in PROJECT_KB.values()
    )
    kept = []
    for sentence in split_sentences(answer):
        numbers = _spoken_percent_numbers(sentence)
        if any(not _percent_in_source(number, facts) for number in numbers):
            continue
        kept.append(sentence)
    return " ".join(kept)


def asks_about_an_amenity(text):
    """Open space, the clubhouse, the pool, or the amenities list."""
    return re.search(
        r"\b(amenities|amenity|open spaces?|club\s*house|swimming pools?|pools?)\b",
        text or "",
        re.I,
    ) is not None


def drop_unasked_amenity_question(user_query, answer):
    """Do not offer an amenity. A question about one is answered, not followed by another."""
    asked = asks_about_an_amenity(user_query) or (
        asks_about_an_amenity(conversation_memory.get("last_agent_question") or "")
        and (is_positive(user_query) or asks_what_it_means(user_query))
    )
    kept = []
    removed = False
    for sentence in split_sentences(answer or ""):
        if "?" in sentence and asks_about_an_amenity(sentence):
            removed = True
            continue
        kept.append(sentence)
    spoken = " ".join(kept)
    if not spoken and removed:
        conversation_memory["open_project_asked"] = True
        return OPEN_PROJECT_QUESTION
    if removed and spoken and "?" not in spoken and not conversation_memory.get("open_project_asked"):
        conversation_memory["open_project_asked"] = True
        return f"{spoken} {OPEN_PROJECT_QUESTION}"
    if asked and spoken and "?" not in spoken and not conversation_memory.get("open_project_asked"):
        conversation_memory["open_project_asked"] = True
        return f"{spoken} {OPEN_PROJECT_QUESTION}"
    return spoken


def leave_closed_configuration(user_query, answer):
    """Once configuration is left open, do not ask the BHK menu again unless they ask."""
    if conversation_memory.get("customer_configuration"):
        return answer
    left_open = "configuration" in (conversation_memory.get("open_topics") or [])
    if not left_open and not conversation_memory.get("configuration_skipped"):
        return answer
    asked = customer_asks_about_configuration(user_query)
    kept = []
    for sentence in split_sentences(answer):
        if sentence_asks_to_pick_configuration(sentence):
            continue
        if not asked and sentence_lists_bhk_menu(sentence):
            continue
        kept.append(sentence)
    if not kept:
        return ""
    spoken = " ".join(kept)
    if "?" not in spoken:
        return f"{spoken} {next_question()}"
    return spoken


def sentence_claims_chosen_configuration(sentence):
    """A claim that a configuration was chosen, when none was stored."""
    return re.search(
        r"\b(already chosen|have chosen|you chose|you selected)\b",
        sentence or "",
        re.I,
    ) is not None and re.search(r"\bconfiguration\b", sentence or "", re.I) is not None


def drop_false_configuration_claim(answer):
    if not answer or conversation_memory.get("customer_configuration"):
        return answer
    kept = [
        sentence
        for sentence in split_sentences(answer)
        if not sentence_claims_chosen_configuration(sentence)
    ]
    return " ".join(kept)


def leave_blocked_topics(answer):
    """Drop a question whose topic was already spoken or declined."""
    if not answer:
        return answer
    blocked = blocked_topics()
    kept = []
    dropped = False
    for sentence in split_sentences(answer):
        topic = topic_of_text(sentence)
        if topic and topic in blocked and "?" in sentence:
            dropped = True
            continue
        kept.append(sentence)
    if not kept:
        return ""
    spoken = " ".join(kept)
    if dropped and "?" not in spoken:
        return f"{spoken} {next_question()}"
    return spoken


def drop_question_just_answered(answer):
    """Do not ask to hear a topic the same reply has just stated."""
    if not answer:
        return answer
    stated = set()
    kept = []
    dropped = False
    for sentence in split_sentences(answer):
        topic = topic_of_text(sentence)
        if topic in ("home", "price", "amenities", "location") and "?" not in sentence:
            stated.add(topic)
            remember_covered(topic)
        if topic in stated and "?" in sentence:
            dropped = True
            continue
        kept.append(sentence)
    if not kept:
        return ""
    spoken = " ".join(kept)
    if dropped and "?" not in spoken:
        return f"{spoken} {next_question()}"
    return spoken


def declines_offered_topic(text):
    """A no to the last offer. 'Not interested in that' is the offer, not the whole call."""
    low = (text or "").lower()
    if re.search(r"\bnot interested in (that|it|those|them)\b", low):
        return True
    if re.search(r"\bnot interested to know\b", low):
        return True
    if re.search(r"\bno,?\s+i am not\b", low):
        return True
    return re.search(
        r"\b(already told|already said|already asked|already answered|"
        r"you told|you mentioned|you asked|heard that|didn'?t answer|repeating)\b",
        low,
    ) is not None


def declines_the_project(text):
    """A bare 'not interested' ends the call. 'Not interested in that' does not."""
    if declines_offered_topic(text):
        return False
    return is_not_interested(text)


def reply_for_declined_topic(user_text):
    """Acknowledge a no to the last topic and ask about something still open."""
    if not declines_offered_topic(user_text) or not conversation_memory.get("last_agent_question"):
        return None
    topic = topic_just_asked()
    if topic:
        remember_declined(topic)
    if re.search(r"\b(already told|already said|you told|you mentioned)\b", user_text or "", re.I):
        lead = "Understood."
    else:
        lead = "That's alright."
    conversation_memory["stage"] = "answer_faq"
    conversation_memory["awaiting_visit_decision"] = False
    if topic == "amenities" or re.search(r"\bnot interested to know\b", user_text or "", re.I):
        return open_project_or_visit(lead)
    return follow_on(lead)


def _variant_number_map(label):
    line = UNIT_SIZES.get(label) or ""
    chunks = re.split(r"\b(Luxe|Grande)\b", line)
    mapping = {"Luxe": [], "Grande": []}
    current = None
    for chunk in chunks:
        if chunk in ("Luxe", "Grande"):
            current = chunk
        elif current:
            mapping[current].extend(re.findall(r"\d{3,4}", chunk))
    return mapping


def _named_configs(sentence):
    found = []
    for number, label in (("1", "1 BHK"), ("2", "2 BHK"), ("3", "3 BHK"), ("4", "4 BHK")):
        if re.search(rf"\b{number}\s*bhk\b", sentence or "", re.I) and label not in found:
            found.append(label)
    return found


def _segment_matches(label, part):
    numbers = re.findall(r"\d{3,4}", part or "")
    allowed = re.findall(r"\d{3,4}", UNIT_SIZES.get(label) or "")
    if not numbers or any(number not in allowed for number in numbers):
        return False
    variant_numbers = _variant_number_map(label)
    for variant in ("Luxe", "Grande"):
        claimed = []
        for match in re.finditer(
            rf"(\d{{3,4}})(?:\s+to\s+(\d{{3,4}}))?(?:\s+sq\.?\s*ft\.?)?\s+in\s+{variant}\b",
            part or "",
            re.I,
        ):
            claimed.append(match.group(1))
            if match.group(2):
                claimed.append(match.group(2))
        for match in re.finditer(
            rf"\b{variant}\b(?:\s+\w+){{0,6}}\s+(\d{{3,4}})(?:\s+to\s+(\d{{3,4}}))?",
            part or "",
            re.I,
        ):
            claimed.append(match.group(1))
            if match.group(2):
                claimed.append(match.group(2))
        if claimed and any(number not in variant_numbers.get(variant, []) for number in claimed):
            return False
    return True


def _recites_a_size(sentence):
    return (
        re.search(r"\b\d{3,4}\b", sentence or "") is not None
        and re.search(r"\b(sq|square|bhk|luxe|grande)\b", sentence or "", re.I) is not None
    )


def _townpark_sizes_apply():
    """Townpark ranges stay on Townpark. Another project uses its own card."""
    ids = conversation_memory.get("active_project_ids") or []
    return not ids or ids == ["sobha-townpark"]


def _plain_sheet(text):
    cleaned = (text or "").replace("&", "and")
    cleaned = cleaned.replace("–", " to ").replace("—", " to ")
    cleaned = re.sub(r"\bSq\.?\s*Ft\.?", "sq. ft.", cleaned, flags=re.I)
    return re.sub(r"\s+", " ", cleaned).strip(" ,")


def _spoken_sentence(text):
    """One sentence. A size that already ends at 'sq. ft.' does not gain another period."""
    body = (text or "").strip().rstrip(".")
    return f"{body}." if body else ""


def _home_line(project, include_size=False):
    """Configuration, and the size band when asked. Townpark sizes stay labeled Townpark."""
    if project["id"] == "sobha-townpark":
        stated = conversation_memory.get("customer_configuration")
        size = UNIT_SIZES.get(stated or "")
        if include_size and size:
            return f"SOBHA Townpark. {size}"
        detail = _plain_sheet(project["configuration"] or project["size_band"])
        return _spoken_sentence(f"SOBHA Townpark offers {detail}")
    config = _plain_sheet(project["configuration"])
    band = _plain_sheet(project["size_band"])
    if include_size and config and band:
        return _spoken_sentence(f"{project['spoken']} offers {config}, {band}")
    return _spoken_sentence(f"{project['spoken']} offers {config or band}")


def _foreign_size_reply(answer):
    """A Townpark size spoken for another project is replaced with that project's card."""
    kept = []
    replaced = False
    for sentence in split_sentences(answer):
        foreign = _recites_a_size(sentence) or re.search(r"\b(luxe|grande)\b", sentence, re.I)
        choosing = re.search(
            r"\b(which size|size within|bedroom count|particular bedroom|specific bedroom)\b",
            sentence,
            re.I,
        )
        if foreign or choosing:
            replaced = True
            continue
        kept.append(sentence)
    if not replaced:
        return answer
    body = " ".join(_home_line(project, include_size=True) for project in _focused_projects())
    tail = " ".join(kept).strip()
    if tail:
        return f"{body} {tail}".strip()
    return body


def use_unit_sizes(user_query, answer):
    """A size recital uses the stored ranges. Swapped Luxe and Grande labels are replaced."""
    if not answer:
        return answer
    if not _townpark_sizes_apply():
        return _foreign_size_reply(answer)
    stored = conversation_memory.get("customer_configuration")
    asked = customer_asks_about_configuration(user_query)
    rebuilt = []
    for sentence in split_sentences(answer):
        if not _recites_a_size(sentence):
            rebuilt.append(sentence)
            continue
        named = _named_configs(sentence)
        if stored in UNIT_SIZES and not asked and len(named) > 1:
            rebuilt.append(UNIT_SIZES[stored])
            continue
        if not named and stored in UNIT_SIZES:
            named = [stored]
        if named and any(not _segment_matches(label, sentence) for label in named):
            rebuilt.append(" ".join(UNIT_SIZES[label] for label in named))
            continue
        rebuilt.append(sentence)
    return " ".join(rebuilt)


def restore_denied_sizes(answer):
    """A stored size is not 'not listed'. Keep that line and ask the open question."""
    config = conversation_memory.get("customer_configuration")
    stored = UNIT_SIZES.get(config or "")
    if not stored or not answer:
        return answer
    sentences = split_sentences(answer)
    denied = False
    kept = []
    for sentence in sentences:
        denies = re.search(
            r"\b(not listed|not available|are not here|is not here)\b",
            sentence,
            re.I,
        ) and re.search(r"\b(size|sizes|sq|bhk|luxe|grande)\b", sentence, re.I)
        if denies:
            denied = True
            continue
        if re.search(r"\b(share|details)\b", sentence, re.I):
            kept.append(sentence)
            continue
        kept.append(sentence)
    if not denied:
        return answer
    kept = [
        sentence for sentence in kept
        if not re.search(r"\b(share|details)\b", sentence, re.I)
    ]
    conversation_memory["open_project_asked"] = True
    body = " ".join(kept).strip()
    if body:
        return f"{body} {stored} {OPEN_PROJECT_QUESTION}"
    return f"{stored} {OPEN_PROJECT_QUESTION}"


def drop_unasked_payment(user_query, answer):
    """A size choice should not be turned into a payment pitch."""
    if not answers_size_question(user_query):
        return answer
    if re.search(r"\b(price|payment|cost|crore)\b", (user_query or "").lower()):
        return answer
    sentences = re.findall(r"[^.?!]+[.?!]?", answer or "")
    kept = [
        sentence.strip()
        for sentence in sentences
        if sentence.strip() and not re.search(r"\b(payment|price|crore)\b", sentence, re.I)
    ]
    if kept:
        return " ".join(kept)
    variant = conversation_memory.get("customer_variant") or "selected"
    config = conversation_memory.get("customer_configuration") or "home"
    return f"That's the {variant} {config}. What else would you like to know about it?"


def decline_followup():
    """Leave the refused topic and ask what the customer wants next."""
    last_question = (conversation_memory.get("last_agent_question") or "").lower()
    topics = conversation_memory.setdefault("declined_topics", [])
    if "payment" in last_question and "payment" not in topics:
        topics.append("payment")
    elif re.search(r"\b(price|pricing)\b", last_question) and "pricing" not in topics:
        topics.append("pricing")
    if re.search(r"what would you like to know", last_question):
        return None
    config = conversation_memory.get("customer_configuration") or "home"
    variant = conversation_memory.get("customer_variant")
    home = f"{variant} {config}".strip() if variant else config
    if "payment" in topics:
        return f"Alright, we'll leave the payment plans. What would you like to know about the {home}?"
    if "pricing" in topics:
        return "Understood. What else would you like to know about the home?"
    return "Alright. What would you like to know next?"


def answering_last_question(text):
    if not conversation_memory.get("last_agent_question"):
        return False
    return is_short_continuation(text) or declining_last_offer(text) or answers_size_question(text)


def turn_intent(user_text):
    """A short reply keeps the topic of the question just asked."""
    if asks_about_an_amenity(user_text):
        return "amenities"
    last = conversation_memory.get("last_agent_question") or ""
    if asks_about_an_amenity(last) and (
        is_positive(user_text) or asks_what_it_means(user_text)
    ):
        return "amenities"
    if answering_last_question(user_text) and conversation_memory.get("last_intent"):
        return conversation_memory["last_intent"]
    return detect_intent(user_text)


def turn_query(user_text):
    if answering_last_question(user_text):
        return f"{conversation_memory.get('last_agent_question')} {user_text}"
    return user_text


def is_location_concern(text):
    """Customer commute or area preference. This is not the project's own location."""
    text_lower = (text or "").lower()
    if re.search(
        r"\b(too far|how far|closer|distance|commute|convenient|workplace|orr)\b",
        text_lower,
    ):
        return True
    if re.search(r"\b(working in|live in|living in|looking around|closer to)\b", text_lower):
        return True
    if extract_locality(text) and re.search(r"\b(working|around|far|closer|from)\b", text_lower):
        return True
    return False


def missing_requirement_question(text):
    """One qualification question, or None when the customer's point should be answered."""
    if conversation_memory.get("active_project_ids"):
        return None
    if (
        is_direct_project_question(text)
        or is_purpose_statement(text)
        or is_location_concern(text)
        or wants_site_visit(text)
        or needs_time(text)
    ):
        return None
    if not conversation_memory.get("customer_configuration"):
        if "configuration" in (conversation_memory.get("open_topics") or []):
            return None
        if conversation_memory.get("configuration_asked"):
            if is_short_continuation(text):
                return CONFIGURATION_FOLLOWUP
            return None
        return CONFIGURATION_QUESTION
    return None


def qualification_twiml(question):
    """Ask one qualification question and keep listening."""
    return f"<Response>{gather_block(question)}</Response>"


def hold_twiml():
    """Say the agent will wait. The open question is asked only after the quiet."""
    conversation_memory["question_after_hold"] = conversation_memory.get("last_agent_question") or ""
    response = Response(
        content=qualification_twiml("Sure, I will wait."),
        media_type="application/xml",
    )
    if conversation_memory.get("question_after_hold"):
        conversation_memory["last_agent_question"] = conversation_memory["question_after_hold"]
    return response


def wait_response(user_text):
    """A pause keeps the call open and does not repeat the last question."""
    if not is_a_hold(user_text):
        return None
    return hold_twiml()


def time_to_decide_twiml():
    """Accept hesitation and offer details. Does not start visit booking."""
    conversation_memory["stage"] = "closed"
    return Response(
        content=polite_exit_twiml(
            "No problem, take your time. "
            "I can ask our team to share the available project details with you. "
            "Thank you, and have a good day."
        ),
        media_type="application/xml",
    )


def escape_twiml(text):
    """Escape special characters for safe Twilio XML output."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def reset_memory():
    """Reset per-call conversation state."""
    conversation_memory["stage"] = "greeting"
    conversation_memory["faq_count"] = 0
    conversation_memory["last_intent"] = None
    conversation_memory["visit_preference"] = None
    conversation_memory["awaiting_visit_decision"] = False
    conversation_memory["visit_day"] = None
    conversation_memory["selected_slot"] = None
    conversation_memory["visit_outcome"] = None
    conversation_memory["empty_retry_count"] = 0
    conversation_memory["slot_pick_retries"] = 0
    conversation_memory["customer_locality"] = None
    conversation_memory["customer_configuration"] = None
    conversation_memory["last_agent_question"] = None
    conversation_memory["open_question"] = None
    conversation_memory["configuration_asked"] = False
    conversation_memory["customer_variant"] = None
    conversation_memory["size_decided"] = False
    conversation_memory["size_closed_before_turn"] = False
    conversation_memory["last_spoken_reply"] = None
    conversation_memory["declined_topics"] = []
    conversation_memory["covered_topics"] = []
    conversation_memory["open_topics"] = []
    conversation_memory["customer_purpose"] = None
    conversation_memory["visit_offered"] = False
    conversation_memory["fallback_asked"] = False
    conversation_memory["theme_spoken"] = False
    conversation_memory["price_stated"] = False
    conversation_memory["payment_stated"] = False
    conversation_memory["open_project_asked"] = False
    conversation_memory["awaiting_callback"] = False
    conversation_memory["awaiting_callback_time"] = False
    conversation_memory["callback_when"] = None
    conversation_memory["question_after_hold"] = ""
    conversation_memory["catalog_flow"] = False
    conversation_memory["catalog_done"] = False
    conversation_memory["part_asked"] = False
    conversation_memory["part_skipped"] = False
    conversation_memory["customer_part"] = None
    conversation_memory["customer_place"] = None
    conversation_memory["customer_name"] = None
    conversation_memory["awaiting_name"] = False
    conversation_memory["name_reasked"] = False
    conversation_memory["opening_text"] = ""
    conversation_memory["customer_bedrooms"] = None
    conversation_memory["config_prompted"] = False
    conversation_memory["configuration_skipped"] = False
    conversation_memory["purpose_prompted"] = False
    conversation_memory["purpose_skipped"] = False
    conversation_memory["wants_plot"] = False
    conversation_memory["price_ceiling"] = None
    conversation_memory["price_strict"] = False
    conversation_memory["awaiting_suggestion"] = False
    conversation_memory["pending_project_ids"] = []
    conversation_memory["active_project_ids"] = []
    conversation_memory["narrow_asked"] = False
    conversation_memory["pair_briefed"] = False
    conversation_memory["pair_overview_spoken"] = False
    conversation_memory["location_detail_spoken"] = False
    conversation_memory["last_location_line"] = ""
    conversation_memory["customer_language"] = "en-IN"
    conversation_memory["language_explicit"] = False
    conversation_memory["dialed_number"] = ""
    conversation_memory["browser_id"] = ""
    conversation_memory["fresh_start"] = False
    conversation_memory["returning"] = False
    conversation_memory["previous_turns"] = []
    conversation_memory["prior_calls"] = 0
    conversation_memory["unstored_topics"] = []
    conversation_memory["speech_language"] = "en-IN"
    conversation_memory["clause_pairs"] = []
    conversation_memory["reply_card"] = None


AMENITY_NOT_CONFIRMED = "The amenity details are not confirmed."

_AMENITY_FILLER = {
    "amenity", "amenities", "include", "includes", "including", "offer", "offers",
    "offering", "project", "projects", "there", "with", "have", "has", "for",
    "area", "areas", "child", "children", "resident", "residents", "available",
    "detail", "details", "confirmed", "latest", "information", "sobha", "home",
    "homes", "also", "along", "such", "well", "here", "specific", "tower",
    "layouts", "layout", "know", "like", "would",
}


def passage_supports_intent(intent, context):
    """An amenities answer needs an amenities passage. A location passage does not qualify."""
    if intent != "amenities":
        return True
    low = (context or "").lower()
    return any(word in low for word in INTENT_KEYWORDS["amenities"])


def _loose_word(word):
    word = (word or "").lower().replace("'", "")
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _is_project_word(word):
    for project in catalog.PROJECTS:
        blob = f"{project.get('spoken') or ''} {project.get('place') or ''}".lower()
        if re.search(rf"\b{re.escape(word)}\b", blob):
            return True
    return False


def _amenity_items(sentence):
    low = (sentence or "").lower().replace("'", "")
    items = []
    for part in re.split(r",|\band\b", low):
        words = []
        for word in re.findall(r"[a-z]{3,}", part):
            if word in _AMENITY_FILLER or word in STOPWORDS:
                continue
            word = _loose_word(word)
            if word in _AMENITY_FILLER or word in STOPWORDS or _is_project_word(word):
                continue
            words.append(word)
        if words:
            items.append(words)
    return items


def _card_price_numbers():
    numbers = []
    for project in _focused_projects():
        numbers.extend(re.findall(r"\d+(?:\.\d+)?", project.get("price_spoken") or ""))
    return numbers


def _unsupported_price_or_date(sentence, source):
    if re.search(r"not confirmed|not available|do not have|don't have", sentence or "", re.I):
        return False
    src = (source or "").lower()
    for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:crore|lakh)", sentence or "", re.I):
        number = match.group(1)
        if number not in src and number not in _card_price_numbers():
            return True
    found = re.search(r"\b(20\d{2}|rera|occupancy certificate)\b", sentence or "", re.I)
    return bool(found) and found.group(0).lower() not in src


def drop_unsupported_amenity_claims(answer, source):
    """Drop a facility, price, date, or approval the passage and the card do not contain."""
    src = re.sub(r"[^a-z0-9\s]", " ", (source or "").lower().replace("'", ""))
    kept = []
    for sentence in split_sentences(answer or ""):
        if re.search(r"not confirmed|not available|do not have|don't have", sentence, re.I):
            kept.append(sentence)
            continue
        items = _amenity_items(sentence)
        missing = any(any(word not in src for word in item) for item in items)
        if missing or _unsupported_price_or_date(sentence, source):
            continue
        kept.append(sentence)
    return " ".join(kept).strip()


def _amenity_facts_only(answer):
    """The brochure answer states the fact. The script asks the next question."""
    kept = [sentence for sentence in split_sentences(answer or "") if "?" not in sentence]
    return " ".join(kept).strip()


def _content_words(text):
    words = [_loose_word(word) for word in re.findall(r"[a-z]{3,}", (text or "").lower())]
    skip = STOPWORDS | _AMENITY_FILLER | {"else", "anything", "about"}
    return [word for word in words if word not in skip and not _is_project_word(word)]


def _repeats_last_amenity(answer):
    """The same amenity list as the line just spoken."""
    new = _content_words(_amenity_facts_only(answer))
    old = _content_words(conversation_memory.get("last_spoken_reply") or "")
    if len(new) < 4 or not old:
        return False
    shared = sum(1 for word in new if word in set(old))
    return shared / len(new) >= 0.75


def _other_project_amenity_line():
    """Name the project that was not in the amenity line just spoken."""
    last = (conversation_memory.get("last_spoken_reply") or "").lower()
    focus = [
        catalog.BY_ID[item]
        for item in (conversation_memory.get("active_project_ids") or [])
        if item in catalog.BY_ID
    ]
    named = [project for project in focus if project["spoken"].lower() in last]
    others = [project for project in focus if project not in named] or focus
    names = " and ".join(project["spoken"] for project in others)
    if not names:
        return AMENITY_NOT_CONFIRMED
    return f"The amenity details for {names} are not confirmed."


def _brochure_amenity_answer(user_text, brochure_context, top_score):
    """Speak an amenity fact from the passage, then let the script ask what is next."""
    if not passage_supports_intent("amenities", brochure_context):
        answer = AMENITY_NOT_CONFIRMED
    else:
        answer = generate_response(user_text, "amenities", brochure_context, top_score)
        answer = _amenity_facts_only(answer) or AMENITY_NOT_CONFIRMED
        if _repeats_last_amenity(answer):
            answer = _other_project_amenity_line()
    if "?" in answer:
        return answer
    return follow_on(answer)


def grounded_reply(user_text):
    """One spoken answer from the customer's words. Does not change the stage."""
    if is_script_acknowledgement(user_text):
        return _spoken_acknowledgement()
    card = reply_from_active_cards(user_text)
    if card:
        return card
    repeated = unclear_prompt(user_text)
    if repeated:
        return repeated
    note_customer_requirements(user_text)
    intent = turn_intent(user_text)
    conversation_memory["last_intent"] = intent
    if intent == "amenities" and _amenities_come_from_brochure():
        focus = [
            catalog.BY_ID[item]
            for item in (conversation_memory.get("active_project_ids") or [])
            if item in catalog.BY_ID
        ]
        if focus:
            _load_focus_brochures(focus)
    kind = _strict_fact_question(user_text)
    if kind and intent != "amenities":
        answer = _answer_strict_fact(user_text, kind)
        if repeats_previous_answer(answer):
            return _script_question_line()
        return answer
    brochure_context, top_score = retrieve_context(intent, turn_query(user_text))
    if intent == "amenities" and _amenities_come_from_brochure():
        return _brochure_amenity_answer(user_text, brochure_context, top_score)
    answer = generate_response(user_text, intent, brochure_context, top_score)
    if repeats_previous_answer(answer):
        return _script_question_line()
    return answer


def answer_in_place(user_text):
    """Speak that answer and keep listening on the current stage."""
    return Response(
        content=f"<Response>{gather_block(grounded_reply(user_text))}</Response>",
        media_type="application/xml",
    )


def answer_then_ask(user_text, question):
    """Answer an unmatched reply, then ask the open script question again."""
    if is_script_acknowledgement(user_text) and conversation_memory.get("stage") != "greeting":
        return response_for(move_on_line())
    answer = unmatched_model_answer(user_text)
    if not answer:
        return Response(content=qualification_twiml(question), media_type="application/xml")
    return Response(
        content=f"""
<Response>

{say_block(answer)}

<Pause length="1"/>

{gather_block(question)}

</Response>
""",
        media_type="application/xml",
    )


def _asks_how_the_number_was_obtained(text):
    low = (text or "").lower()
    return (
        re.search(r"\b(number|phone)\b", low) is not None
        and re.search(r"\b(how|where|who)\b", low) is not None
    )


def _mentions_how_the_number_was_obtained(sentence):
    low = (sentence or "").lower()
    return (
        re.search(r"\b(number|phone)\b", low) is not None
        and re.search(
            r"\b(obtained|selected|source|confirmed|get|got|gave|given)\b",
            low,
        )
        is not None
    )


def _script_owns(user_text):
    """A recognized catalog answer stays on the script."""
    if (
        is_positive(user_text)
        or is_clear_negative(user_text)
        or available_to_talk(user_text)
        or asks_to_call_later(user_text)
    ):
        return True
    if (
        catalog.part_of_city(user_text)
        or catalog.place_named(user_text)
        or catalog.project_named_in(user_text)
        or catalog.outside_project_named(user_text)
        or catalog.undecided(user_text)
        or catalog.wants_a_plot(user_text)
        or _names_west_bengaluru(user_text)
    ):
        return True
    if extract_configuration(user_text) or is_bare_configuration_word(user_text):
        return True
    if is_purpose_statement(user_text) or _skips_catalog_question(user_text):
        return True
    return catalog.budget_ceiling(user_text)[0] is not None


def _repeats_the_open_question(reply):
    last = (conversation_memory.get("last_agent_question") or "").strip()
    return bool(last) and isinstance(reply, str) and reply.strip() == last


def _catalog_or_model(user_text):
    """Use the catalog reply. A sentence the script does not own goes to the model."""
    saved = {
        key: conversation_memory.get(key)
        for key in (
            "customer_part",
            "customer_place",
            "customer_configuration",
            "customer_bedrooms",
            "customer_purpose",
        )
    }
    reply = catalog_reply(user_text)
    if (
        reply is None
        and conversation_memory.get("awaiting_suggestion")
        and not _script_owns(user_text)
    ):
        question = (conversation_memory.get("last_agent_question") or "").strip()
        return answer_then_ask(user_text, question or catalog.AREA_QUESTION)
    if _repeats_the_open_question(reply) and not _script_owns(user_text):
        conversation_memory.update(saved)
        question = conversation_memory.get("last_agent_question") or ""
        if "closer to" in question.lower():
            return route_known(question)
        return answer_then_ask(user_text, question)
    return route_known(reply)


def unmatched_model_answer(user_text):
    """One or two sentences for a reply the script does not handle."""
    if not SARVAM_API_KEY or not (user_text or "").strip():
        return ""
    selected = [
        catalog.BY_ID[item]["spoken"]
        for item in (conversation_memory.get("active_project_ids") or [])
        if item in catalog.BY_ID
    ]
    allowed = ", ".join(selected) if selected else "none yet"
    number_line = ""
    if _asks_how_the_number_was_obtained(user_text):
        number_line = (
            "They asked how this phone number was obtained. "
            "Say that detail is not available. Do not guess a source. "
        )
    system_prompt = (
        "You are on a phone call for Sobha Limited about residential projects in Bengaluru. "
        "Answer only the customer's latest point in one or two short spoken sentences. "
        "Do not ask a question. "
        "Do not name a price. "
        f"Do not name a project. Projects already selected: {allowed}. "
        f"{number_line}"
        "Reply with only the words you will speak."
    )
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"{_previous_call_block()}Customer said: {user_text}"},
        ],
        "temperature": 0.1,
        "max_tokens": 120,
    }
    try:
        from local_call.usage_note import tag_model
        tag_model("unmatched_model_answer")
        response = requests.post(
            SARVAM_URL,
            headers={
                "Authorization": f"Bearer {SARVAM_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
        raw = response.json()["choices"][0]["message"]["content"]
    except Exception:
        return ""
    return _limit_unmatched_answer(user_text, clean_response(raw) or "")


def _limit_unmatched_answer(user_text, text):
    selected = {
        catalog.BY_ID[item]["spoken"].lower()
        for item in (conversation_memory.get("active_project_ids") or [])
        if item in catalog.BY_ID
    }
    kept = []
    for sentence in split_sentences(text):
        low = sentence.lower()
        if "?" in sentence:
            continue
        if re.search(r"\b(crore|lakh|inr|rs\.?)\b|₹", low):
            continue
        if any(
            project["spoken"].lower() in low and project["spoken"].lower() not in selected
            for project in catalog.PROJECTS
        ):
            continue
        if re.search(
            r"\b(website|portal|database|campaign|google|facebook|broker)\b",
            low,
        ):
            continue
        if (
            not _asks_how_the_number_was_obtained(user_text)
            and _mentions_how_the_number_was_obtained(sentence)
        ):
            continue
        kept.append(sentence.strip())
    if _asks_how_the_number_was_obtained(user_text) and not any(
        re.search(r"not available|not confirmed|do not have|don't have", sentence, re.I)
        for sentence in kept
    ):
        kept.append("How this number was selected is not available.")
    return " ".join(kept[:2]).strip()


def answer_faq_and_prompt(user_text, nudge_visit=False):
    """Retrieve context and speak one grounded reply. Visit booking stays outside this text."""
    answer = grounded_reply(user_text)
    conversation_memory["faq_count"] += 1

    if nudge_visit:
        conversation_memory["awaiting_visit_decision"] = True
        return f"""
<Response>

{say_block(answer)}

<Pause length="1"/>

{gather_block(visit_schedule_question())}

</Response>
"""

    return f"<Response>{gather_block(answer)}</Response>"


def propose_slot_twiml():
    """Ask once whether to schedule a visit."""
    conversation_memory["visit_offered"] = True
    return f"""
<Response>

{gather_block(visit_schedule_question())}

</Response>
"""


def polite_exit_twiml(message):
    """Say message and hang up using Indian voice."""
    return f"""
<Response>
{say_block(message)}
<Hangup/>
</Response>
"""


def empty_speech_fallback(stage):
    """Reprompt when Twilio sends empty SpeechResult (noise / timeout)."""
    conversation_memory["empty_retry_count"] = conversation_memory.get("empty_retry_count", 0) + 1
    count = conversation_memory["empty_retry_count"]
    if count >= MAX_EMPTY_RETRIES:
        conversation_memory["stage"] = "closed"
        return Response(
            content=polite_exit_twiml(
                "I'm having a little trouble hearing you clearly. "
                "I'll arrange for our sales advisor to reach out on this number. "
                "Thank you for your time. Have a great day."
            ),
            media_type="application/xml",
        )
    sorry = "Sorry, I couldn't hear you clearly. "
    if stage == "greeting":
        prompt = sorry + (
            "Is this a good time to chat for just a minute about our projects in Bengaluru?"
        )
    elif stage == "qualify":
        if not conversation_memory.get("customer_configuration"):
            prompt = sorry + (
                CONFIGURATION_FOLLOWUP
                if conversation_memory.get("configuration_asked")
                else CONFIGURATION_QUESTION
            )
        else:
            prompt = sorry + "Could you please repeat that in a few simple words?"
    elif stage == "visit_day":
        prompt = sorry + (
            "Which day works best for your visit — today, tomorrow, weekend, or a weekday?"
        )
    elif stage == "visit_pick_slot":
        prompt = sorry + (
            f"Which slot would you prefer — {VISIT_SLOTS_SPOKEN}?"
        )
    elif stage == "propose_slot":
        prompt = sorry + visit_schedule_question()
    elif stage == "answer_faq" and conversation_memory.get("awaiting_visit_decision"):
        prompt = sorry + visit_schedule_question()
    else:
        prompt = sorry + (
            "Could you please repeat that in a few simple words?"
        )
    return Response(
        content=f"<Response>{gather_block(prompt)}</Response>",
        media_type="application/xml",
    )


# =====================================================
# BENGALURU PROJECT CATALOG
# =====================================================


_loaded_brochure_key = ("sobha-townpark",)


def _load_focus_brochures(projects):
    """Search only the brochure of the project or projects now in focus."""
    global pdf_text, brochure_chunks, brochure_vectors, _loaded_brochure_key
    key = tuple(project["id"] for project in projects)
    if key == _loaded_brochure_key:
        return
    chunks = []
    if key == ("sobha-townpark",):
        text = load_pdf_text(str(catalog.brochure_path(projects[0])))
        chunks = chunk_text(text)
    else:
        for project in projects:
            text = load_pdf_text(str(catalog.brochure_path(project)))
            chunks.extend(
                f"{project['spoken']}. {chunk}" for chunk in chunk_text(text)
            )
    pdf_text = "\n".join(chunks)
    brochure_chunks = chunks
    brochure_vectors = build_tfidf_vectors(chunks) if chunks else []
    _loaded_brochure_key = key


def _remember_projects(projects):
    conversation_memory["active_project_ids"] = [project["id"] for project in projects]
    conversation_memory["catalog_done"] = True
    conversation_memory["awaiting_suggestion"] = False
    conversation_memory["stage"] = "answer_faq"
    if len(projects) == 1:
        conversation_memory["customer_part"] = projects[0]["part"]
    _load_focus_brochures(projects)


def _skips_catalog_question(user_text):
    return (
        catalog.undecided(user_text)
        or has_not_finalized(user_text)
        or leaves_fact_open(user_text)
    )


NAME_QUESTION = "Thanks for taking the call. May I have your name, please?"
NAME_AGAIN = "Sorry, I didn't catch your name. May I have your name, please?"

_NAME_LEAD = re.compile(
    r"^(?:my name is|i am|i'm|im|this is|call me|it is|it's|its)\s+",
    re.I,
)
_NAME_YES = re.compile(
    r"^(?:" + "|".join(sorted(AGREEMENT_WORDS, key=len, reverse=True)) + r")\s+",
    re.I,
)
_NAME_FILLER = {
    "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "fine", "hello", "hi",
    "hey", "please", "thanks", "thank", "you", "name", "called",
}
_ORDINARY_NAME_WORDS = {
    "our", "the", "a", "an", "my", "your", "their", "this", "that",
    "it", "and", "of", "for", "to", "from", "with",
}


def _bare_yes(text):
    """Yes, with no name in the same reply."""
    cleaned = re.sub(r"[^a-z\s]", " ", (text or "").lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned in AGREEMENT_WORDS | WHOLE_REPLY_YES


def _declines_the_name(text):
    """The customer did not give a name. The next catalog question still follows."""
    if is_clear_negative(text) or is_bare_okay(text):
        return True
    return re.search(
        r"\b(rather not|prefer not|don'?t want to (?:say|share|give)|"
        r"do not want to (?:say|share|give)|no name|not share|won'?t share)\b",
        text or "",
        re.I,
    ) is not None


def _has_catalog_detail(text):
    """A place, project, configuration, purpose, or budget. This is not a person's name."""
    if catalog.part_of_city(text) or catalog.place_named(text):
        return True
    if catalog.project_named_in(text) or catalog.outside_project_named(text):
        return True
    if catalog.bedrooms_named(text) is not None or catalog.wants_a_plot(text):
        return True
    if catalog.budget_ceiling(text)[0] is not None or is_purpose_statement(text):
        return True
    return catalog.undecided(text)


def _split_glued_introduction(text):
    """'I'm Raksha' can arrive as the one word Amraksha. A short Am-name stays whole."""
    cleaned = re.sub(r"[^A-Za-z]", "", text or "")
    if " " in re.sub(r"[^A-Za-z']", " ", text or "").strip():
        return text
    match = re.fullmatch(r"[Aa]m([a-z]{6,})", cleaned)
    if not match:
        return text
    return f"I'm {match.group(1).capitalize()}"


def _customer_name_from(text):
    """One to three name words. A place or a project is left for the catalog."""
    raw = re.sub(r"[^A-Za-z'\s]", " ", text or "")
    raw = re.sub(r"\s+", " ", raw).strip()
    # "Yeah, I'm Prashant" starts with yeah, so the introduction is removed again after it.
    while True:
        stripped = _NAME_YES.sub("", raw).strip()
        stripped = _NAME_LEAD.sub("", stripped).strip()
        if stripped == raw:
            break
        raw = stripped
    placed = re.match(r"(.+?)\s+(?:from|in|at)\s+(.+)$", raw, re.I)
    if placed and _has_catalog_detail(placed.group(2)):
        raw = placed.group(1).strip()
    if not raw or _declines_the_name(raw) or _has_catalog_detail(raw):
        return ""
    if re.search(r"\bnot\b", raw, re.I):
        return ""
    words = [word for word in raw.split() if word.lower().strip("'") not in _NAME_FILLER]
    if not words or len(words) > 3:
        return ""
    if any(len(word.strip("'")) < 2 for word in words):
        return ""
    return " ".join(word.strip("'").capitalize() for word in words)


def _keep_opening_details(user_text):
    """Remember a place or project from the greeting yes. The name is asked before it is spoken."""
    conversation_memory["opening_text"] = (user_text or "").strip()
    conversation_memory["awaiting_name"] = True
    _absorb_catalog(user_text)


def _catalog_line_after_the_name(extra_text):
    """The catalog line for the greeting yes, plus any detail spoken instead of a name."""
    opening = (conversation_memory.get("opening_text") or "").strip()
    extra = (extra_text or "").strip()
    text = opening
    if extra and _has_catalog_detail(extra):
        text = f"{opening} {extra}".strip()
    reply = catalog_reply(text) if text else None
    if reply == "ADVISOR":
        return "ADVISOR"
    return reply or catalog.AREA_QUESTION


def _with_customer_name(line):
    name = (conversation_memory.get("customer_name") or "").strip()
    if not name:
        return line
    return f"Okay {name}. {line}".strip()


def _name_needs_another_ask(user_text, name):
    """The first reply did not give a clear name. A decline, a yes, or a catalog detail moves on."""
    if _declines_the_name(user_text) or _bare_yes(user_text) or _has_catalog_detail(user_text):
        return False
    words = (name or "").lower().split()
    ordinary = any(word in _ORDINARY_NAME_WORDS for word in words)
    return not name or name.lower() == "sobha" or ordinary


def _finish_name_turn(user_text):
    """Store a name once, then speak the catalog line that the greeting yes already earned."""
    heard = _split_glued_introduction(user_text)
    name = ""
    if not _declines_the_name(heard) and not _bare_yes(heard):
        name = _customer_name_from(heard)
    if _name_needs_another_ask(user_text, name) and not conversation_memory.get("name_reasked"):
        conversation_memory["name_reasked"] = True
        return Response(
            content=qualification_twiml(NAME_AGAIN),
            media_type="application/xml",
        )
    conversation_memory["awaiting_name"] = False
    if name:
        conversation_memory["customer_name"] = name
    reply = _catalog_line_after_the_name(user_text)
    if reply == "ADVISOR":
        return advisor_followup_twiml()
    return Response(
        content=qualification_twiml(_with_customer_name(reply)),
        media_type="application/xml",
    )


def _quiet_south(text):
    """A quiet South, heard as 'so', while the part of Bengaluru is being asked."""
    low = (text or "").lower()
    if re.search(r"\b(north|east|northern|eastern)\b", low):
        return False
    return (
        re.search(r"\bso\b", low) is not None
        and re.search(r"\b(considering|bengaluru|bangalore)\b", low) is not None
    )


def _absorb_catalog(user_text):
    last = (conversation_memory.get("last_agent_question") or "").lower()
    if _skips_catalog_question(user_text):
        if "part of bengaluru" in last or "which part" in last:
            conversation_memory["part_skipped"] = True
            return
        if "configuration" in last:
            conversation_memory["configuration_skipped"] = True
            return
        if "live in" in last or "investment" in last:
            conversation_memory["purpose_skipped"] = True
            return
        if "closer to" in last:
            conversation_memory["narrow_asked"] = True
            return
    part = catalog.part_of_city(user_text)
    if (
        not part
        and ("part of bengaluru" in last or "which part" in last)
        and _quiet_south(user_text)
    ):
        part = "South"
    if part:
        conversation_memory["customer_part"] = part
    place = catalog.place_named(user_text)
    if place:
        conversation_memory["customer_place"] = place
    beds = catalog.bedrooms_named(user_text)
    if beds is not None:
        shown = str(int(beds)) if beds == int(beds) else str(beds)
        conversation_memory["customer_configuration"] = f"{shown} BHK"
        conversation_memory["customer_bedrooms"] = beds
    if catalog.wants_a_plot(user_text):
        conversation_memory["wants_plot"] = True
    ceiling, strict = catalog.budget_ceiling(user_text)
    if ceiling is not None:
        conversation_memory["price_ceiling"] = ceiling
        conversation_memory["price_strict"] = strict
    if is_purpose_statement(user_text):
        note_purpose(user_text)


def _current_matches():
    return catalog.matching_projects(
        part=conversation_memory.get("customer_part"),
        bedrooms=conversation_memory.get("customer_bedrooms"),
        ceiling=conversation_memory.get("price_ceiling"),
        strict=bool(conversation_memory.get("price_strict")),
        place=conversation_memory.get("customer_place"),
        plots_only=bool(conversation_memory.get("wants_plot")),
    )


def _ask_configuration():
    if conversation_memory.get("customer_bedrooms") is not None:
        return False
    if conversation_memory.get("configuration_skipped") or conversation_memory.get("config_prompted"):
        return False
    if conversation_memory.get("wants_plot"):
        return False
    matches = _current_matches()
    if catalog.only_plots(matches):
        return False
    ceiling = conversation_memory.get("price_ceiling")
    if ceiling is not None and conversation_memory.get("price_strict") and ceiling <= 1:
        return False
    return True


def _next_catalog_question():
    if (
        not conversation_memory.get("customer_part")
        and not conversation_memory.get("part_skipped")
        and not conversation_memory.get("part_asked")
        and not conversation_memory.get("customer_place")
        and not conversation_memory.get("active_project_ids")
    ):
        conversation_memory["part_asked"] = True
        return catalog.AREA_QUESTION
    if _ask_configuration():
        conversation_memory["config_prompted"] = True
        return catalog.CONFIGURATION_QUESTION
    if (
        not conversation_memory.get("customer_purpose")
        and not conversation_memory.get("purpose_skipped")
        and not conversation_memory.get("purpose_prompted")
    ):
        conversation_memory["purpose_prompted"] = True
        return catalog.PURPOSE_QUESTION
    return None


def _part_answer_missing():
    """The part question was asked, and this reply did not answer it or skip it."""
    if conversation_memory.get("customer_part") or conversation_memory.get("part_skipped"):
        return False
    if conversation_memory.get("customer_place") or conversation_memory.get("active_project_ids"):
        return False
    if not conversation_memory.get("part_asked"):
        return False
    last = (conversation_memory.get("last_agent_question") or "").lower()
    return "part of bengaluru" in last or "which part" in last


def _pair_overview(projects):
    """Theme for each project, the shared place once, then one question."""
    chosen = list(projects)[:2]
    _remember_projects(chosen)
    conversation_memory["price_stated"] = True
    remember_covered("price")
    conversation_memory["pair_briefed"] = True
    conversation_memory["pair_overview_spoken"] = True
    remember_covered("location")
    shared = (
        len(chosen) == 2
        and chosen[0].get("place")
        and chosen[0]["place"] == chosen[1].get("place")
    )
    parts = [_theme_sentence(project, include_place=not shared) for project in chosen]
    if shared:
        parts.append(catalog.location_line(chosen))
    if not _configuration_already_chosen():
        remember_covered("home")
        parts.extend(_home_line(project, include_size=True) for project in chosen)
    conversation_memory["open_project_asked"] = True
    parts.append(_open_project_question())
    return " ".join(part for part in parts if part)


def _pair_brief(projects):
    """The both-project introduction. A later continue uses the same brief."""
    return _pair_overview(projects)


def _unsure_before_the_brief(user_text):
    """They do not know what to ask, and the themes have not been spoken."""
    if asks_about_an_amenity(user_text):
        return False
    if len(conversation_memory.get("active_project_ids") or []) < 2:
        return False
    if conversation_memory.get("pair_overview_spoken"):
        return False
    return is_unsure(user_text)


def _repeat_unanswered_purpose(user_text):
    """A short unrecognized reply does not skip the purpose question."""
    last = (conversation_memory.get("last_agent_question") or "").lower()
    if "live in" not in last and "investment" not in last:
        return None
    if is_purpose_statement(user_text) or _skips_catalog_question(user_text):
        return None
    if (
        catalog.place_named(user_text)
        or catalog.project_named_in(user_text)
        or catalog.part_of_city(user_text)
        or catalog.budget_ceiling(user_text)[0] is not None
    ):
        return None
    if not unclear_prompt(user_text):
        return None
    return f"Sorry, I didn't catch that. {catalog.PURPOSE_QUESTION}"


def _wants_to_continue(text):
    return re.search(r"\b(continue|go ahead|carry on)\b", text or "", re.I) is not None


def _continue_after_pair(user_text):
    """A continue after both projects are chosen stays on their cards."""
    if len(conversation_memory.get("active_project_ids") or []) < 2:
        return None
    if not _wants_to_continue(user_text):
        return None
    focus = _focused_projects()
    if not conversation_memory.get("pair_briefed"):
        return _pair_brief(focus)
    if "home" not in (conversation_memory.get("covered_topics") or []):
        remember_covered("home")
        return f"{answer_from_kb('floorplan')} {_open_project_question()}"
    return _open_project_question()


def _asks_for_a_price(text):
    return re.search(r"\b(price|cost|how much)\b", text or "", re.I) is not None


def _price_for_named_home(user_text):
    """The project starting price. A named bedroom count has no separate stored price."""
    body = price_statement()
    beds = catalog.bedrooms_named(user_text)
    if beds is None:
        return body
    shown = str(int(beds)) if beds == int(beds) else str(beds)
    return f"{body} Our sales advisor can share the price for a {shown} bedroom home."


def _remember_card(label, body):
    if body:
        conversation_memory["reply_card"] = label
    return body


def reply_from_active_cards(user_text):
    """Location, size, price, and amenities come from the projects in focus."""
    if unstored_detail_named(user_text):
        _keep_unstored_topic(user_text)
        return unstored_detail_line()
    ids = conversation_memory.get("active_project_ids") or []
    if not ids:
        return None
    focus = _focused_projects()
    if len(focus) == 1 and focus[0]["id"] == "sobha-townpark":
        return None
    if _strict_fact_question(user_text):
        return None
    if _asks_for_a_price(user_text):
        return _remember_card("price", _price_for_named_home(user_text))
    intent = detect_intent(user_text)
    if intent not in ("location", "floorplan", "pricing", "amenities"):
        return None
    if intent == "amenities":
        return None
    if not is_new_faq_question(user_text) and intent == "general":
        return None
    if intent == "pricing":
        body = price_statement()
        label = "price"
    elif intent == "location":
        body = _location_reply(user_text)
        label = "location"
    else:
        body = answer_from_kb("floorplan")
        label = "size"
        remember_covered("home")
    if not body:
        return None
    if len(focus) > 1 and "?" not in body:
        return _remember_card(label, f"{body} What would you like to know about them?")
    return _remember_card(label, body)


def unclear_prompt(user_text):
    """An unrecognized short reply is repeated, not sent to the model."""
    text = (user_text or "").strip()
    if not text:
        return None
    if is_positive(text) or is_clear_negative(text) or available_to_talk(text):
        return None
    if is_purpose_statement(text) or extract_configuration(text) or is_bare_configuration_word(text):
        return None
    if catalog.part_of_city(text) or catalog.place_named(text) or catalog.project_named_in(text):
        return None
    if catalog.outside_project_named(text) or catalog.undecided(text) or catalog.wants_a_plot(text):
        return None
    if catalog.budget_ceiling(text)[0] is not None:
        return None
    if re.search(r"\b(one minute|just a minute|hold on)\b", text, re.I):
        return None
    if re.search(r"\b(both|continue|go ahead|carry on)\b", text, re.I):
        return None
    if is_new_faq_question(text) or is_direct_project_question(text):
        return None
    if wants_site_visit(text) or asks_about_the_visit(text) or needs_time(text):
        return None
    if unmatched_reply_kind(text) or asks_to_call_later(text):
        return None
    words = re.findall(r"[a-z]+", text.lower())
    if len(words) > 3:
        return None
    return "Sorry, I didn't catch that. Could you please repeat that?"


def _apartment_shortlist(matches):
    """A skipped configuration is not a request for a plot or a row house."""
    if (
        conversation_memory.get("configuration_skipped")
        and not conversation_memory.get("wants_plot")
        and conversation_memory.get("customer_bedrooms") is None
    ):
        apartments = [project for project in matches if project["home_type"] == "apartment"]
        if apartments:
            return apartments
    return matches


def _budget_limit(ceiling, strict):
    """Spoken ceiling. 'Below' is used only when the customer set a strict limit."""
    if ceiling < 1:
        amount = f"{int(round(ceiling * 100))} lakh"
    elif ceiling == int(ceiling):
        amount = f"{int(ceiling)} crore"
    else:
        amount = f"{ceiling:g} crore"
    if strict:
        return f"below {amount}"
    return f"within {amount}"


def _stated_bedrooms():
    """A bedroom count the customer named. A skipped configuration adds nothing."""
    if conversation_memory.get("configuration_skipped"):
        return None
    return conversation_memory.get("customer_bedrooms")


def _just_answered_purpose(user_text):
    """This turn answered the purpose question. The purpose was not stored yet."""
    if conversation_memory.get("customer_purpose") or conversation_memory.get("purpose_skipped"):
        return False
    last = (conversation_memory.get("last_agent_question") or "").lower()
    if "live in" not in last and "investment" not in last:
        return False
    return is_purpose_statement(user_text)


def _purpose_acknowledgement():
    """The same lead reply_for_purpose speaks, without a price or a stage change."""
    if conversation_memory.get("customer_purpose") == "live":
        return "Got it. You're looking at this for your own use."
    if conversation_memory.get("customer_purpose") == "investment":
        return "Got it. You're looking at this as an investment."
    return ""


def _with_purpose_lead(reply, answering):
    if not answering or not isinstance(reply, str) or reply == "ADVISOR":
        return reply
    lead = _purpose_acknowledgement()
    if not lead:
        return reply
    return f"{lead} {reply}"


def _suggest_catalog():
    matches = _current_matches()
    ceiling = conversation_memory.get("price_ceiling")
    strict = bool(conversation_memory.get("price_strict"))
    gave_part = bool(
        conversation_memory.get("customer_part") or conversation_memory.get("customer_place")
    )
    if not matches and ceiling is not None and conversation_memory.get("customer_place"):
        conversation_memory["customer_place"] = None
        matches = _current_matches()
    if not matches and ceiling is not None:
        nearest = catalog.nearest_project(ceiling)
        if not nearest:
            return "ADVISOR"
        conversation_memory["pending_project_ids"] = [nearest["id"]]
        conversation_memory["awaiting_suggestion"] = True
        part = conversation_memory.get("customer_part")
        if part:
            return (
                f"There is no {part} Bengaluru project {_budget_limit(ceiling, strict)}. "
                f"{nearest['spoken']} in {nearest['part']} Bengaluru starts from "
                f"{nearest['price_spoken']}. Shall I tell you about that?"
            )
        return (
            f"Nothing stored starts in that range. {nearest['spoken']} starts from "
            f"{nearest['price_spoken']}. Our sales advisor can look further. "
            "Shall I tell you about that?"
        )
    listed = _apartment_shortlist(matches)
    if (
        len(listed) > 2
        and gave_part
        and not conversation_memory.get("narrow_asked")
        and not conversation_memory.get("customer_place")
    ):
        conversation_memory["narrow_asked"] = True
        conversation_memory["pending_project_ids"] = [project["id"] for project in listed]
        return catalog.suggestion(listed, bedrooms=_stated_bedrooms())
    closest = len(matches) > 2
    shown = matches
    if closest:
        shown = sorted(
            (project for project in matches if project["price_crore"] is not None),
            key=lambda project: (project["price_crore"], project["spoken"]),
        )[:2]
    if not shown:
        return "ADVISOR"
    conversation_memory["pending_project_ids"] = [project["id"] for project in shown]
    conversation_memory["awaiting_suggestion"] = True
    return catalog.suggestion(
        matches,
        ceiling=ceiling,
        strict=strict,
        closest=closest,
        bedrooms=_stated_bedrooms(),
    )


SPOKEN_LANGUAGES = ("hi-IN", "kn-IN", "ta-IN", "te-IN", "ml-IN")
_NAMED_LANGUAGES = (
    ("english", "en-IN"),
    ("hindi", "hi-IN"),
    ("kannada", "kn-IN"),
    ("tamil", "ta-IN"),
    ("telugu", "te-IN"),
    ("malayalam", "ml-IN"),
)


def _asks_to_change_language(text):
    """A request for a language other than the one the call is using."""
    return re.search(
        r"\b(hindi|kannada|tamil|telugu|malayalam|english)\b|\bspeak in\b",
        text or "",
        re.I,
    ) is not None


def _requested_language(text):
    """A language named in the customer's words. English is checked first."""
    low = text or ""
    for name, code in _NAMED_LANGUAGES:
        if re.search(rf"\b{name}\b", low, re.I):
            return code
    return None


def note_requested_language(text):
    """An explicit language request switches the call, including back to English."""
    code = _requested_language(text)
    if code:
        conversation_memory["customer_language"] = code
        conversation_memory["language_explicit"] = True
    return code


def _full_english_sentence(text):
    """A real sentence. A short fragment such as '3 BHK' is not one."""
    return len(re.findall(r"[A-Za-z]+", text or "")) >= 4


def _only_a_catalog_place(text):
    """A place name by itself. It does not choose the language."""
    raw = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    raw = re.sub(r"\s+", " ", raw).strip()
    places = catalog.places_mentioned(text)
    if not raw or len(places) != 1:
        return False
    remaining = re.sub(rf"\b{re.escape(places[0].lower())}\b", " ", raw)
    return re.sub(r"\s+", " ", remaining).strip() == ""


def note_detected_language(code, text=""):
    """Leave English on a detection. A full English sentence can return from one."""
    if conversation_memory.get("language_explicit"):
        return
    if text and (
        _only_a_catalog_place(text)
        or not _full_english_sentence(text)
        or catalog.bedrooms_named(text) is not None
    ):
        return
    if customer_language() == "en-IN" and code in SPOKEN_LANGUAGES:
        conversation_memory["customer_language"] = code
        return
    if (
        code == "en-IN"
        and customer_language() in SPOKEN_LANGUAGES
        and _full_english_sentence(text)
    ):
        conversation_memory["customer_language"] = "en-IN"


def customer_language():
    return conversation_memory.get("customer_language") or "en-IN"


def stt_language_code():
    """Send a language the customer named. A detection leaves the next clip open."""
    if not conversation_memory.get("language_explicit"):
        return "unknown"
    code = customer_language()
    named = {name: language for name, language in _NAMED_LANGUAGES}
    code = named.get(str(code).strip().lower(), code)
    if code not in {"en-IN", *SPOKEN_LANGUAGES}:
        return "unknown"
    return code


def _heard_the_offer(text):
    """They are saying the offer was already spoken."""
    return re.search(
        r"\b(already told|already said|already asked|you already|repeating)\b",
        text or "",
        re.I,
    ) is not None


def _accepts_the_offer(user_text):
    """A yes to the one project just offered, including 'interested to know about it'."""
    if re.search(r"\bvisit\b", user_text or "", re.I):
        return False
    if is_clear_negative(user_text):
        return False
    if is_positive(user_text) or re.search(r"\byes\b", user_text or "", re.I):
        return True
    low = (user_text or "").lower()
    if re.search(r"\bthat(?:'s| is) what i asked\b", low):
        return True
    if re.search(
        r"\b(?:let me know|tell me|interested to know|know) about (?:that|it|this|the project)\b"
        r"|\byou can let me know\b",
        low,
    ):
        return True
    if is_direct_project_question(user_text):
        return False
    return re.search(r"\b(?:sounds good|go ahead|that works)\b", low) is not None


def _remember_place_line(line):
    conversation_memory["location_detail_spoken"] = True
    conversation_memory["last_location_line"] = line
    remember_covered("location")


def _configuration_already_chosen():
    return conversation_memory.get("customer_bedrooms") is not None or bool(
        conversation_memory.get("customer_configuration")
    )


def _project_where(project):
    area = catalog.spoken_area(project)
    low = area.lower()
    if low.startswith("near "):
        return f"near {area[5:]}"
    if low.startswith("off "):
        return f"off {area[4:]}"
    return f"at {area}"


def _theme_sentence(project, include_place=True):
    """The stored theme, with the place when this project stands alone."""
    theme = (project.get("theme") or "").strip().rstrip(".")
    where = _project_where(project)
    if theme:
        article = "an" if theme[:1].lower() in "aeiou" else "a"
        if include_place:
            return f"{project['spoken']} is {article} {theme} project {where}."
        return f"{project['spoken']} is {article} {theme} project."
    if include_place:
        return f"{project['spoken']} is {where}."
    return project["spoken"]


def _opened_project(project):
    """Theme and place. Configuration is added only when it has not been chosen."""
    _remember_projects([project])
    conversation_memory["price_stated"] = True
    remember_covered("price")
    _remember_place_line(catalog.place_sentence(project))
    spoken = _theme_sentence(project, include_place=True)
    if not _configuration_already_chosen():
        spoken = f"{spoken} {_home_line(project, include_size=True)}"
    conversation_memory["open_project_asked"] = True
    return f"{spoken} {_open_project_question()}"


def _asks_for_a_finer_place(user_text):
    return re.search(
        r"\b(where in|exact location|where exactly|exactly where)\b",
        user_text or "",
        re.I,
    ) is not None


def _location_reply(user_text):
    """Speak the stored place once. A finer question after that goes to the advisor."""
    focus = _focused_projects()
    line = catalog.location_line(focus, name_projects=True)
    previous = (conversation_memory.get("last_location_line") or "").lower()
    area = catalog.spoken_area(focus[0]).lower() if len(focus) == 1 else ""
    finer = (
        conversation_memory.get("location_detail_spoken")
        and _asks_for_a_finer_place(user_text)
        and previous
    )
    if finer and len(focus) == 1 and area and area in previous:
        return "Our sales advisor can share the exact location."
    if finer and len(focus) >= 2 and all(
        catalog.spoken_area(project).lower() in previous or project["place"].lower() in previous
        for project in focus[:2]
    ):
        return "Our sales advisor can share the exact location."
    _remember_place_line(line)
    return line


def _wants_project_details(user_text):
    if _wants_to_continue(user_text):
        return True
    return re.search(
        r"\b(other details|more details|more about|tell me more|any other|about the project)\b",
        user_text or "",
        re.I,
    ) is not None


def _more_about_locked(user_text):
    """Continue or other details stay on the locked card, without a new bedroom question."""
    if not conversation_memory.get("active_project_ids"):
        return None
    if not _wants_project_details(user_text):
        return None
    if detect_intent(user_text) in ("location", "pricing", "amenities"):
        return None
    focus = _focused_projects()
    lines = [_home_line(project, include_size=True) for project in focus]
    remember_covered("home")
    if len(focus) == 1:
        conversation_memory["open_project_asked"] = True
        return f"{' '.join(lines)} {OPEN_PROJECT_QUESTION}"
    return f"{' '.join(lines)} What would you like to know about them?"


def _offered_bhk_options(user_text):
    """A yes to the 3 BHK options just offered speaks the stored Townpark ranges."""
    last = (conversation_memory.get("last_agent_question") or "").lower()
    if "bhk" not in last or not re.search(r"\b(option|options|size|sizes)\b", last):
        return None
    low = (user_text or "").lower()
    agreed = re.search(r"\bthat(?:'s| is) what i asked\b", low) or _accepts_the_offer(user_text)
    if not agreed:
        return None
    focus = _focused_projects()
    if len(focus) == 1 and focus[0]["id"] == "sobha-townpark":
        config = conversation_memory.get("customer_configuration") or "3 BHK"
        size = UNIT_SIZES.get(config)
        if size:
            remember_covered("home")
            return f"{size} What would you like to know about it?"
    return _more_about_locked("other details") or _home_line(focus[0], include_size=True)


def _offered_now():
    """The project on offer, or the project already being discussed."""
    ids = conversation_memory.get("active_project_ids") or conversation_memory.get("pending_project_ids") or []
    return [catalog.BY_ID[item] for item in ids if item in catalog.BY_ID]


def _project_has_bedrooms(project, bedrooms):
    wanted = float(bedrooms)
    return any(abs(float(item) - wanted) < 0.01 for item in (project.get("bedrooms") or ()))


def _changed_choice(user_text):
    """A named place, part, or configuration replaces the current offer."""
    offered = _offered_now()
    if not offered:
        return None
    place = catalog.accepted_place(user_text)
    part = catalog.accepted_part(user_text)
    beds = catalog.accepted_bedrooms(user_text)
    offer_places = {project.get("place") for project in offered if project.get("place")}
    place_changes = bool(place) and place not in offer_places
    part_changes = bool(part) and part != conversation_memory.get("customer_part")
    bed_changes = (
        beds is not None
        and beds != conversation_memory.get("customer_bedrooms")
        and not all(_project_has_bedrooms(project, beds) for project in offered)
    )
    if not (place_changes or part_changes or bed_changes):
        return None
    if part_changes:
        conversation_memory["customer_part"] = part
        conversation_memory["customer_place"] = None
    if place_changes:
        conversation_memory["customer_place"] = place
    if bed_changes:
        shown = str(int(beds)) if beds == int(beds) else str(beds)
        conversation_memory["customer_bedrooms"] = beds
        conversation_memory["customer_configuration"] = f"{shown} BHK"
    matches = _current_matches()
    if not matches and conversation_memory.get("customer_place"):
        conversation_memory["customer_place"] = None
        matches = _current_matches()
    if not matches:
        matches = catalog.matching_projects(
            part=conversation_memory.get("customer_part"),
            plots_only=bool(conversation_memory.get("wants_plot")),
        )
    if not matches:
        return "ADVISOR"
    conversation_memory["active_project_ids"] = []
    conversation_memory["catalog_done"] = False
    conversation_memory["price_stated"] = False
    conversation_memory["location_detail_spoken"] = False
    conversation_memory["last_location_line"] = ""
    conversation_memory["pending_project_ids"] = [project["id"] for project in matches]
    conversation_memory["awaiting_suggestion"] = True
    conversation_memory["stage"] = "qualify"
    return catalog.suggestion(matches, bedrooms=_stated_bedrooms())


def _asks_where(text):
    return detect_intent(text) == "location" or re.search(
        r"\b(where|location|located)\b",
        text or "",
        re.I,
    ) is not None


def _asks_about_other_projects(text):
    """The customer asked whether any other stored project matches."""
    return re.search(
        r"\b(other projects?|another projects?|only one|only this)\b",
        text or "",
        re.I,
    ) is not None


def _reply_for_other_projects(offered):
    """Name the other matches. An empty list says the offer is the only one."""
    offered = [project for project in (offered or []) if project]
    offered_ids = {project["id"] for project in offered}
    others = [
        project for project in _current_matches()
        if project["id"] not in offered_ids
    ]
    if not others:
        if len(offered) == 1:
            name = offered[0]["spoken"]
            if conversation_memory.get("catalog_done"):
                return f"Yes, {name} is the only one that matches. {OPEN_PROJECT_QUESTION}"
            return (
                f"Yes, {name} is the only one that matches. "
                "Would you be interested to know about the project?"
            )
        if len(offered) >= 2:
            return (
                f"Yes, {offered[0]['spoken']} and {offered[1]['spoken']} "
                "are the ones that match."
            )
        return "Yes, that is the only one that matches."
    if len(offered) == 1:
        lead = f"No, {offered[0]['spoken']} is not the only one."
    else:
        lead = "No, these are not the only ones."
    closest = len(others) > 2
    shown = others
    if closest:
        shown = sorted(
            (project for project in others if project["price_crore"] is not None),
            key=lambda project: (project["price_crore"], project["spoken"]),
        )[:2]
    conversation_memory["pending_project_ids"] = [project["id"] for project in shown]
    conversation_memory["awaiting_suggestion"] = True
    conversation_memory["active_project_ids"] = []
    conversation_memory["catalog_done"] = False
    conversation_memory["stage"] = "qualify"
    return f"{lead} {catalog.suggestion(others, closest=closest, bedrooms=_stated_bedrooms())}"


def _offered_pair(user_text, pending, named):
    """Both offered projects, when they say both, the projects, or name both."""
    if len(pending) < 2:
        return None
    pending_ids = {project["id"] for project in pending}
    named_here = [project for project in named if project["id"] in pending_ids]
    if len(named_here) >= 2:
        return named_here[:2]
    if re.search(r"\b(both|projects|them)\b", user_text or "", re.I):
        return pending[:2]
    return None


def _places_for_offer(chosen):
    """Lock the offered projects and speak one place each."""
    _remember_projects(chosen)
    conversation_memory["price_stated"] = True
    remember_covered("price")
    line = _location_reply("where are they")
    if len(chosen) > 1:
        return f"{line} What would you like to know about them?"
    return f"{line} What would you like to know about it?"


def _asks_for_a_cheaper_option(text):
    """A price objection with no rupee amount. A stated budget stays on the ceiling."""
    if catalog.budget_ceiling(text)[0] is not None:
        return False
    return re.search(
        r"\b(costly|cheaper|expensive|too much|over budget|other options?)\b",
        text or "",
        re.I,
    ) is not None


def _suggest_cheaper_than(pending):
    """Offer the other stored matches below the project just named."""
    priced = [project for project in pending if project.get("price_crore") is not None]
    if not priced:
        return None
    offered = max(priced, key=lambda project: project["price_crore"])
    conversation_memory["price_ceiling"] = offered["price_crore"]
    conversation_memory["price_strict"] = True
    conversation_memory["customer_place"] = None
    conversation_memory["active_project_ids"] = []
    conversation_memory["catalog_done"] = False
    conversation_memory["awaiting_suggestion"] = False
    conversation_memory["narrow_asked"] = True
    return _suggest_catalog()


def _answer_suggestion(user_text):
    named = catalog.project_named_in(user_text)
    if catalog.outside_project_named(user_text) and not named:
        return "ADVISOR"
    changed = _changed_choice(user_text)
    if changed:
        return changed
    if is_clear_negative(user_text):
        return "ADVISOR"
    if finished_this_topic(user_text):
        return "ADVISOR"
    pending = [
        catalog.BY_ID[item]
        for item in (conversation_memory.get("pending_project_ids") or [])
        if item in catalog.BY_ID
    ]
    if _asks_about_other_projects(user_text):
        return _reply_for_other_projects(pending)
    if _asks_where(user_text) and pending:
        pair = _offered_pair(user_text, pending, named)
        if pair:
            return _places_for_offer(pair)
        if len(named) == 1:
            return _places_for_offer(named)
        if len(pending) == 1:
            return _places_for_offer(pending)
    if re.search(r"\bboth\b", user_text or "", re.I) and len(pending) == 2:
        return _pair_brief(pending)
    if len(named) == 1:
        return _opened_project(named[0])
    if _asks_for_a_cheaper_option(user_text) and pending:
        cheaper = _suggest_cheaper_than(pending)
        if cheaper:
            return cheaper
    if _accepts_the_offer(user_text) and len(pending) == 1:
        if re.search(r"\b(other details|more details|already told|already said)\b", user_text or "", re.I):
            project = pending[0]
            _remember_projects([project])
            conversation_memory["price_stated"] = True
            remember_covered("price")
            return f"{_home_line(project, include_size=True)} What would you like to know about it?"
        return _opened_project(pending[0])
    if len(pending) == 1 and (
        _heard_the_offer(user_text) or _asks_to_change_language(user_text)
    ):
        opened = _opened_project(pending[0])
        if _asks_to_change_language(user_text) and not _requested_language(user_text):
            return f"I can continue in English. {opened}"
        return opened
    place = catalog.place_named(user_text)
    if place:
        conversation_memory["customer_place"] = place
        conversation_memory["awaiting_suggestion"] = False
        return _suggest_catalog()
    if catalog.undecided(user_text):
        conversation_memory["awaiting_suggestion"] = False
        conversation_memory["narrow_asked"] = True
        return _suggest_catalog()
    if _script_owns(user_text):
        _absorb_catalog(user_text)
        conversation_memory["awaiting_suggestion"] = False
        return _suggest_catalog()
    return None


def _offered_places():
    """Places named in the location question just asked."""
    last = conversation_memory.get("last_agent_question") or ""
    if "closer to" not in last.lower():
        return []
    return catalog.places_mentioned(last)


def catalog_reply(user_text):
    """Optional area, configuration, and purpose, then the closest stored projects."""
    if not conversation_memory.get("catalog_flow"):
        return None
    if re.search(r"\b(one minute|just a minute|hold on)\b", user_text or "", re.I):
        return None
    if (
        not conversation_memory.get("awaiting_suggestion")
        and not conversation_memory.get("catalog_done")
    ):
        repeated = _repeat_unanswered_purpose(user_text)
        if repeated:
            return repeated
    if conversation_memory.get("awaiting_suggestion"):
        return _answer_suggestion(user_text)
    if conversation_memory.get("catalog_done"):
        if _unsure_before_the_brief(user_text):
            return _pair_overview(_focused_projects())
        switched = _changed_choice(user_text)
        if switched:
            return switched
        offered = _offered_bhk_options(user_text)
        if offered:
            return offered
        continued = _continue_after_pair(user_text)
        if continued:
            return continued
        if _asks_about_other_projects(user_text):
            return _reply_for_other_projects(_focused_projects())
        details = _more_about_locked(user_text)
        if details:
            return details
        return None
    if wants_site_visit(user_text) and not conversation_memory.get("active_project_ids"):
        pending = [
            catalog.BY_ID[item]["spoken"]
            for item in (conversation_memory.get("pending_project_ids") or [])
            if item in catalog.BY_ID
        ]
        if pending:
            return "Which project should the visit be for, " + " or ".join(pending) + "?"
        question = _next_catalog_question()
        if question:
            return "I can arrange a visit once we choose a project. " + question
        return _suggest_catalog()
    named = catalog.project_named_in(user_text)
    offered = _offered_places()
    if offered:
        allowed = {place.lower() for place in offered}
        named = [
            project
            for project in named
            if (project.get("place") or "").lower() in allowed
        ]
    if catalog.outside_project_named(user_text) and not named:
        return "ADVISOR"
    answering_purpose = _just_answered_purpose(user_text)

    def spoken(reply):
        return _with_purpose_lead(reply, answering_purpose)

    if _names_west_bengaluru(user_text):
        part = catalog.part_of_city(user_text)
        if part:
            conversation_memory["customer_part"] = part
            question = _next_catalog_question()
            if question:
                return f"There is no West Bengaluru project. For {part} Bengaluru, {question}"
        return f"There is no West Bengaluru project. {catalog.AREA_QUESTION}"

    _absorb_catalog(user_text)
    if (
        offered
        and not catalog.place_named(user_text)
        and not named
        and not _skips_catalog_question(user_text)
    ):
        return conversation_memory.get("last_agent_question")
    if len(named) == 1:
        _remember_projects(named)
        line = f"Alright, I'll stay with {named[0]['spoken']}."
        if not conversation_memory.get("customer_purpose") and not conversation_memory.get("purpose_skipped"):
            conversation_memory["catalog_done"] = False
            conversation_memory["purpose_prompted"] = True
            return spoken(f"{line} {catalog.PURPOSE_QUESTION}")
        if not conversation_memory.get("price_stated"):
            return spoken(f"{line} {price_statement()}")
        return spoken(line)
    if _part_answer_missing():
        return spoken(catalog.AREA_QUESTION)
    if conversation_memory.get("active_project_ids") and conversation_memory.get("purpose_prompted"):
        conversation_memory["catalog_done"] = True
        return None
    ceiling = conversation_memory.get("price_ceiling")
    if ceiling is not None and conversation_memory.get("price_strict") and ceiling <= 1:
        return spoken(_suggest_catalog())
    question = _next_catalog_question()
    if question:
        return spoken(question)
    return spoken(_suggest_catalog())


def budget_suggestion(user_text):
    """A budget below a stored price suggests the projects that fit, including a plot."""
    ceiling, strict = catalog.budget_ceiling(user_text)
    if ceiling is None:
        focus = _focused_projects()
        ceiling = focus[0]["price_crore"] or 1.65
        strict = True
    conversation_memory["catalog_flow"] = True
    conversation_memory["price_ceiling"] = ceiling
    conversation_memory["price_strict"] = strict
    conversation_memory["part_skipped"] = True
    conversation_memory["config_prompted"] = True
    conversation_memory["purpose_skipped"] = True
    return _suggest_catalog()


VISIT_WHEN_QUESTION = "What date and time would suit you for the visit?"


def ask_for_the_visit_time():
    """A clear yes hears one date-and-time question before the project close."""
    conversation_memory["stage"] = "visit_when"
    return Response(
        content=qualification_twiml(VISIT_WHEN_QUESTION),
        media_type="application/xml",
    )


def _store_visit_when(user_text):
    """Keep the named day and time. A reply with neither stays on the card as the day."""
    day = _visit_day_label(user_text)
    clock = chosen_time(user_text)
    if day:
        conversation_memory["visit_day"] = day
    if clock:
        conversation_memory["selected_slot"] = clock
    if not day and not clock:
        kept = re.sub(r"\s+", " ", (user_text or "").strip())
        if kept:
            conversation_memory["visit_day"] = kept


def visit_close_line():
    """Name the chosen project when a visit is accepted. Do not ask for a day."""
    ids = conversation_memory.get("active_project_ids") or []
    projects = [catalog.BY_ID[item] for item in ids if item in catalog.BY_ID]
    if not projects:
        return ADVISOR_CLOSE
    if len(projects) == 1:
        return (
            "I will have our sales advisor get in touch with you about a visit to "
            f"{projects[0]['spoken']}. Have a good day."
        )
    return (
        "I will have our sales advisor get in touch with you about a visit to "
        f"{projects[0]['spoken']} and {projects[1]['spoken']}. Have a good day."
    )


def share_close_line():
    ids = conversation_memory.get("active_project_ids") or []
    projects = [catalog.BY_ID[item] for item in ids if item in catalog.BY_ID]
    if len(projects) == 1:
        return f"I will arrange to share the details of {projects[0]['spoken']} with you. Have a good day."
    if len(projects) >= 2:
        return (
            "I will arrange to share the details of "
            f"{projects[0]['spoken']} and {projects[1]['spoken']} with you. Have a good day."
        )
    return SHARE_CLOSE


# =====================================================
# START CALL
# =====================================================

FIRST_GREETING = (
    "Hi, this is Sobha Limited calling. I'm getting in touch about our residential projects in Bengaluru. "
    "Is now a good time for a quick call?"
)


def _projects_from(field):
    return [
        catalog.BY_ID[item]
        for item in (conversation_memory.get(field) or [])
        if item in catalog.BY_ID
    ]


def _known_projects():
    return _projects_from("active_project_ids") or _projects_from("pending_project_ids")


def _known_project_phrase():
    projects = _known_projects()
    if not projects:
        return ""
    if len(projects) == 1:
        return projects[0]["spoken"]
    return f"{projects[0]['spoken']} and {projects[1]['spoken']}"


def _visit_is_arranged():
    """A clear yes with both a day and a time. That customer is finished."""
    return (
        conversation_memory.get("visit_outcome") == "Clear yes"
        and bool((conversation_memory.get("visit_day") or "").strip())
        and bool((conversation_memory.get("selected_slot") or "").strip())
    )


def _noted_when():
    day = (conversation_memory.get("visit_day") or "").strip()
    slot = (conversation_memory.get("selected_slot") or "").strip()
    if day and slot:
        return f" for {day} at {slot}"
    if day:
        return f" for {day}"
    if slot:
        return f" at {slot}"
    return ""


def _apply_customer_card(card):
    """Copy stored preferences. The stage and the waiting flags stay on this call."""
    preferences = (card or {}).get("preferences") or {}
    for field in (
        "customer_name",
        "customer_language",
        "language_explicit",
        "customer_part",
        "customer_place",
        "customer_purpose",
        "customer_bedrooms",
        "customer_configuration",
        "wants_plot",
        "price_ceiling",
        "price_strict",
        "active_project_ids",
        "pending_project_ids",
        "visit_outcome",
        "visit_day",
        "selected_slot",
        "callback_when",
    ):
        if field not in preferences:
            continue
        value = preferences[field]
        if value is None or value == "" or value == []:
            continue
        conversation_memory[field] = list(value) if isinstance(value, list) else value
    conversation_memory["returning"] = True
    conversation_memory["previous_turns"] = list((card or {}).get("turns") or [])
    conversation_memory["prior_calls"] = int((card or {}).get("calls") or 1)


def _previous_call_block():
    """What the last call already established, for a turn the script sends to the model."""
    if not conversation_memory.get("returning"):
        return ""
    lines = ["Previous call:"]
    name = (conversation_memory.get("customer_name") or "").strip()
    if name:
        lines.append(f"Name: {name}")
    if conversation_memory.get("customer_part"):
        lines.append(f"Part: {conversation_memory['customer_part']}")
    if conversation_memory.get("customer_place"):
        lines.append(f"Place: {conversation_memory['customer_place']}")
    if conversation_memory.get("customer_purpose"):
        lines.append(f"Purpose: {conversation_memory['customer_purpose']}")
    if conversation_memory.get("customer_configuration"):
        lines.append(f"Configuration: {conversation_memory['customer_configuration']}")
    project = _known_project_phrase()
    if project:
        lines.append(f"Project: {project}")
    if conversation_memory.get("visit_outcome"):
        lines.append(f"Visit: {conversation_memory['visit_outcome']}")
    for turn in (conversation_memory.get("previous_turns") or [])[-4:]:
        if (turn.get("customer") or "").strip():
            lines.append(f"Customer: {turn['customer']}")
        if (turn.get("reply") or "").strip():
            lines.append(f"Agent: {turn['reply']}")
    lines.append("This is not the first conversation. Do not ask again for a preference already listed.")
    return "\n".join(lines) + "\n\n"


def opening_line():
    """The first sentence. A known number continues. A new number hears today's greeting."""
    if not conversation_memory.get("returning"):
        return FIRST_GREETING
    name = (conversation_memory.get("customer_name") or "").strip()
    lead = f"Hi {name}, this is Sobha Limited calling again." if name else (
        "Hi, this is Sobha Limited calling again."
    )
    outcome = conversation_memory.get("visit_outcome")
    project = _known_project_phrase()
    if outcome == "Clear yes" and _visit_is_arranged():
        target = project or "the project"
        conversation_memory["stage"] = "closed"
        return (
            f"{lead} Your visit to {target} is already noted{_noted_when()}. "
            "Have a good day."
        )
    if outcome == "Clear yes":
        target = project or "the project"
        return (
            f"{lead} Last time you agreed to visit {target}. "
            "Is now a good time to fix the date and time?"
        )
    if outcome == "Not ready":
        discussed = project or "the project"
        return (
            f"{lead} Last time we had discussed {discussed}. "
            "Is now a good time to continue?"
        )
    if outcome == "Clear no":
        conversation_memory["stage"] = "closed"
        return f"{lead} {SALES_ADVISOR_CLOSE}"
    if outcome == "Will check and confirm later":
        target = project or "the project"
        return (
            f"{lead} Last time you wanted to check and confirm a visit to {target}. "
            "Is now a good time to continue?"
        )
    place = (conversation_memory.get("customer_place") or "").strip()
    part = (conversation_memory.get("customer_part") or "").strip()
    if project and place:
        return (
            f"{lead} Last time we were looking at {project} near {place}. "
            "Is now a good time to continue?"
        )
    if project:
        return f"{lead} Last time we were looking at {project}. Is now a good time to continue?"
    if place:
        return f"{lead} You were looking near {place}. Is now a good time to continue?"
    if part:
        return f"{lead} You were looking at {part} Bengaluru. Is now a good time to continue?"
    return f"{lead} Is now a good time to continue?"


def _resume_line():
    """The next line after a returning customer says yes. Known steps are not asked again."""
    outcome = conversation_memory.get("visit_outcome")
    project = _known_project_phrase()
    if outcome == "Clear yes" and not _visit_is_arranged():
        conversation_memory["stage"] = "visit_when"
        conversation_memory["visit_offered"] = True
        conversation_memory["catalog_done"] = True
        return VISIT_WHEN_QUESTION
    if outcome == "Clear yes":
        target = project or "the project"
        conversation_memory["stage"] = "closed"
        return f"Your visit to {target} is already noted{_noted_when()}. Have a good day."
    if outcome == "Not ready":
        if not conversation_memory.get("active_project_ids"):
            conversation_memory["active_project_ids"] = list(
                conversation_memory.get("pending_project_ids") or []
            )
        conversation_memory["stage"] = "propose_slot"
        conversation_memory["visit_offered"] = True
        conversation_memory["catalog_done"] = True
        return visit_schedule_question()
    if outcome == "Clear no":
        conversation_memory["stage"] = "closed"
        return SALES_ADVISOR_CLOSE
    if outcome == "Will check and confirm later":
        if not conversation_memory.get("active_project_ids"):
            conversation_memory["active_project_ids"] = list(
                conversation_memory.get("pending_project_ids") or []
            )
        conversation_memory["stage"] = "propose_slot"
        conversation_memory["visit_offered"] = True
        conversation_memory["catalog_done"] = True
        return visit_schedule_question()
    opened = _projects_from("active_project_ids")
    if opened:
        conversation_memory["stage"] = "answer_faq"
        conversation_memory["catalog_done"] = True
        conversation_memory["price_stated"] = True
        conversation_memory["open_project_asked"] = True
        return f"We can continue with {project}. {_open_project_question()}"
    waiting = _projects_from("pending_project_ids")
    if waiting:
        conversation_memory["stage"] = "qualify"
        conversation_memory["awaiting_suggestion"] = True
        conversation_memory["pending_project_ids"] = [item["id"] for item in waiting]
        return catalog.suggestion(waiting, bedrooms=_stated_bedrooms())
    if conversation_memory.get("customer_part") or conversation_memory.get("customer_place"):
        conversation_memory["part_asked"] = True
    if conversation_memory.get("customer_bedrooms") is not None:
        conversation_memory["config_prompted"] = True
    if conversation_memory.get("customer_purpose"):
        conversation_memory["purpose_prompted"] = True
    question = _next_catalog_question()
    if question:
        return question
    return _suggest_catalog()


def begin_call(number=""):
    """Reset this call, then restore a card for the dialed number before the greeting."""
    from local_call.customer_memory import load_card

    reset_memory()
    conversation_memory["dialed_number"] = (number or "").strip()
    card = load_card(number) if (number or "").strip() else None
    if card:
        _apply_customer_card(card)
    return opening_line()


def begin_browser_call(token: str, fresh: bool = False):
    """A review browser. A fresh call keeps today's greeting and still saves under this browser."""
    from local_call.customer_memory import browser_key, load_browser

    reset_memory()
    conversation_memory["browser_id"] = browser_key(token)
    conversation_memory["fresh_start"] = bool(fresh)
    if fresh:
        return opening_line()
    card = load_browser(token)
    if card:
        _apply_customer_card(card)
    return opening_line()


@app.api_route("/voice", methods=["GET", "POST"])
async def voice(number: str = ""):
    """Start the call and begin the greeting stage (GET or POST — Twilio may use either)."""
    try:
        twiml = _start_twiml(begin_call(number))
        return Response(content=twiml, media_type="application/xml")
    except Exception:
        traceback.print_exc()
        fallback = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
<Say>An application error occurred. Goodbye.</Say>
<Hangup/>
</Response>
"""
        return Response(content=fallback, media_type="application/xml")


async def voice_browser(token: str, fresh: bool = False):
    """Start from a browser card. The phone greeting is voice()."""
    try:
        twiml = _start_twiml(begin_browser_call(token, fresh))
        return Response(content=twiml, media_type="application/xml")
    except Exception:
        traceback.print_exc()
        fallback = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
<Say>An application error occurred. Goodbye.</Say>
<Hangup/>
</Response>
"""
        return Response(content=fallback, media_type="application/xml")


def _start_twiml(line):
    """A finished visit hangs up. Every other opening keeps listening."""
    body = (
        f"{say_block(line)}\n<Hangup/>"
        if conversation_memory.get("stage") == "closed"
        else gather_block(line)
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>

{body}

</Response>
"""


def decline_project_twiml():
    """A customer who is not interested ends the call. This is not a visit offer."""
    return advisor_followup_twiml()


def advisor_followup_twiml(message=None):
    """One polite close after a project no, a deferred visit, or no details."""
    conversation_memory["stage"] = "closed"
    return Response(
        content=polite_exit_twiml(message or ADVISOR_CLOSE),
        media_type="application/xml",
    )


def share_details_twiml():
    """They agreed to documents or highlights. Arrange that, then stop."""
    conversation_memory["stage"] = "closed"
    return Response(
        content=polite_exit_twiml(share_close_line()),
        media_type="application/xml",
    )


def response_for(reply):
    """Speak a known line, or offer the visit when that line would repeat the fallback."""
    if reply is OFFER_THE_VISIT:
        return offer_the_visit_once()
    if reply and conversation_memory.get("stage") == "closed":
        return Response(content=polite_exit_twiml(reply), media_type="application/xml")
    if reply:
        return Response(content=qualification_twiml(reply), media_type="application/xml")
    return None


def offer_the_visit_once():
    """A no to one topic can still hear the visit question one time."""
    if conversation_memory.get("visit_offered"):
        return advisor_followup_twiml()
    conversation_memory["visit_offered"] = True
    conversation_memory["stage"] = "propose_slot"
    return Response(content=propose_slot_twiml(), media_type="application/xml")


def open_answer_response(user_text, from_qualify=False):
    """Speak an open answer. A second fallback offers the visit instead."""
    opened = reply_for_open_answer(user_text)
    if opened is OFFER_THE_VISIT:
        return offer_the_visit_once()
    if not opened:
        return None
    if from_qualify:
        conversation_memory["stage"] = "answer_faq"
    return Response(content=qualification_twiml(opened), media_type="application/xml")


def close_or_offer_the_visit():
    """Offer the visit once. The same goodbye after that visit closes the call."""
    stage = conversation_memory.get("stage")
    if conversation_memory.get("visit_offered") or stage in (
        "propose_slot", "visit_day", "visit_pick_slot",
    ):
        return advisor_followup_twiml()
    return offer_the_visit_once()


def polite_stop(user_text):
    """Close when the customer is done with the project, the visit, or any details."""
    if wants_a_callback(user_text):
        return ask_or_confirm_callback(user_text)
    if refuses_details(user_text):
        return advisor_followup_twiml()
    on_visit = conversation_memory.get("stage") in (
        "propose_slot", "visit_day", "visit_pick_slot",
    )
    if on_visit and not_ready_for_the_visit(user_text):
        if conversation_memory.get("visit_outcome") == "Clear yes":
            return None
        _remember_visit(user_text, "Not ready")
        return advisor_followup_twiml()
    if on_visit and (
        defers_the_visit(user_text)
        or has_not_finalized(user_text)
        or finished_this_topic(user_text)
        or is_clear_negative(user_text)
    ):
        if defers_the_visit(user_text):
            _remember_visit(user_text, "Will check and confirm later")
        elif is_clear_negative(user_text) and conversation_memory.get("visit_outcome") != "Not ready":
            _remember_visit(user_text, "Clear no")
            return advisor_followup_twiml(SALES_ADVISOR_CLOSE)
        return advisor_followup_twiml()
    if declines_the_project(user_text):
        return advisor_followup_twiml()
    return None


def yes_to_materials(user_text):
    """A yes to highlights or documents arranges the details. It does not book a day."""
    if not is_positive(user_text) or wants_site_visit(user_text):
        return False
    if last_question_is_visit():
        return False
    return last_question_offers_materials() or agrees_to_materials(user_text)


def visit_needs_a_clear_yes_twiml():
    """A bare okay does not book the visit."""
    conversation_memory["stage"] = "propose_slot"
    conversation_memory["awaiting_visit_decision"] = False
    return Response(
        content=qualification_twiml(
            "That's alright. Would you like to schedule a site visit, or shall I leave it for now?"
        ),
        media_type="application/xml",
    )


# =====================================================
# HANDLE SPEECH
# =====================================================


@app.post("/handle-speech")
async def handle_speech(request: Request, SpeechResult: str = Form(default="")):
    """Greeting → Qualify → Answer FAQ → Propose visit → Day → Pick slot → Booked → Closed"""
    form = await request.form()
    raw_text = (SpeechResult or "").strip()
    if not raw_text:
        raw_text = (form.get("UnstableSpeechResult") or "").strip()
    stage = conversation_memory.get("stage", "greeting")

    print("TWILIO FORM:", dict(form))

    if not raw_text:
        return empty_speech_fallback(stage)

    conversation_memory["empty_retry_count"] = 0
    user_text = correct_stt(raw_text, stage=stage)
    note_requested_language(user_text)
    conversation_memory["size_closed_before_turn"] = bool(conversation_memory.get("size_decided"))
    pending_offer = conversation_memory.get("awaiting_suggestion") and conversation_memory.get(
        "pending_project_ids"
    )
    if _asks_to_change_language(user_text) and not pending_offer:
        question = (
            conversation_memory.get("open_question")
            or conversation_memory.get("last_agent_question")
            or ""
        ).strip()
        if question:
            return Response(content=qualification_twiml(question), media_type="application/xml")
    if unstored_detail_named(user_text):
        _keep_unstored_topic(user_text)
        return Response(
            content=qualification_twiml(unstored_detail_line()),
            media_type="application/xml",
        )
    if conversation_memory.get("visit_offered") and defers_the_visit(user_text):
        already_yes = conversation_memory.get("visit_outcome") == "Clear yes"
        if already_yes:
            return advisor_followup_twiml(DATE_CALLBACK_CLOSE)
        _remember_visit(user_text, "Will check and confirm later")
        return advisor_followup_twiml()

    print("=" * 50)
    print("CUSTOMER SAID (raw):", raw_text)
    print("CUSTOMER SAID (corrected):", user_text)
    print("MEMORY:", conversation_memory)

    conversation_memory["question_after_hold"] = ""

    if conversation_memory.get("awaiting_callback_time"):
        if available_to_talk(user_text) and not asks_to_call_later(user_text):
            conversation_memory["awaiting_callback_time"] = False
        else:
            return confirm_callback(callback_time_named(user_text) or "later")

    if stage == "greeting":
        if wants_a_callback(user_text):
            return ask_or_confirm_callback(user_text)
        if (
            is_positive(user_text)
            or available_to_talk(user_text)
            or agrees_to_talk_now(user_text)
            or is_script_acknowledgement(user_text)
            or catalog.project_named_in(user_text)
        ):
            conversation_memory["stage"] = "qualify"
            conversation_memory["catalog_flow"] = True
            _keep_opening_details(user_text)
            if conversation_memory.get("returning"):
                conversation_memory["awaiting_name"] = False
                line = _resume_line()
                if conversation_memory.get("stage") == "closed":
                    return Response(content=polite_exit_twiml(line), media_type="application/xml")
                return Response(content=qualification_twiml(line), media_type="application/xml")
            return Response(
                content=qualification_twiml(NAME_QUESTION),
                media_type="application/xml",
            )

        if is_a_hold(user_text):
            return hold_twiml()

        if is_clear_negative(user_text) or greeting_starts_with_no(user_text):
            if declines_the_project(user_text):
                return advisor_followup_twiml()
            conversation_memory["stage"] = "closed"
            return Response(
                content=polite_exit_twiml(
                    "Alright, thanks for letting me know. Have a lovely day."
                ),
                media_type="application/xml",
            )

        if is_bare_configuration_word(user_text):
            return Response(
                content=qualification_twiml("Is now a good time for a quick call?"),
                media_type="application/xml",
            )

        return answer_then_ask(user_text, "Is now a good time for a quick call?")

    if stage == "qualify":
        waiting = wait_response(user_text)
        if waiting:
            return waiting
        stopped = polite_stop(user_text)
        if stopped:
            return stopped
        if needs_time(user_text):
            return time_to_decide_twiml()
        if conversation_memory.get("awaiting_name"):
            if wants_a_callback(user_text):
                return ask_or_confirm_callback(user_text)
            return _finish_name_turn(user_text)
        guided = _catalog_or_model(user_text)
        if guided:
            return guided
        floor = response_for(reply_for_floor_plan(user_text))
        if floor:
            return floor
        if wants_site_visit(user_text):
            _remember_visit(user_text, "Clear yes")
            return ask_for_the_visit_time()
        if asks_about_the_visit(user_text):
            return offer_the_visit_once()
        if is_bare_configuration_word(user_text):
            return Response(
                content=qualification_twiml(CONFIGURATION_FOLLOWUP),
                media_type="application/xml",
            )
        step = route_known(known_transition(user_text))
        if step:
            return step
        note_customer_requirements(user_text)
        declined = response_for(reply_for_declined_topic(user_text))
        if declined:
            return declined
        opened = open_answer_response(user_text, from_qualify=True)
        if opened:
            return opened
        accepted = response_for(reply_for_accepted_topic(user_text))
        if accepted:
            return accepted
        purpose = response_for(reply_for_purpose(user_text))
        if purpose:
            return purpose
        if yes_to_materials(user_text):
            return share_details_twiml()
        if finished_this_topic(user_text):
            return close_or_offer_the_visit()
        question = missing_requirement_question(user_text)
        if question:
            return Response(content=qualification_twiml(question), media_type="application/xml")
        held = response_for(reply_for_unmatched(user_text))
        if held:
            return held
        conversation_memory["stage"] = "answer_faq"
        twiml = answer_faq_and_prompt(user_text)
        return Response(content=twiml, media_type="application/xml")

    if stage == "answer_faq":
        waiting = wait_response(user_text)
        if waiting:
            return waiting
        stopped = polite_stop(user_text)
        if stopped:
            return stopped
        if needs_time(user_text):
            return time_to_decide_twiml()
        guided = _catalog_or_model(user_text)
        if guided:
            return guided
        floor = response_for(reply_for_floor_plan(user_text))
        if floor:
            return floor
        if conversation_memory.get("awaiting_visit_decision"):
            conversation_memory["awaiting_visit_decision"] = False
            opened = open_answer_response(user_text)
            if opened:
                return opened
            if asks_about_the_visit(user_text):
                return offer_the_visit_once()
            if thanks_without_a_question(user_text):
                return advisor_followup_twiml()
            if is_bare_okay(user_text):
                return visit_needs_a_clear_yes_twiml()
            if yes_to_materials(user_text):
                return share_details_twiml()
            if is_positive(user_text) or wants_site_visit(user_text):
                _remember_visit(user_text, "Clear yes")
                return ask_for_the_visit_time()
            if not_ready_for_the_visit(user_text):
                _remember_visit(user_text, "Not ready")
                return advisor_followup_twiml()
            if is_clear_negative(user_text):
                _remember_visit(user_text, "Clear no")
                return advisor_followup_twiml(SALES_ADVISOR_CLOSE)
            held = unmatched_visit_response(user_text)
            if held:
                return held
            conversation_memory["stage"] = "answer_faq"
            twiml = answer_faq_and_prompt(user_text)
            return Response(content=twiml, media_type="application/xml")

        if wants_site_visit(user_text):
            _remember_visit(user_text, "Clear yes")
            return ask_for_the_visit_time()
        if asks_about_the_visit(user_text):
            return offer_the_visit_once()

        if is_bare_configuration_word(user_text):
            return Response(
                content=qualification_twiml(CONFIGURATION_FOLLOWUP),
                media_type="application/xml",
            )
        step = route_known(known_transition(user_text))
        if step:
            return step
        if thanks_without_a_question(user_text):
            return close_or_offer_the_visit()
        note_customer_requirements(user_text)
        declined = response_for(reply_for_declined_topic(user_text))
        if declined:
            return declined
        opened = open_answer_response(user_text)
        if opened:
            return opened
        accepted = response_for(reply_for_accepted_topic(user_text))
        if accepted:
            return accepted
        purpose = response_for(reply_for_purpose(user_text))
        if purpose:
            return purpose
        if yes_to_materials(user_text):
            return share_details_twiml()
        if finished_this_topic(user_text):
            return close_or_offer_the_visit()
        question = missing_requirement_question(user_text)
        if question:
            conversation_memory["stage"] = "qualify"
            return Response(content=qualification_twiml(question), media_type="application/xml")

        if is_new_faq_question(user_text):
            nudge = conversation_memory["faq_count"] >= MAX_FAQ_TURNS
            twiml = answer_faq_and_prompt(user_text, nudge_visit=nudge)
            return Response(content=twiml, media_type="application/xml")

        if declining_last_offer(user_text):
            reply = decline_followup()
            if reply is None:
                conversation_memory["stage"] = "closed"
                return Response(
                    content=polite_exit_twiml(
                        "No problem. I can ask our team to share the project details with you. "
                        "Thank you, and have a good day."
                    ),
                    media_type="application/xml",
                )
            return Response(content=qualification_twiml(reply), media_type="application/xml")

        if is_clear_negative(user_text):
            conversation_memory["stage"] = "propose_slot"
            return Response(content=propose_slot_twiml(), media_type="application/xml")

        held = response_for(reply_for_unmatched(user_text))
        if held:
            return held
        twiml = answer_faq_and_prompt(user_text)
        return Response(content=twiml, media_type="application/xml")

    if stage == "propose_slot":
        waiting = wait_response(user_text)
        if waiting:
            return waiting
        stopped = polite_stop(user_text)
        if stopped:
            return stopped
        if needs_time(user_text):
            return time_to_decide_twiml()
        floor = response_for(reply_for_floor_plan(user_text))
        if floor:
            return floor
        declined = response_for(reply_for_declined_topic(user_text))
        if declined:
            return declined
        opened = open_answer_response(user_text)
        if opened:
            return opened
        if asks_about_the_visit(user_text):
            return offer_the_visit_once()
        if thanks_without_a_question(user_text):
            return advisor_followup_twiml()
        if is_bare_okay(user_text):
            return visit_needs_a_clear_yes_twiml()
        if yes_to_materials(user_text):
            return share_details_twiml()
        if accepts_the_offered_visit(user_text) or (
            is_positive(user_text) and last_question_is_visit()
        ):
            _remember_visit(user_text, "Clear yes")
            return ask_for_the_visit_time()

        if is_new_faq_question(user_text):
            conversation_memory["stage"] = "answer_faq"
            twiml = answer_faq_and_prompt(user_text)
            return Response(content=twiml, media_type="application/xml")

        held = unmatched_visit_response(user_text)
        if held:
            return held
        return answer_in_place(user_text)

    if stage == "visit_when":
        waiting = wait_response(user_text)
        if waiting:
            return waiting
        _store_visit_when(user_text)
        return advisor_followup_twiml(visit_close_line())

    if stage in ("visit_day", "visit_pick_slot"):
        waiting = wait_response(user_text)
        if waiting:
            return waiting
        stopped = polite_stop(user_text)
        if stopped:
            return stopped
        if needs_time(user_text):
            return time_to_decide_twiml()
        return advisor_followup_twiml()

    conversation_memory["stage"] = "closed"
    return Response(
        content=polite_exit_twiml("Thanks for speaking with Sobha. Have a great day."),
        media_type="application/xml",
    )


# =====================================================
# ROOT
# =====================================================


@app.get("/")
async def root():
    return {
        "status": "running",
        "stage": conversation_memory["stage"],
        "faq_count": conversation_memory["faq_count"],
    }

