#!/usr/bin/env python3
"""Proper titles and document types for the Serial Set documents, found by rules (thread "Make the Serial Set documents
findable", Dec. 14, 2026; Trevor: "I think we can start with the type and topic tags to start with, and getting proper
names for them ... I think most important is making it so the documents can be found").

Every record in the site's "Congressional Serial Set" collection (site/src/lib/server/collections.ts isEarlySerialSet:
the University of Oklahoma index documents of scripts/law/serial_set.py, the GovInfo documents of
scripts/law/serial_set_govinfo.py and the pre-1900 reports of scripts/law/congressional_documents.py) carries the title
its listing gave it. Many of those titles are the clerk's lines rather than a name: "In the Senate of the United
States. May 4, 1882. -- Ordered to be printed. Mr. Harrison, from the Committee on ...", "Hosea Neale -- widow of.
January 12, 1838. Read, and laid upon the table", "Senate Bill 205". This script gives each document a title of the
form "<what it is about>: <what kind of paper it is>", such as

    Hosea Neale, widow of: Report of the Committee on Military Affairs
    Ottawa Indians of Kansas: Letter from the Secretary of the Interior, asking an appropriation for certain Ottawa ...
    Petition of Eliza E. Ogden: Report of the Committee on Claims

and a document type from a closed list (TYPES below), by reading:

  1. the listing's own title, with the date, the clerk's action ("Ordered to be printed", "Laid on the table") and the
     chamber's heading taken out, and the committee, the bill it accompanies and the paper referred to the committee
     picked out of it; and
  2. the document's title page, from the text stored beside its scan (scripts/law/scan_texts.py and our OCR,
     scripts/law/ocr_scans.py): the caption printed in capitals above "LETTER FROM ...", the committee in "Mr. X, from
     the Committee on Y, submitted the following REPORT", "[To accompany bill S. 515.]" and the first sentence's "to
     whom was referred the bill (S. 217) for the relief of ...".

A document neither gives a subject for is listed as needing a reader (method "needs-reader"), for the model step.
Nothing here is a model's reading; the records stay Unverified.

Usage:
  python3 scripts/law/serial_set_titles.py heads --work DIR [--workers 32]   fetch each document's title page text
  python3 scripts/law/serial_set_titles.py titles --work DIR                 write research/serial-set/titles.csv
  python3 scripts/law/serial_set_titles.py records                          write the titles and types into records
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import datetime as dt
import json
import re
import sys
import unicodedata
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "captures"))

SCRIPT = "scripts/law/serial_set_titles.py"
SOURCES = REPO / "content/sources"
OUT = REPO / "research/serial-set/titles.csv"
MODEL_TITLES = REPO / "research/serial-set/model-titles.csv"
# The note on a title taken from research/serial-set/model-titles.csv (how those were chosen: scripts/law/serial_set_tags.py).
MODEL_NOTE = "Title from a reading of the whole document by an open model (Qwen3.8-27B, Dec. 18, 2026), checked against its title page (Dec. 23, 2026)"
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
TODAY = dt.date.today()
DAY = f"{TODAY.strftime('%b.').replace('May.', 'May').replace('Jun.', 'June').replace('Jul.', 'July').replace('Sep.', 'Sept.')} {TODAY.day}, {TODAY.year}"
# The title page and what follows it: the caption, the form line, the clerk's lines and the opening sentence all sit in
# the first few thousand characters. A title is read from the title page alone; nothing is summarized from it.
HEAD_BYTES = 16_000

# What kind of paper each document is. The order is the order rules are tried in `document_type`.
TYPES = {
    "annual-report": "Annual report",
    "presidential-message": "Message from the President",
    "committee-report": "Committee report",
    "executive-letter": "Letter from an executive officer",
    "executive-report": "Report of an executive office or commission",
    "legislature-memorial": "Memorial or resolution of a state or territorial legislature",
    "memorial-or-petition": "Memorial, petition or protest",
    "resolution": "Resolution of Congress",
    "bill": "Bill",
    "testimony": "Testimony or hearing",
    "treaty-papers": "Treaty or agreement",
    "financial-statement": "Estimate, account or statement",
    "reference": "Compilation or reference work",
    "study": "Study or survey",
    "roll-or-list": "Roll, census or list",
    "correspondence": "Correspondence and papers",
    "other": "Other",
}

MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan\.|Feb\.|Mar\.|Apr\.|Aug\.|Sept?\.|Oct\.|Nov\.|Dec\.)"
# "March 29 (calendar day, April 5), 1937" and "June 18 (legislative day, May 17), 1951" are Senate dates of the 20th century.
DATE = rf"{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:\s*\((?:calendar|legislative) day,?\s*[^)]{{3,30}}\))?\s*,\s*\d{{4}}"
# The clerk's note of what the House or Senate did with the paper.
ACTION_WORDS = re.compile(r"printed|table|calendar|referred|committee of the whole|recommitted|\bread\b|presented|"
                          r"submitted|reported|ordered|postponed|agreed|considered|committed", re.I)
CHAMBER_HEAD = re.compile(r"^\s*In (?:the )?(?:Senate of the United States|House of Representatives(?: of the United States)?)\s*[.,:]?\s*", re.I)
ACCOMPANY = re.compile(r"\(\s*To accompany\s+([^)]{1,160}?)\s*\.?\s*\)\.?|\[\s*To accompany\s+([^\]]{1,160}?)\s*\.?\s*\]\.?", re.I)
PRESENTED = re.compile(r"^(?:\d+\.\s*)?(?:Mr\.\s+[A-Z][A-Za-z'-]+(?:,\s*of\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)?|The (?:Vice-President|Vice President|President pro tempore|Speaker))\s*,?\s*"
                       r"(?:from the (?:Select |Joint |Special )?Committee (?:on|of) [A-Za-z' ]+?,\s*)?(?:presented|submitted|communicated|laid before the (?:Senate|House)|laid on the table)\s+the following\s+", re.I)
# Misreadings of bill numbers on title pages: "Hill (H. E. 3315)", "Senate hill 136".
BILL_FIXES = [(re.compile(r"\bHill\s*\("), "Bill ("), (re.compile(r"\b([Ss]enate|[Hh]ouse) hill\b"), r"\1 bill"), (re.compile(r"\bH\.\s*E\.\s*(?=\d)"), "H.R. "),
              (re.compile(r"\bH\.\s*R\.\s*(?=\d)"), "H.R. "), (re.compile(r"\bSouse\b"), "House")]
COMMITTEE = re.compile(r"\bfrom the (?P<committee>(?:Select |Joint |Special )?Committee (?:on|of) (?:the )?[A-Z][A-Za-z' ]+?|Committee of Claims|"
                       r"Committee of Ways and Means)\s*,?\s+(?:submitted|made|reported|presented|asked)", re.I)
MEMBER_REPORT = re.compile(r"\bMr\.\s+[^.,]{1,40}(?:,\s*of\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)?\s*,?\s*(?:from\s+the\s+[^,]{3,80},\s*)?"
                           r"(?:submitted|made|reported|presented|asked)[^.:]{0,60}?(?:report|resolution|memorial|views|bill)s?\s*[.:]?", re.I)
REFERRED = re.compile(r"(?:The\s+)?(?P<committee>(?:Select |Joint |Special )?Committee (?:on|of) (?:the )?[A-Z][A-Za-z' ]+?|(?:Military|Naval|Judiciary) Committee)\s*,?\s*(?:to (?:whom|which) (?:was|were|had been|have been|has been) referred|having had under (?:their )?consideration|have had under consideration|who were instructed to inquire into|instructed to inquire into|having examined)\s+"
                      r"(?P<subject>.{8,400}?)(?:\s*,?\s+(?:have|has|having|beg|ask|respectfully|report|reports|reported|submit|submitted|made|would|now|and after|after|together)\b|(?<![A-Z])(?<!Mr)(?<!Jr)(?<!Sr)(?<!Co)(?<!St)(?<!No)(?<!Mrs)(?<!Rev)\s*\.\s|\.\.|$)", re.I | re.S)
FORM = re.compile(r"\b(?P<form>(?:Annual\s+)?(?:Letter|Message|Memorial|Petition|Report|Reports|Resolutions?|Joint resolution|Concurrent resolution|"
                  r"Communication|Statement|Testimony|Views of the minority|Minority report|Estimates?|Copy|Correspondence|Papers|Documents|"
                  r"Proceedings|Remonstrance|Address|Treaty|Agreement)\s+(?:of|from|in|on|relating|relative|respecting|concerning|to|with|transmitting|communicating|submitting|made|taken|between)\b)", re.I)
TRUNCATED = re.compile(r"\s*\.\.+\s*$")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def squash(text: str) -> str:
    text = text.replace("¬\n", "").replace("¬", "")
    return re.sub(r"\s+", " ", text).strip()


def strip_end(text: str) -> str:
    text = squash(text)
    text = TRUNCATED.sub("", text)
    return text.strip(" .;:,-—–")


def tidy_name(text: str) -> str:
    """'Hosea Neale -- widow of' -> 'Hosea Neale, widow of'."""
    text = re.sub(r"\s*(?:--|—)\s*", ", ", text)
    return strip_end(text)


def strip_actions(text: str) -> tuple[str, list[str]]:
    """Takes the clerk's dates and actions out of a listing title. Returns what is left and the dates found."""
    dates = re.findall(DATE, text)
    # A date and the action sentence after it, up to the next sentence that is not an action.
    pattern = re.compile(rf"(?:^|(?<=[\s.]))(?:{DATE})\s*[.,]?\s*(?:(?:--|—|-)\s*)?(?P<rest>(?:(?!{DATE})(?:Mr\.|Messrs\.|Mrs\.|No\.|\b[A-Z]\.|[^.]))*?(?:\.(?=\s|$)|$|(?={DATE})))?", re.I)
    out, position = [], 0
    for match in pattern.finditer(text):
        rest = match.group("rest") or ""
        acted = bool(rest.strip(" .") and ACTION_WORDS.search(rest) and not re.match(r"\s*(?:Mr\.|Messrs\.|The )", rest))
        at_end = not text[match.end():].strip(" .;:-")
        leads = not text[:match.start()].strip(" .,;:-") or bool(re.match(r"\s*(?:Mr\.|Messrs\.|The |\(|\[|--|—)", rest + text[match.end():]))
        if acted:
            out.append(text[position:match.start()])
            position = match.end()
            # The action may run on past its first period: "Read, and laid upon the table. Ordered to be printed."
            while True:
                more = re.match(r"\s*(?:--\s*)?([A-Z][^.]{0,80}?(?:printed|table|Calendar|referred)[^.]{0,80}\.)", text[position:])
                if not more or re.match(r"\s*(?:Mr\.|The |Letter|Message|Memorial)", text[position:]):
                    break
                position += more.end()
        elif (at_end and not rest.strip(" .")) or leads:
            # A bare date, or one that opens the clerk's line before "Mr. X, from the Committee ...": the date alone goes.
            out.append(text[position:match.start()])
            position = match.start() + len(match.group(0)) - len(rest)
            position += len(rest) - len(rest.lstrip(" .,"))
    out.append(text[position:])
    left = squash(" ".join(out))
    # Clerk's lines with no date before them.
    left = re.sub(r"(?:^|(?<=\.\s))(?:--\s*)?(?:Ordered to be printed|Laid on the table(?: and ordered to be printed)?|Read,? and laid upon the table|"
                  r"Referred to the [^.]{3,90}? and ordered to be printed|Committed to (?:a|the) Committee of the Whole House[^.]{0,80}?ordered to be printed|"
                  r"Referred to the House Calendar and ordered to be printed|Recommitted to the [^.]{3,90}? and ordered to be printed)\.?", "", left)
    return squash(left), dates


def committee_name(text: str) -> str:
    text = squash(text).strip(" ,.")
    text = re.sub(r"^(?:the\s+)", "", text, flags=re.I)
    text = re.sub(r"\s+(?:and|to)$", "", text)
    words = text.split()
    # Capitalize as the printed name ("Committee on Indian Affairs"), keeping small words small.
    small = {"on", "of", "the", "and", "for", "in", "to"}
    named = " ".join(word if (index and word.lower() in small) else (word[0].upper() + word[1:].lower() if word.isupper() and len(word) > 1 else word[0].upper() + word[1:])
                     for index, word in enumerate(words))
    return re.sub(r"\bCommittee Of\b", "Committee of", named)


def fix_bills(text: str) -> str:
    for pattern, replacement in BILL_FIXES:
        text = pattern.sub(replacement, text)
    return text


def subject_from_referral(subject: str) -> str:
    subject = fix_bills(strip_end(subject))
    if re.match(r"^(?:the\s+)?(?:above|said|same|foregoing|accompanying|annexed|within)\b", subject, re.I):
        return ""
    subject = re.sub(r"^(?:the|a|an)\s+", "", subject, flags=re.I)
    subject = re.sub(r"\s*\(\s*([SH]\.\s*R?\.?\s*(?:No\.\s*)?\d+)\s*\)", r" (\1)", subject)
    return subject[0].upper() + subject[1:] if subject else subject


def bill_name(text: str) -> str:
    text = squash(text).strip(" .")
    text = re.sub(r"^(?:the\s+)?(?:bill|joint resolution|resolution)\s+", lambda match: match.group(0), text, flags=re.I)
    return text


def parse_listing(title: str) -> dict:
    """What a listing title says: its subject (caption), its form line, committee, bill and the paper referred."""
    found: dict = {"bills": [], "committee": "", "subject": "", "form": "", "member_report": False, "resolution": ""}
    text = nfc(squash(title))
    text = CHAMBER_HEAD.sub("", text)
    text = re.sub(r"[.,]?\s*Being (?:a )?part of the message and documents communicated.*$", "", text, flags=re.I)
    text = re.sub(r"^Report\s*:\s*", "", text)
    for match in ACCOMPANY.finditer(text):
        found["bills"].append(bill_name(match.group(1) or match.group(2)))
    text = ACCOMPANY.sub(" ", text)
    text, found["dates"] = strip_actions(text)
    text = re.sub(r"\.?\s*In (?:the )?Senate of the United States[,.]?\s*$", "", text)
    text = re.sub(r"\s*[;,]\s*which (?:was|were) read.*$", "", text, flags=re.I)
    resolved = re.search(r"\bsubmitted the following (?:resolution|motion)s?(?: for consideration)?\s*[:.]?\s*(Resolved,?.*)$", text, re.I)
    if resolved:
        found["resolution"] = strip_end(resolved.group(1))
        text = text[:resolved.start()]
        text = re.sub(r"Mr\.\s+[A-Z][^.]{0,40}?$", "", text.strip())
    text = PRESENTED.sub("", text)
    text = text[:1].upper() + text[1:]
    bill = re.search(r"\breported a bill,?\s*[\"“](.+?)[,.]?[\"”]", text)
    if bill:
        found["subject"] = f"Bill \u201c{bill.group(1)}\u201d"
        text = text[:bill.start()]
    committee = COMMITTEE.search(text)
    if committee:
        found["committee"] = committee_name(committee.group("committee"))
    referral = REFERRED.search(text)
    if referral:
        found["committee"] = found["committee"] or committee_name(referral.group("committee"))
        found["subject"] = subject_from_referral(referral.group("subject"))
        text = text[:referral.start()]
        text = re.sub(r"Mr\.\s+[A-Z][^.]{0,40}?,?\s*from(?:\s+the)?\s*$", "", text.strip())
    member = MEMBER_REPORT.search(text)
    if member:
        found["member_report"] = True
        text = (text[:member.start()] + " " + text[member.end():]).strip()
    text = TRUNCATED.sub("", squash(text)).strip(" .")
    form = FORM.search(text)
    if form and form.start() == 0:
        found["form"] = strip_end(text)
    elif form and text[:form.start()].rstrip().endswith((".", ":")):
        found["caption"] = tidy_name(text[:form.start()])
        found["form"] = strip_end(text[form.start():])
    elif text:
        found["caption"] = tidy_name(text)
    return found


# --- the title page -------------------------------------------------------------------------------------------------

def title_page(text: str) -> str:
    """The first page of a document's text, or its first 4,000 characters when pages are not marked."""
    first = text.split("\f", 1)[0]
    return first[:6000] if first.strip() else text[:6000]


def caps_caption(page: str) -> str:
    """The caption printed in capitals between the heading ('Ex. Doc. No. 34.') and the form line or the date."""
    lines = [line.strip() for line in page.splitlines()]
    caption, started = [], False
    for line in lines[:60]:
        if not line:
            continue
        bare = re.sub(r"[^A-Za-z]", "", line)
        if re.search(r"Congress|Session|HOUSE OF|SENATE|Doc\b|Rep\.|Report\s*$|No\.\s*\d|Ho\. of Reps|Mis\.", line, re.I) and not started and len(bare) < 40:
            continue
        if re.match(r"^(LETTER|MESSAGE|MEMORIAL|PETITION|REPORT|RESOLUTION|IN THE SENATE|IN THE HOUSE|Mr\.|\[|\()", line) or re.search(DATE, line):
            break
        if bare and sum(ch.isupper() for ch in bare) / len(bare) > 0.8 and len(bare) >= 3:
            caption.append(line)
            started = True
        elif started:
            break
    return tidy_name(" ".join(caption)) if caption else ""


OCR_WORDS = {"OE": "OF", "OP": "OF", "PROM": "FROM", "FKOM": "FROM", "FBOM": "FROM", "LETTEE": "LETTER", "LETTEK": "LETTER", "LETTEB": "LETTER",
             "LBTTEU": "LETTER", "MESSAGB": "MESSAGE", "TIIE": "THE", "THK": "THE", "TIIE,": "THE", "INTEEIOR": "INTERIOR", "INTEBIOR": "INTERIOR"}


def form_from_page(page: str) -> str:
    """The form line's head, 'LETTER FROM THE SECRETARY OF THE INTERIOR', as 'Letter from the Secretary of the Interior'.
    Only the head is taken: what follows it ('transmitting ...') is printed in mixed case that the OCR and the casing
    rules cannot be trusted to keep, and the listing's title already carries it."""
    from wordfreq import zipf_frequency
    lines = [line.strip() for line in page.splitlines() if line.strip()][:60]
    joined = " ".join(" ".join(OCR_WORDS.get(word, word) for word in line.split()) for line in lines)
    match = re.search(r"\b(LETTERS?|MESSAGES?|MEMORIALS?|PETITIONS?|COMMUNICATION|REPORT|STATEMENT|RESOLUTIONS?)\s+(OF|FROM)\s+((?:THE\s+)?[A-Z][A-Z .,'&-]{3,120}?)"
                      r"(?=\s*(?:,|\.|TRANSMITTING|COMMUNICATING|SUBMITTING|ASKING|RELATIVE|IN RELATION|IN RESPONSE|IN ANSWER|IN COMPLIANCE|RECOMMENDING|"
                      r"PRAYING|REQUESTING|REPORTING|RELATING|CONCERNING|REGARDING|RESPECTING|ON THE|WITH|FOR|TO THE|[a-z]|$))", joined)
    if not match:
        return ""
    head = squash(f"{match.group(1)} {match.group(2)} {match.group(3)}").strip(" ,.")
    if re.search(r"(?:\b[A-Z]|\bMRS?|\bST)$", head, re.I):
        return ""  # cut at an initial: "PETITION FROM CHARLES F."
    words = re.findall(r"[A-Za-z']+", head)
    if len(words) < 3 or any(zipf_frequency(word.lower(), "en") < 2.0 for word in words):
        return ""
    titled = title_case(head)
    return titled[:1] + titled[1:]


def sentence_case(text: str) -> str:
    """'LETTER FROM THE SECRETARY OF THE INTERIOR, ASKING An appropriation' -> 'Letter from the Secretary of the Interior, asking an appropriation'."""
    words = text.split()
    titled = {"secretary", "interior", "war", "treasury", "navy", "president", "united", "states", "commissioner", "indian", "indians",
              "affairs", "attorney", "general", "postmaster", "senate", "house", "representatives", "congress", "committee", "court",
              "claims", "land", "office", "legislature", "territory", "state", "governor", "acting"}
    out = []
    for index, word in enumerate(words):
        bare = re.sub(r"[^A-Za-z]", "", word)
        if bare.isupper() and len(bare) > 1:
            lowered = word.lower()
            word = lowered[0].upper() + lowered[1:] if index == 0 or bare.lower() in titled else lowered
        out.append(word)
    return " ".join(out)


def parse_page(text: str) -> dict:
    page = title_page(text)
    flat = squash(page)
    found: dict = {"caption": caps_caption(page), "form": form_from_page(page), "bills": [], "committee": "", "subject": ""}
    for match in ACCOMPANY.finditer(flat):
        found["bills"].append(bill_name(match.group(1) or match.group(2)))
    committee = COMMITTEE.search(flat)
    if committee:
        found["committee"] = committee_name(committee.group("committee"))
    referral = REFERRED.search(flat)
    if referral:
        found["committee"] = found["committee"] or committee_name(referral.group("committee"))
        found["subject"] = subject_from_referral(referral.group("subject"))
    return found


# --- putting a title together ---------------------------------------------------------------------------------------

def readable(text: str) -> bool:
    """Whether OCR text is good enough to stand in a title: most of its words are words."""
    if re.fullmatch(r"(?:Mrs?\.\s+)?(?:[A-Z]\.\s*){1,3}(?:Mc|Mac|O')?[A-Z][a-z]+\.?", text.strip()):
        return True
    words = re.findall(r"[A-Za-z]{2,}", text)
    if not words or (len(words) == 1 and len(words[0]) < 5):
        return False
    odd = sum(1 for word in words if not re.fullmatch(r"[A-Z]?[a-z]+|[A-Z]+|(?:Mc|Mac|O|De|La|Van)?[A-Z][a-z]+", word))
    return odd / len(words) < 0.25 and not re.search(r"[|^~{}<>]|\b[bcdfghjklmnpqrstvwxz]{4,}\b", text, re.I)


def document_type(title: str, genre: str, listing: dict, page: dict) -> str:
    text = " ".join([title, listing.get("form", ""), page.get("form", ""), listing.get("caption", ""), page.get("caption", "")]).lower()
    genre = (genre or "").lower()
    officer = (r"(?:acting |assistant |first |second |third |fourth )?(?:secretary|commissioner|attorney|postmaster|comptroller|auditor|register|"
               r"treasurer|chief|surgeon|quartermaster|adjutant|paymaster|director|librarian|public printer|governor|superintendent|clerk|"
               r"general|board|engineer|agent|inspector|solicitor|judge advocate)")
    rules = [
        ("annual-report", r"\bannual report\b|being part of the message and documents|message of the president of the united states,? (?:and|with) (?:the )?accompanying documents|"
                          r"report of the (?:secretary|commissioner|postmaster|attorney|board|director|superintendent|chief|governor)[^,.:]*?(?:,| for)\s*(?:volume|vol\.|part|for the (?:fiscal )?year|for \d{4})|"
                          r"reports? of the department of|report of the secretary of [a-z ]+(?:,| -) volume"),
        ("presidential-message", r"\b(?:message|communication)s? (?:from|of) the president\b|\bpresident's message\b|\bveto message\b"),
        ("testimony", r"\btestimony\b|\bhearings?\b|evidence taken|\bdepositions?\b"),
        ("legislature-memorial", r"\b(?:joint |concurrent )?(?:memorial|resolutions?|remonstrance|petition)s?,? (?:and [a-z ]+ )?(?:of|from) the (?:legislat|general assembly|legislative assembly|state of)|"
                                 r"legislature of [a-z ]+, (?:praying|asking|memorializing|in relation|relative|requesting)"),
        ("memorial-or-petition", r"^(?:the )?(?:memorials?|petitions?|remonstrances?|protests?|appeal)\b|\b(?:memorials?|petitions?|remonstrances?|protests?|appeal) (?:of|from|on behalf)\b|"
                                 r"\bmemorial in behalf\b|resolutions? (?:adopted|passed) by (?:the )?[a-z .]*(?:council|tribe|nation|convention|meeting|citizens|association|band)"),
    ]
    letter = re.search(rf"\b(?:letters?|communications?) (?:from|of) (?:the )?{officer}", text)
    for kind, pattern in rules:
        found = re.search(pattern, text)
        if not found:
            continue
        if kind == "memorial-or-petition" and (("report" in genre and "executive" not in genre and re.search(r": report of the", text)) or (letter and letter.start() < found.start())):
            continue
        return kind
    if "report" in genre and "executive" not in genre:
        return "resolution" if listing.get("resolution") else "committee-report"
    rules = [
        ("resolution", r"^(?:joint |concurrent )?resolution\b|^resolved\b|\b(?:joint|concurrent) resolution\b"),
        ("reference", r"\bcompilation\b|\bdigest\b|\bofficial register\b|\bcongressional directory\b|\blaws and treaties\b|treaties and conventions|"
                      r"\bstatutes at large\b|\bindex to\b|\bcatalogue?\b|\bhandbook\b"),
        ("financial-statement", r"\b(?:estimates?|statements? (?:of|showing)|accounts? (?:of|rendered)|expenditures|appropriations made|receipts|judgments (?:rendered|of)|deficienc|"
                                r"contingent (?:fund|expenses)|disbursements?)\b"),
        ("executive-letter", rf"\b(?:letters?|communications?) (?:from|of) (?:the )?{officer}"),
        ("study", r"\bbulletin\b|\bethnolog|\bgeolog|\bexploration|\breconnaissance|\bcruise\b|\bexpedition\b|\bsurvey of\b|\bnatural history\b|"
                  r"\bantiquities\b|\bmound|\barchaeolog|, by [a-z]\.? ?[a-z]"),
        ("executive-report", rf"\breports? (?:from|of|made by) (?:the )?{officer}|\bextract from\b.*\breport\b|\breport of the [a-z ]*commission"),
        ("treaty-papers", r"\btreaty\b|\barticles of (?:agreement|convention)\b|\bagreements? (?:with|between|made)\b"),
        ("roll-or-list", r"\b(?:census|rolls?|list of|register of|names of)\b"),
        ("executive-report", r"^report\b|\breport (?:of|from|on|made)\b|\bsurvey\b|\bcommission\b"),
        ("bill", r"\bbill\b|\ban act\b"),
        ("correspondence", r"\b(?:correspondence|letters?|papers|documents|copies|communications?)\b"),
    ]
    for kind, pattern in rules:
        if re.search(pattern, text):
            if kind == "financial-statement" and re.search(rf"\b(?:letters?|communications?) (?:from|of) (?:the )?{officer}", text) and re.search(r"\breport\b", text) and not re.search(r"estimate", text):
                return "executive-letter"
            return kind
    return "other"


def committee_form(committee: str, minority: bool = False) -> str:
    return ("Views of the minority of the " if minority else "Report of the ") + committee


def title_case(text: str) -> str:
    """'OTTAWA INDIANS OF KANSAS' -> 'Ottawa Indians of Kansas'."""
    small = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with", "upon"}
    words = text.lower().split()
    return " ".join(word if (index and word in small) else word[:1].upper() + word[1:] for index, word in enumerate(words))


def good_caption(caption: str) -> bool:
    """Whether capitals read off a title page are a caption, not the volume's title page lines or OCR noise."""
    if not (8 <= len(caption) <= 200) or not readable(caption):
        return False
    if re.match(r"^(?:OF|THE BOARD|AND|IN THE|LETTER|MESSAGE|REPORT|ANNUAL|MEMORIAL|TO THE|FOR THE)\b", caption, re.I):
        return False
    return not re.search(r"WASHINGTON|GOVERNMENT PRINTING|CONGRESS|SESSION|DOCUMENT|\bVOL\b|VOLUME|PART [IVX]+\b", caption, re.I)


PLACEHOLDER = re.compile(r"(?:Senate|House) (?:Bill|bill|Resolution|resolution) \d+|Senate|House|Report|Rep\.?|Bill|Message|Letter|"
                         r"In (?:the )?(?:Senate|House)[^:]*:?|Report of (?:the )?Committee(?: on [A-Za-z ]+)?", re.I)


CLERICAL = re.compile(rf"^(?:Mr\.\s|with (?:Senate|House|Bill)|In (?:the )?Senate|Documents:|Senate Chamber|{MONTH}\s+\d|from the Committee\b)|ordered to be printed|laid on the table|"
                      r"--\s*(?:Read|Received)|\bSir\s*:|:\s*Report of the Committee[^:]*\bBe$|transmitting an?:", re.I)


LISTED_AS = re.compile(r"Title written by scripts/law/serial_set_titles\.py[^\n]*?; listed as \"(?P<title>[^\n]*)\"\.$")


def listing_title(record: dict) -> str:
    """The title the record's listing gave it: the record's own title, or, once this script has renamed it, the
    listing's title its notes keep, so a second run reads the listing again rather than its own title."""
    kept = LISTED_AS.search(record.get("notes", "") or "")
    return kept.group("title") if kept else record["citation"].get("title", "")


def build(record: dict, text: str | None) -> dict:
    citation = record["citation"]
    old = squash(listing_title(record))
    genre = citation.get("genre", "")
    listing = parse_listing(old)
    page = parse_page(text) if text else {"caption": "", "form": "", "bills": [], "committee": "", "subject": ""}
    page["caption"] = title_case(page["caption"]) if good_caption(page["caption"]) else ""
    for key in ("form", "subject"):
        if page.get(key) and not readable(page[key]):
            page[key] = ""
    committee = listing["committee"] or page["committee"]
    bills = list(dict.fromkeys(listing["bills"] + page["bills"]))
    minority = bool(re.search(r"views of the minority|minority report", old, re.I))
    is_report = ("report" in genre.lower() and "executive" not in genre.lower()) or listing["member_report"] or bool(listing["committee"] and listing["subject"])
    caption = listing.get("caption", "")
    if caption and PLACEHOLDER.fullmatch(caption):
        caption = ""
    method = "listing"
    subject = caption or listing["subject"] or listing["resolution"]
    form = listing["form"]
    if not subject and not form:
        subject = page["subject"] or page["caption"]
        method = "title-page" if subject else method
    if (not form and not is_report and page["form"] and page["form"][:30].lower() not in (subject or "").lower()
            and not re.search(r"\b(?:annual report|reports? of|letters?|messages?|memorials?|petitions?|statements?|communications?|protests?)\b", subject or "", re.I)):
        form, method = page["form"], "title-page"
    if is_report and not form and committee:
        form = committee_form(committee, minority)
    if subject and form:
        title = f"{subject}: {form[0].upper() + form[1:]}"
    else:
        title = subject or form
    title = strip_end(fix_bills(title) if method == "title-page" else title)
    if not title or len(title) < 6 or not readable(title) or PLACEHOLDER.fullmatch(title):
        title, method = "", "needs-reader"
    elif CLERICAL.search(title):
        title, method = "", "needs-reader"  # the clerk's lines are still in it: a reader names it
    elif subject and PLACEHOLDER.fullmatch(fix_bills(subject)):
        method = "needs-reader"  # "Senate bill 205: Report of the Committee on Indian Affairs" says what kind, not what about
    kind = document_type(title or old, genre, listing, page)
    if is_report and kind not in ("committee-report", "resolution"):
        kind = "committee-report"
    return {"key": record["key"], "old_title": old, "title": title or old, "method": method, "document_type": kind,
            "committee": committee, "bills": bills, "has_text": bool(text)}


# --- steps ----------------------------------------------------------------------------------------------------------

def collection_records() -> list[tuple[Path, dict]]:
    """The records the site's Serial Set collection lists (collections.ts isEarlySerialSet)."""
    found = []
    for path in sorted(SOURCES.glob("*/*.yaml")):
        text = path.read_text(encoding="utf-8")
        if "congressional-document" not in text:
            continue
        record = yaml.load(text, Loader=LOADER) or {}
        if record.get("kind") != "congressional-document":
            continue
        issued = ((record.get("citation") or {}).get("issued") or {}).get("date-parts") or [[None]]
        year = issued[0][0] if issued and issued[0] else None
        package = str((record.get("legislative") or {}).get("govinfo_package", ""))
        if "serial-set" in (record.get("topics") or []) or (package.startswith("SERIALSET-") and isinstance(year, int) and year < 1900):
            found.append((path, record))
    return found


def heads(args: argparse.Namespace) -> None:
    import capture_index
    import mirror_captures
    work = Path(args.work)
    (work / "heads").mkdir(parents=True, exist_ok=True)
    records = collection_records()
    files = {(record.get("file") or {}).get("storage_key"): record["key"] for _, record in records if record.get("file")}
    texts = {row["derived_from"]: row["key"] for row in capture_index.read_rows() if row["derived_from"] in files and row["media_type"].startswith("text/plain")}
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()

    def one(scan: str) -> None:
        out = work / "heads" / f"{files[scan]}.txt"
        if out.exists():
            return
        body = s3.get_object(Bucket=bucket, Key=texts[scan], Range=f"bytes=0-{HEAD_BYTES}")["Body"].read()
        out.write_text(body.decode("utf-8", errors="replace"), encoding="utf-8")

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, texts))
    print(f"{len(texts)} title pages of {len(records)} records", file=sys.stderr)


def titles(args: argparse.Namespace) -> None:
    work = Path(args.work)
    rows = []
    for _, record in collection_records():
        head = work / "heads" / f"{record['key']}.txt"
        rows.append(build(record, head.read_text(encoding="utf-8") if head.exists() else None))
    rows.sort(key=lambda row: row["key"])
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["key", "title", "document_type", "method", "committee", "bills", "listing_title"])
        for row in rows:
            writer.writerow([row["key"], row["title"], row["document_type"], row["method"], row["committee"], "; ".join(row["bills"]), row["old_title"]])
    counts = collections.Counter(row["method"] for row in rows)
    kinds = collections.Counter(row["document_type"] for row in rows)
    print(f"{len(rows)} documents: " + ", ".join(f"{count} {name}" for name, count in counts.most_common()), file=sys.stderr)
    print("types: " + ", ".join(f"{count} {name}" for name, count in kinds.most_common()), file=sys.stderr)


def records(args: argparse.Namespace) -> None:
    with OUT.open(encoding="utf-8") as handle:
        table = {row["key"]: row for row in csv.DictReader(handle)}
    model_titles: dict[str, str] = {}
    if MODEL_TITLES.exists():
        with MODEL_TITLES.open(encoding="utf-8") as handle:
            model_titles = {row["key"]: nfc(row["title"]) for row in csv.DictReader(handle)}
    changed = 0
    for path, record in collection_records():
        row = table.get(record["key"])
        if not row:
            continue
        before = yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))
        citation = record["citation"]
        legislative = record.setdefault("legislative", {})
        # A title the script could not write keeps the listing's title, also where an earlier run had renamed it. A
        # model's title checked against the document (research/serial-set/model-titles.csv) stands, with its own note.
        checked = model_titles.get(record["key"])
        title = checked or nfc(row["listing_title"] if row["method"] == "needs-reader" else row["title"])
        if title != citation.get("title"):
            citation["title"] = title
        legislative["document_type"] = row["document_type"]
        if row["committee"] and not legislative.get("committees"):
            legislative["committees"] = [row["committee"]]
        if row["bills"] and not legislative.get("bills"):
            legislative["bills"] = [nfc(bill) for bill in row["bills"].split("; ") if bill]
        # The sentence this script writes always ends the notes, so a rerun takes off everything from its start: a
        # listing title can itself hold quotes and full stops, which a shorter match would cut in two.
        # A rerun keeps the day the sentence was first written, so it changes nothing that has not changed.
        notes = record.get("notes", "") or ""
        written = re.search(r"Title written by scripts/law/serial_set_titles\.py from .*? \(([A-Z][a-z]+\.? \d{1,2}, \d{4})\); listed as", notes, flags=re.S)
        notes = re.sub(r"\s*(Title written by scripts/law/serial_set_titles\.py|" + re.escape(MODEL_NOTE) + r").*\Z", "", notes, flags=re.S)
        listed = nfc(row["listing_title"])
        if checked:
            notes = (notes + " " + f"{MODEL_NOTE}; listed as \"{listed}\".").strip()
        elif row["method"] != "needs-reader" and row["title"] != row["listing_title"]:
            where = "the document's title page" if row["method"] == "title-page" else "its listing's title, with the clerk's dates and actions taken out"
            day = written.group(1) if written else DAY
            notes = (notes + " " + f"Title written by {SCRIPT} from {where} ({day}); listed as \"{listed}\".").strip()
        if notes:
            record["notes"] = notes
        else:
            record.pop("notes", None)
        after = yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))
        if after != before:
            path.write_text(after, encoding="utf-8")
            changed += 1
    print(f"{changed} records changed", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    step = steps.add_parser("heads")
    step.add_argument("--work", required=True)
    step.add_argument("--workers", type=int, default=32)
    step = steps.add_parser("titles")
    step.add_argument("--work", required=True)
    steps.add_parser("records")
    args = parser.parse_args()
    {"heads": heads, "titles": titles, "records": records}[args.step](args)


if __name__ == "__main__":
    main()
