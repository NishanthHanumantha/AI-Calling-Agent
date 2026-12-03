"""The 12 sellable Bengaluru projects, loaded from the spreadsheet."""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

BROCHURE_DIR = Path(__file__).resolve().parents[2] / "Brochure"
WORKBOOK = BROCHURE_DIR / "Sobha_Functional_Projects_data.xlsx"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

OUTSIDE_PROJECTS = (
    "oakshire",
    "dream gardens",
    "victoria park",
    "athena",
    "bellevue",
    "rivana",
    "whispering hill",
    "inizio",
    "strada",
    "aurum",
    "altus",
    "mountain mist",
    "elysia",
    "aranya",
    "waterfront",
    "arbor",
    "metropolis",
    "bela encosta",
    "atlantis",
    "evergreens",
    "silver estate",
    "marina one",
    "nesara",
)

AREA_QUESTION = (
    "Which part of Bengaluru are you considering — North, East, or South?"
)
CONFIGURATION_QUESTION = "May I know which configuration you are interested in?"
PURPOSE_QUESTION = "Are you looking at this for your own use, or as an investment?"


def _shared_strings(book):
    root = ET.fromstring(book.read("xl/sharedStrings.xml"))
    values = []
    for item in root.findall("m:si", NS):
        text = "".join(
            node.text or ""
            for node in item.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
        )
        values.append(text)
    return values


def _sheet_rows(book):
    strings = _shared_strings(book)
    sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    rows = []
    for row in sheet.findall("m:sheetData/m:row", NS):
        cells = []
        for cell in row.findall("m:c", NS):
            kind = cell.attrib.get("t")
            node = cell.find("m:v", NS)
            value = "" if node is None or node.text is None else node.text
            if kind == "s":
                value = strings[int(value)]
            cells.append(value.replace("\n", " ").strip())
        if any(cells):
            rows.append(cells)
    return rows


def _spoken_name(name):
    cleaned = re.sub(r"\s+", " ", (name or "").strip())
    cleaned = re.sub(r"\bBangalore\b", "", cleaned, flags=re.I).strip()
    cleaned = re.sub(r"\bby The\b", "by the", cleaned)
    if cleaned.lower().startswith("sobha "):
        return "SOBHA " + cleaned.split(" ", 1)[1]
    return cleaned


def _aliases(name, spoken):
    raw = spoken.lower()
    found = {raw, raw.replace("sobha ", "")}
    found.add(re.sub(r"[^a-z0-9]+", " ", raw).strip())
    compact = re.sub(r"[^a-z0-9]+", "", raw)
    found.add(compact)
    if "one world" in raw:
        found.add("oneworld")
    if "sacred grove" in raw:
        found.add("sacred grove")
    if "birdsong" in raw:
        found.add("chartered birdsong")
        found.add("birdsong")
    if "valley view" in raw:
        found.add("valley view")
    return tuple(sorted(item for item in found if item))


def _place(location):
    places = (
        ("electronic city", "Electronic City"),
        ("whitefield", "Whitefield"),
        ("panathur", "Panathur"),
        ("sarjapur", "Sarjapur"),
        ("koramangala", "Koramangala"),
        ("bannerghatta", "Bannerghatta"),
        ("chikka tirupathi", "Chikka Tirupathi"),
        ("rajanukunte", "Rajanukunte"),
        ("banashankari", "Banashankari"),
        ("kannamangala", "Kannamangala"),
        ("bhoganahalli", "Bhoganahalli"),
    )
    low = (location or "").lower()
    for needle, label in places:
        if needle in low:
            return label
    return ""


def _home_and_beds(theme, configuration):
    text = f"{theme} {configuration}".lower()
    if "plot" in text:
        return "plot", ()
    if "row house" in text:
        beds = _bedrooms(configuration)
        return "row_house", beds or (4,)
    return "apartment", _bedrooms(configuration)


def _bedrooms(configuration):
    found = []
    for match in re.finditer(r"\d(?:\.\d)?", configuration or ""):
        number = float(match.group(0))
        if number not in found:
            found.append(number)
    return tuple(found)


def _price(text):
    match = re.search(
        r"inr\s*₹?\s*(\d+(?:\.\d+)?)\s*(crore|lakh)",
        text or "",
        re.I,
    )
    if not match:
        return None, "", False
    amount = float(match.group(1))
    unit = match.group(2).lower()
    crore = amount / 100.0 if unit == "lakh" else amount
    shown = str(int(amount)) if amount == int(amount) else f"{amount:.2f}".rstrip("0").rstrip(".")
    spoken = f"INR {shown} {'Lakh' if unit == 'lakh' else 'Crore'}"
    return crore, spoken, True


def _row_to_project(cells):
    name, path, theme, combined, part, price_cell = cells[1:7]
    pieces = [piece.strip() for piece in combined.split("|")]
    location = pieces[0] if pieces else ""
    size_band = pieces[1] if len(pieces) > 1 else ""
    configuration = pieces[2] if len(pieces) > 2 else ""
    home, beds = _home_and_beds(theme, configuration)
    crore, spoken_price, priced = _price(price_cell)
    spoken = _spoken_name(name)
    return {
        "id": re.sub(r"[^a-z0-9]+", "-", spoken.lower()).strip("-"),
        "spoken": spoken,
        "aliases": _aliases(name, spoken),
        "brochure": Path(path.replace("\\", "/")).name,
        "theme": theme.strip(),
        "location": location,
        "place": _place(location),
        "size_band": size_band,
        "configuration": configuration,
        "home_type": home,
        "bedrooms": beds,
        "part": part.replace(" Bangalore", "").strip(),
        "price_crore": crore,
        "price_spoken": spoken_price,
        "price_known": priced,
    }


def load_projects():
    with zipfile.ZipFile(WORKBOOK) as book:
        rows = _sheet_rows(book)
    projects = [_row_to_project(row) for row in rows[1:] if len(row) >= 7]
    missing = [item["brochure"] for item in projects if not (BROCHURE_DIR / item["brochure"]).is_file()]
    if missing:
        raise FileNotFoundError("Missing brochures: " + ", ".join(missing))
    return projects


PROJECTS = load_projects()
BY_ID = {item["id"]: item for item in PROJECTS}


def townpark():
    return BY_ID["sobha-townpark"]


def brochure_path(project):
    return BROCHURE_DIR / project["brochure"]


def project_named_in(text):
    low = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    compact = re.sub(r"[^a-z0-9]+", "", (text or "").lower())
    found = []
    for project in PROJECTS:
        for alias in project["aliases"]:
            if not alias or alias in {"sobha", "the", "by", "lake"}:
                continue
            if " " in alias and alias in low:
                found.append(project)
                break
            if re.search(rf"\b{re.escape(alias)}\b", low):
                found.append(project)
                break
            if len(alias) > 6 and alias in compact:
                found.append(project)
                break
    unique = []
    for project in found:
        if project not in unique:
            unique.append(project)
    return unique


def outside_project_named(text):
    low = (text or "").lower()
    return any(name in low for name in OUTSIDE_PROJECTS)


def part_of_city(text):
    low = (text or "").lower()
    if re.search(r"\b(north|northern)\b", low):
        return "North"
    if re.search(r"\b(east|eastern)\b", low):
        return "East"
    if re.search(r"\b(south|southern)\b", low):
        return "South"
    return None


def place_named(text):
    found = places_mentioned(text)
    return found[0] if found else None


def _choice_hits(text, names):
    """Each named choice and where it sits. A choice after not is left out. After but, only that side counts."""
    low = (text or "").lower()
    hits = []
    for needle, label in names:
        start = 0
        while needle:
            at = low.find(needle, start)
            if at < 0:
                break
            end = at + len(needle)
            before = at == 0 or not low[at - 1].isalpha()
            after = end == len(low) or not low[end].isalnum()
            if before and after:
                hits.append((at, label))
            start = end
    if not hits:
        return []
    but = low.rfind(" but ")
    if but >= 0:
        later = [hit for hit in hits if hit[0] > but]
        if later:
            hits = later
    kept = []
    for at, label in hits:
        window = low[max(0, at - 16):at]
        if re.search(r"\bnot\s+$", window):
            continue
        kept.append((at, label))
    kept.sort()
    return kept


def accepted_place(text):
    """The place being chosen. A place after not is rejected, and a place after but wins."""
    seen = []
    for project in PROJECTS:
        place = project.get("place") or ""
        key = place.lower()
        if place and key not in [item[0] for item in seen]:
            seen.append((key, place))
    hits = _choice_hits(_with_place_spellings(text), seen)
    return hits[-1][1] if hits else None


_PART_NAMES = (
    ("northern", "North"),
    ("north", "North"),
    ("eastern", "East"),
    ("east", "East"),
    ("southern", "South"),
    ("south", "South"),
)


def accepted_part(text):
    """The part of Bengaluru being chosen, with not and but read the same way as a place."""
    hits = _choice_hits(text, _PART_NAMES)
    return hits[-1][1] if hits else None


_BED_NAMES = (
    ("three and a half", 3.5),
    ("3 and a half", 3.5),
    ("3.5", 3.5),
    ("one bedroom", 1.0),
    ("one bhk", 1.0),
    ("1 bedroom", 1.0),
    ("1 bhk", 1.0),
    ("two bedroom", 2.0),
    ("two bhk", 2.0),
    ("2 bedroom", 2.0),
    ("2 bhk", 2.0),
    ("three bedroom", 3.0),
    ("three bhk", 3.0),
    ("3 bedroom", 3.0),
    ("3 bhk", 3.0),
    ("four bedroom", 4.0),
    ("four bhk", 4.0),
    ("4 bedroom", 4.0),
    ("4 bhk", 4.0),
)


def accepted_bedrooms(text):
    """The configuration being chosen, with not and but read the same way as a place."""
    hits = _choice_hits(text, _BED_NAMES)
    return hits[-1][1] if hits else None


def _one_letter_away(word, place):
    """True when one extra, missing, or changed letter separates the two words."""
    if word == place or abs(len(word) - len(place)) > 1 or min(len(word), len(place)) < 8:
        return False
    if len(word) == len(place):
        return sum(left != right for left, right in zip(word, place)) == 1
    longer, shorter = (word, place) if len(word) > len(place) else (place, word)
    skipped = 0
    index = 0
    for letter in longer:
        if index < len(shorter) and letter == shorter[index]:
            index += 1
        else:
            skipped += 1
            if skipped > 1:
                return False
    return skipped == 1 and index == len(shorter)


def _catalog_places():
    places = []
    seen = set()
    for project in PROJECTS:
        place = (project.get("place") or "").lower()
        if place and place not in seen:
            seen.add(place)
            places.append(place)
    return places


def _pronunciation_key(text):
    """Consonants only, with c and k counted as the same sound."""
    letters = re.sub(r"[^a-z]", "", (text or "").lower())
    return "".join(
        "k" if letter == "c" else letter
        for letter in letters
        if letter not in "aeiouh"
    )


def _key_distance(left, right):
    """How many consonants must be added, removed, or changed."""
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        current = [i]
        for j, b in enumerate(right, 1):
            current.append(min(
                previous[j] + 1,
                current[-1] + 1,
                previous[j - 1] + (a != b),
            ))
        previous = current
    return previous[-1]


def _place_by_sound(token, places):
    """The one catalog place this token sounds like, when every other place is farther."""
    if len(re.sub(r"[^a-z]", "", token.lower())) < 8:
        return None
    spoken = _pronunciation_key(token)
    if not spoken:
        return None
    scored = []
    for place in places:
        place_key = _pronunciation_key(place)
        if place_key:
            scored.append((_key_distance(spoken, place_key), place))
    if not scored:
        return None
    best = min(dist for dist, _ in scored)
    if best > 1:
        return None
    winners = [place for dist, place in scored if dist == best]
    if len(winners) != 1:
        return None
    return winners[0]


def _letter_places(word, places):
    """Catalog places one letter away, plus the Sarjapur sar…pur spelling."""
    near = [place for place in places if _one_letter_away(word, place)]
    if (
        not near
        and len(word) >= 8
        and word.startswith("sar")
        and "pur" in word
    ):
        near = [place for place in places if place == "sarjapur"]
    return near


def _single_place(word, places):
    """The one catalog place this single word spells or sounds like."""
    near = _letter_places(word, places)
    if len(near) == 1:
        return near[0]
    if near:
        return None
    return _place_by_sound(word, places)


def _with_place_spellings(text):
    """A word one letter from one catalog place, or one that sounds like exactly one, is written as that place."""
    low = (text or "").lower()
    places = _catalog_places()
    parts = re.split(r"([a-z]+)", low)
    indexes = [i for i, part in enumerate(parts) if re.fullmatch(r"[a-z]+", part or "")]
    cursor = 0
    while cursor < len(indexes):
        here = indexes[cursor]
        word = parts[here]
        if cursor + 1 < len(indexes):
            nxt = indexes[cursor + 1]
            between = "".join(parts[here + 1:nxt])
            following = parts[nxt]
            if between and between.strip() == "":
                sounded = _place_by_sound(word + between + following, places)
                word_alone = _single_place(word, places)
                following_alone = _single_place(following, places)
                if sounded and not word_alone and not following_alone:
                    parts[here] = sounded
                    for index in range(here + 1, nxt + 1):
                        parts[index] = ""
                    cursor += 2
                    continue
        sounded = _single_place(word, places)
        if sounded:
            parts[here] = sounded
        cursor += 1
    return "".join(parts)


def places_mentioned(text):
    """Every stored place named in the text, in catalog order."""
    low = _with_place_spellings(text)
    found = []
    seen = set()
    for project in PROJECTS:
        place = project.get("place") or ""
        key = place.lower()
        if place and key in low and key not in seen:
            seen.add(key)
            found.append(place)
    return found


def bedrooms_named(text):
    low = (text or "").lower()
    if re.search(r"\b3\.5\b|three and a half|3 and a half", low):
        return 3.5
    words = (
        (1, r"\b(1|one)\s*-?\s*(bhk|bed|bedroom)"),
        (2, r"\b(2|two)\s*-?\s*(bhk|bed|bedroom)"),
        (3, r"\b(3|three)\s*-?\s*(bhk|bed|bedroom)"),
        (4, r"\b(4|four)\s*-?\s*(bhk|bed|bedroom)"),
    )
    for number, pattern in words:
        if re.search(pattern, low):
            return float(number)
    return None


def wants_a_plot(text):
    return re.search(r"\b(plot|plotted|villa plot)\b", text or "", re.I) is not None


def budget_ceiling(text):
    """A stated budget in crore, and whether the words mean strictly below it."""
    low = (text or "").lower().replace(",", "")
    amount = None
    crore = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", low)
    lakh = re.search(r"(\d+(?:\.\d+)?)\s*lakh", low)
    if crore:
        amount = float(crore.group(1))
    elif lakh:
        amount = float(lakh.group(1)) / 100.0
    if amount is None:
        return None, False
    strict = re.search(r"\b(below|under|less than)\b", low) is not None
    if re.search(r"\bor below\b|\bup to\b|\bupto\b|\bwithin\b", low):
        strict = False
    return amount, strict


def undecided(text):
    low = (text or "").lower()
    return re.search(
        r"\b(not sure|unsure|haven'?t decided|have not decided|not yet decided|"
        r"not decided|don'?t know|do not know|yet to decide|skip)\b",
        low,
    ) is not None


def _fits_bedrooms(project, bedrooms):
    beds = project["bedrooms"]
    if project["home_type"] == "plot" or not beds:
        return False
    if bedrooms == 3:
        return any(bed == 3 or bed == 3.5 for bed in beds)
    return any(abs(bed - bedrooms) < 0.01 for bed in beds)


def matching_projects(part=None, bedrooms=None, ceiling=None, strict=False, place=None, plots_only=False):
    chosen = []
    for project in PROJECTS:
        if part and project["part"] != part:
            continue
        if place and project["place"] != place:
            continue
        if plots_only and project["home_type"] != "plot":
            continue
        if bedrooms is not None and not _fits_bedrooms(project, bedrooms):
            continue
        if ceiling is not None:
            price = project["price_crore"]
            if price is None:
                continue
            if strict and price >= ceiling:
                continue
            if not strict and price > ceiling + 1e-9:
                continue
        chosen.append(project)
    return chosen


def only_plots(projects):
    return bool(projects) and all(project["home_type"] == "plot" for project in projects)


def _price_sentence(project):
    if not project["price_known"]:
        return f"The price for {project['spoken']} will be discussed by our sales advisor."
    return f"{project['spoken']} starts from {project['price_spoken']}."


def spoken_area(project):
    """A short place for speech. The spreadsheet cell is not read aloud in full."""
    raw = project.get("location") or project.get("place") or ""
    pieces = []
    for piece in raw.split(","):
        piece = piece.strip()
        if not piece or piece.lower() in {"bengaluru", "bangalore"}:
            continue
        piece = piece.replace("-ORR", " ORR").replace("-orr", " ORR")
        if piece.lower().startswith("off "):
            piece = "off " + piece[4:]
        pieces.append(piece)
    return ", ".join(pieces) or (project.get("place") or raw)


def place_sentence(project):
    """The fullest stored place, in a short spoken sentence."""
    area = spoken_area(project)
    low = area.lower()
    if low.startswith("near "):
        return f"{project['spoken']} is near {area[5:]}."
    if low.startswith("off "):
        return f"{project['spoken']} is off {area[4:]}."
    return f"{project['spoken']} is at {area}."


def location_line(projects, name_projects=False):
    """One place once when both projects share it. Otherwise one short sentence each."""
    chosen = list(projects)[:2]
    if (
        len(chosen) == 2
        and chosen[0].get("place")
        and chosen[0]["place"] == chosen[1].get("place")
    ):
        area = spoken_area(chosen[0])
        if name_projects:
            return f"{chosen[0]['spoken']} and {chosen[1]['spoken']} are both at {area}."
        return f"Both are at {area}."
    lines = []
    for project in chosen:
        if name_projects:
            lines.append(place_sentence(project))
        else:
            place = project.get("place") or spoken_area(project)
            lines.append(f"{project['spoken']} is at {place}.")
    return " ".join(lines)


def cards_named_in(text):
    """Short cards for projects whose name or place appears in the call."""
    blob = (text or "").lower()
    cards = []
    for project in PROJECTS:
        named = project["spoken"].lower() in blob
        placed = project["place"] and project["place"].lower() in blob
        if named or placed:
            cards.append(card(project))
    return cards


def _pair_price(first, second):
    """One price sentence when both start at the same amount."""
    shared = first["place"] if first.get("place") and first["place"] == second.get("place") else ""
    names = f"{first['spoken']} and {second['spoken']}"
    where = f", both at {shared}" if shared else ""
    same = (
        first["price_known"]
        and second["price_known"]
        and first["price_spoken"] == second["price_spoken"]
    )
    if same:
        return f"{names}{where} start from {first['price_spoken']}."
    if shared:
        return f"{names}{where}. {_price_sentence(first)} {_price_sentence(second)}"
    return f"{_price_sentence(first)} {_price_sentence(second)}"


def _lowest(projects, count):
    priced = [project for project in projects if project["price_crore"] is not None]
    priced.sort(key=lambda project: (project["price_crore"], project["spoken"]))
    return priced[:count]


_INTEREST = "Would you be interested to know about the project?"


def _bedroom_phrase(project, bedrooms):
    """The bedroom count the customer named, when this project has it."""
    if bedrooms is None:
        return ""
    try:
        wanted = float(bedrooms)
    except (TypeError, ValueError):
        return ""
    beds = project.get("bedrooms") or ()
    if not any(float(item) == wanted for item in beds):
        return ""
    shown = str(int(wanted)) if wanted == int(wanted) else str(wanted)
    return f"{shown} BHK residences"


def _one_project_offer(project, bedrooms=None):
    """A spoken introduction for the one project that matches."""
    where = project["place"] or project["location"]
    home = _bedroom_phrase(project, bedrooms)
    if project["price_known"]:
        if home:
            return (
                f"We have {project['spoken']}, near {where}, with {home}, "
                f"whose price starts from {project['price_spoken']}. {_INTEREST}"
            )
        return (
            f"We have {project['spoken']}, near {where}, "
            f"whose price starts from {project['price_spoken']}. {_INTEREST}"
        )
    if home:
        return (
            f"We have {project['spoken']}, near {where}, with {home}. "
            f"The price will be discussed by our sales advisor. {_INTEREST}"
        )
    return (
        f"We have {project['spoken']}, near {where}. "
        f"The price will be discussed by our sales advisor. {_INTEREST}"
    )


def suggestion(projects, ceiling=None, strict=False, closest=False, bedrooms=None):
    """The spoken shortlist. A long list keeps the two lowest starting prices."""
    if ceiling is not None and strict and ceiling <= 1 and not closest:
        plots = [project for project in projects if project["home_type"] == "plot"]
        if len(plots) == 1:
            project = plots[0]
            return (
                f"{project['spoken']} is a plotted development in {project['part']} Bengaluru, "
                f"starting from {project['price_spoken']}. {_INTEREST}"
            )
    if len(projects) == 1 and not closest:
        return _one_project_offer(projects[0], bedrooms)
    if len(projects) == 2 and not closest:
        first, second = projects
        return (
            f"{_pair_price(first, second)} "
            "Which one shall I tell you about, or shall I cover both?"
        )
    if not closest:
        places = []
        for project in projects:
            if project["place"] and project["place"] not in places:
                places.append(project["place"])
        if len(places) > 2:
            listed = ", ".join(places[:-1]) + f", or {places[-1]}"
            return f"Okay, that's good. Are you looking closer to {listed}?"
    lowest = _lowest(projects, 2)
    if len(lowest) == 2:
        return (
            f"Two of the closest are {lowest[0]['spoken']}, starting from {lowest[0]['price_spoken']}, "
            f"and {lowest[1]['spoken']}, starting from {lowest[1]['price_spoken']}. "
            "Our sales advisor can cover the others. Which one shall I tell you about, or shall I cover both?"
        )
    return "I will have our sales advisor get in touch with you. Have a good day."


def nearest_project(ceiling):
    priced = [project for project in PROJECTS if project["price_crore"] is not None]
    if not priced or ceiling is None:
        return None
    priced.sort(key=lambda project: (abs(project["price_crore"] - ceiling), project["price_crore"]))
    return priced[0]


def card(project):
    price = project["price_spoken"] if project["price_known"] else "to be discussed by the sales advisor"
    configuration = project["configuration"] or project["size_band"]
    return (
        f"Project: {project['spoken']}. Theme: {project['theme']}. "
        f"Location: {project['location']}. Part: {project['part']} Bengaluru. "
        f"Size: {project['size_band']}. Configuration: {configuration}. "
        f"Starting price: {price}."
    )
