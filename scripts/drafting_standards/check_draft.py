#!/usr/bin/env python3
"""Test a draft section of the model code against the drafting standards (content/drafting-standards/standards.yaml).

Each finding names the rule it breaks. A FAIL means the draft does not meet the standard. A READ means a script cannot settle the question: a reader must answer it, and the draft fails if the answer is wrong. The script never passes a draft by itself; it only finds what a script can find.

Usage:
  python3 check_draft.py SECTION.md [SECTION.md ...]   a draft in the repository's provision format
  python3 check_draft.py --prose FILE.txt              wording rules only, for other people's laws
  --grammar FOLDER   also run LanguageTool, unpacked in FOLDER (needs Java)
  --summary          counts by rule, not each finding
"""
import argparse
import collections
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

LONGEST_SENTENCE = 40   # words, rule 2.4
AVERAGE_SENTENCE = 25   # words, rule 2.4
MOST_SUBSECTIONS = 10   # rule 5.6, except in a list of definitions
LONGEST_UNIT = 100      # words in one numbered unit, rule 5.6
LONGEST_HEADING = 8     # words, rule 5.2

PARTICIPLE = r"(?:\w+ed|given|made|held|sent|paid|kept|taken|done|known|shown|read|heard|chosen|written|brought|set|found|sworn|told|borne|drawn)"

# Verbs that only a person can do. "The keeper must lock" states a duty; "the notice must state" states what a paper contains.
ACT = r"(?:act|allow|answer|appoint|appear|ask|assign|attend|bring|check|clean|close|collect|convene|cooperate|decide|deliver|designate|disclose|dismiss|ensure|enter|establish|explain|file|follow|furnish|give|grant|hear|hire|hold|inform|inspect|issue|keep|leave|lend|lock|log|mail|maintain|make|meet|notify|obey|obtain|offer|open|order|pay|post|prepare|preserve|produce|protect|provide|publish|read|record|refer|refuse|register|remove|repair|report|return|review|schedule|select|send|serve|sign|stop|submit|take|tell|transfer|translate|treat|try|wait|write)"

FAIL = [
    ("1.1", r"\bmust (?!not\b)(?!be (?:at least|under|a|an|the)\b)" + ACT + r"\b", "use \"shall\" for a duty; keep \"must\" for a condition or requirement"),
    ("1.2", r"\b(?:may|must|can) not\b|\bcannot\b", "use \"shall not\""),
    ("1.2", r"\b(no|neither) (person|party|one|member|court|\w+) (shall|may|must|can)\b", "say who is barred from acting: \"A person shall not\""),
    ("1.3", r"\b(is|are) (?:hereby )?(authorized|empowered|permitted|allowed) to\b|\b(has|have) the (?:power|authority|right|discretion) to\b|\b(can|could|might)\b(?! opener)", "use \"may\""),
    ("1.4", r"\b(should|ought|would)\b|\b(is|are) (?:required|obligated|obliged) to\b|\b(has|have) (?:the|a) (?:duty|responsibility|obligation) to\b|\b(is|are) responsible for\b|\b(is|are) to (?:be )?\w+", "use \"shall\""),
    ("1.4", r"(?<!a )(?<!the )(?<!last )(?<!free )\bwill\b", "use \"shall\" for a duty or the present tense for an effect"),
    ("1.5", r"\b(?:shall|must) be (?:deemed |considered )?(?:void|effective|valid|invalid|known|deemed|considered|construed|final|binding|confidential|eligible|liable|entitled|guilty)\b|\bshall (?:mean|have|apply|constitute|include|consist|take effect|become)\b|\bshall be (?!" + PARTICIPLE + r"\b)", "state the law in the present tense (\"is void\", \"means\", \"applies\") or, for a condition, use \"must be\""),
    ("2.1", r"\b(?:shall|must|may)(?: not)? be " + PARTICIPLE + r"\b(?: \w+){0,6}? by (?:the|a|an|each) \w+", "make the actor the subject"),
    ("2.5", r"\bnot (?:un|in|dis)(?:reasonable|lawful|able|willing|consistent|valid|eligible|qualified)\w*|\bnot (?:less|more|fewer|greater) than\b|\bno (?:less|more|fewer) than\b", "say it in the positive: \"at least\", \"at most\", \"10 or more\""),
    ("2.6", r"\bprovided,? (?:however,? )?that\b|\bprovided,? however\b|\bnotwithstanding\b|\bwithout prejudice to\b|\bexcept(?:ing)? (?:that|insofar)\b", "use \"if\", \"unless\" or, at the start, \"Except as provided in subsection (x)\""),
    ("2.7", r"\b(he|she|him|her|his|hers|himself|herself|s/he)\b", "repeat the noun"),
    ("2.9", r"\b(?:shall|must|may)(?: not)?(?:,|(?: \w+ly| also| then| always| never| still| only| first) )", "put nothing between \"shall\", \"must\" or \"may\" and the verb"),
    ("3.2", r"\b(aforesaid|aforementioned|abovementioned|hereby|herein\w*|hereof|hereto\w*|hereunder|hereinafter|thereof|therein|thereto|thereunder|therefor|thereafter|thereupon|whereas|wherein|whereby|whereupon|whatsoever|whomsoever|witnesseth|forthwith|heretofore|henceforth|hitherto|duly|deem(?:s|ed)?|pursuant|viz)\b", "use a plain word"),
    ("3.2", r"\b(inter alia|prima facie|pro se|sua sponte|ex parte|in camera|de novo|bona fide|mutatis mutandis|per se|ab initio|pro rata|per annum|per diem|et seq|ipso facto|e\.g\.|i\.e\.|etc\.?)(?!\w)", "use English"),
    ("3.2", r"\bsaid (?!(?:that|the|an?|it|they|so|there|here|in|at|by|of|on|to|or|and|only|about|during|before|after|when|if|is|was|can|cannot|may|shall|must)\b)(?=[a-z]+\b)|\bsame\b(?= (?:is|are|shall|must|may)\b)|(?<!no )\bsuch (?!as\b|an?\b)(?=\w)", "use \"the\", \"a\" or \"that\""),
    ("3.3", r"\b(null and void|force and effect|each and every|any and all|sole and exclusive|full and complete|cease and desist|terms and conditions|rules and regulations|due and payable|made and entered into|over and above|if and when|unless and until|fail,? refuse|means and includes|by and between|authori[sz]e and empower|aid and abet|true and correct|final and binding|have and hold|save and except|assist and facilitate|heal and restore)\b", "keep one of the words"),
    ("3.4", r"\band/or\b|\b(?!w/)[a-z]{2,}/[a-z]{2,}\b", "say \"A, B, or both\""),
    ("3.5", r"\b(in order to|in the event(?: that| of)|for the purpose of|for purposes of|with respect to|with regard to|in regard to|in relation to|in connection with|in accordance with|on the part of|at such time as|during such time as|until such time as|prior to|subsequent to|by means of|by virtue of|by reason of|in lieu of|a number of|the provisions of|the fact that|adequate number of|in the manner in which|at the time of|for the duration of|due to the fact|as well as|utili[sz]\w+|commenc\w+|terminat(?:e|es|ed|ing)\b|effectuat\w+|endeavou?r\w*|furnish\w*|ascertain\w*|necessitat\w+|facilitat\w+)\b", "use the short word"),
    ("3.5", r"\b(?:make|makes|made|give|gives|conduct|conducts|perform|performs|provide|provides|reach|reaches) (?:a |an |the )?(determination|decision|recommendation|payment|appointment|investigation|review|notification|assessment|consideration|referral|conclusion|assistance)\b", "use the verb: \"decide\", \"pay\", \"appoint\""),
    ("3.7", r"(?<![,\s])(?<!decide)(?<!decides)(?<!choose)(?<!chooses)(?<!say)(?<!says)(?<!state)(?<!states)(?<!know)(?<!knows)(?<!determines)(?<!determine) which\b(?<!and which)(?<!in which)(?<!on which)(?<!of which)(?<!to which)(?<!for which)(?<!by which)(?<!under which)(?<!with which)(?<!from which)(?<!at which)(?<!after which)(?<!during which)(?<!about which)(?<!over which)(?<!without which)(?<!through which)(?<!within which)(?<!into which)", "use \"that\", or set the clause off with a comma"),
    ("3.9", r"\b(?:victim\w*|offenders?|perpetrators?)\b", "name the person's part, such as \"the person harmed\" or \"the person accused\""),
    ("4.1", r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|\w+teen|\w+ty|hundred)\s*\(\$?\d[\d,]*\)", "write the number once"),
    ("4.1", r"(?<![\d$§.,\-/(])(?<!hapter )(?<!ection )(?<!ections )(?<!art )(?<!itle )(?<!ivision )(?<!rticle )(?<!ote )(?<!uary )(?<!arch )(?<!pril )(?<!May )(?<!June )(?<!July )(?<!gust )(?<!mber )(?<!ober )\b[1-9]\b(?![\d,.\-/)%])(?! (?:and \d|or \d|to \d|percent|U\.S\.C\.|C\.F\.R\.|a\.m\.|p\.m\.|[AP]\.?M))(?=\s[a-z])", "write one to nine in words"),
    ("4.1", r"\b(?:eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|(?<!one )hundred)\b", "use numerals for 10 and above"),
    ("4.1", r"(?:^|(?<=[.:;] ))\d[\d,]* (?=[a-z])", "do not begin a sentence with a numeral"),
    ("4.2", r"\bwithin (?:\w+|\d+) (?:\(\d+\) )?(?:\w+ )?(?:hours?|days?|weeks?|months?|years?)\b|\b(?:no|not) later than (?:the )?(?:January|February|March|April|May|June|July|August|September|October|November|December) \d|\b(?:on or before|no later than)\b|\bby (?:the )?(?:January|February|March|April|May|June|July|August|September|October|November|December) \d", "write \"not later than 10 days after\" and name the event, or \"before\" and the date"),
    ("4.4", r"[\u2014]|\s\u2013\s|--", "no dash"),
    ("4.4", r"!|\?|\u2026|\.\.\.", "no exclamation point, question mark or ellipsis"),
    ("4.4", r"\((?![0-9A-Za-z]{1,4}\))[^)]*\)", "use parentheses only for the letter or number of a subdivision"),
    ("4.5", r"\b\w+n['\u2019]t\b|\b(?:it|that|there|what|who)['\u2019]s\b|\b\w+['\u2019](?:re|ll|ve)\b", "write the words out"),
    ("4.5", r"(?<![{.\w§-])\b(?!II\b|III\b|IV\b|VI\b)[A-Z]{2,}s?\b(?![.}\w])", "write the name out or define it"),
    ("4.6", r"\*\*[^*]+\*\*|(?<!\*)\*[^*\s][^*]*\*(?!\*)|(?<!\w)_+[^_]+_+(?!\w)|~~[^~]+~~|</?(?:b|strong|i|em|u|ins|s|del|strike)>", "no bold, italic, underlined or struck-through type"),
    ("5.5", r"\b((?:above|below)(?! (?:the|an?|its|their|any|all|every|other|\d+)\b)|foregoing|preceding|following (?:section|subsection)|this act|elsewhere in this)\b", "cite the section or subsection by number"),
    ("6.2", r"\binclud(?:es?|ing),? (?:but|without)[^.;]{0,12}limit\w+(?: to)?", "\"includes\" already says the list is open"),
    ("6.8", r"\"\",? (?:and|or) \"\" (?:each )?means?\b", "define one term for one meaning"),
    ("6.9", r"\bha(?:s|ve) the (?:same )?meanings? (?:given|provided|stated|set|assigned|ascribed|used|as)\b|\bas (?:that term is )?defined (?:in|by|under|at) (?!§ ?\d{1,2}-\d{3}|subsection)", "write out the whole definition"),
    ("7.1", r"\b(?:the|The) (?:Tribe|Nation|Band|Pueblo|Community|Tribal Council|Tribal Court|Reservation|Rancheria)\b", "use the placeholder, such as {{nation.name}}"),
    ("7.1", r"\[[^\]]*\]", "use a placeholder or an alternative, not a bracket"),
    ("7.6", r"\b(?:all|any) (?:other )?(?:laws?|ordinances?|codes?|resolutions?)(?: and \w+)*(?: or parts? of \w+)?,? (?:in conflict|inconsistent|that conflict)", "name the law that is repealed"),
    ("9.1", r"\b(delv\w+|pivotal|crucial\w*|vital(?! (?:records|statistics))\w*|underscor\w*|showcas\w*|foster\w*(?! (?:care|home|parent|child|placement|famil))|tapestr\w+|(?<!will and )testament|vibrant|landscape|intrica\w+|enduring|bolster\w*|meticulous\w*|interplay|robust\w*|holistic\w*|seamless\w*|leverag\w*|empower\w*|multifaceted|nuanced|comprehensive\w*|synerg\w+|paramount|ecosystem|stakeholders?|journey|embrac\w+|cornerstone|realm|meaningful\w*|culturally (?:appropriate|sensitive|relevant|responsive)|safe space|time-honored|ancient wisdom)\b", "name the specific act, person or thing"),
    ("9.2", r"\b(recogni[sz]es? the (?:importance|value|need|role)|plays? an? \w+ role|stands? as|is committed to|strives?|aims? to|is intended to|is designed to)\b", "state the rule, or delete the sentence"),
    ("9.3", r", (?:thereby |thus )?(ensuring|promoting|fostering|reflecting|recogni[sz]ing|emphasi[sz]ing|highlighting|honou?ring|enhancing|strengthening|facilitating)\b", "delete the trailing phrase or make it a rule"),
    ("9.4", r"\bnot (?:only|just|merely|simply)\b", "state the rule directly"),
]

READ = [
    ("1.7", r"\bmust\b", "is this a condition or a requirement, and not a duty of the person who is the subject? If it is a duty, use \"shall\""),
    ("1.1", r"\b(?:canoe|form|notice|order|petition|record|report|agreement|court record|hearing|period|term|section|chapter|code|copy|document|fee|request) shall\b", "is the subject a person who has the duty? If not, name the person, or use \"must\" for a requirement"),
    ("2.6", r"\bsubject to (?!subsection|section|§|paragraph)", "does it limit a rule? If so, name the subsection"),
    ("2.2", r"\b(?:has|have|had) \w+ed\b", "does the past event have to happen first? If not, use the present tense"),
    ("9.2", r"\bserv(?:e|es|ing) as\b|\bseeks? to\b", "is this a person in an office? If not, use \"is\" or state the act"),
    ("9.3", r", (?:supporting|allowing|enabling|providing|preserving|respecting)\b", "does the phrase set a rule? If not, delete it"),
    ("9.4", r"\brather than\b", "does the contrast change the rule?"),
    ("2.1", r"\b(?:shall|must|may)(?: not)? be " + PARTICIPLE + r"\b(?!(?: \w+){0,6}? by (?:the|a|an|each) \w+)", "passive: is the actor unknown, unimportant or already named in this subsection?"),
    ("2.7", r"\b(they|them|their|theirs|it|its)\b", "does the pronoun point to one noun only?"),
    ("2.8", r"\bonly\b", "is \"only\" next to the word it limits?"),
    ("3.6", r"\b(reasonabl[ey]|appropriate(?:ly)?|timely|promptly|immediately|as soon as (?:possible|practicable)|good cause|substantial(?:ly)?|significant(?:ly)?|adequate(?:ly)?|sufficient(?:ly)?|suitable|proper(?:ly)?|necessary|satisfactory|good faith|undue|qualified)\b", "does the section say who decides and by what measure?"),
    ("3.5", r"\b(any|each|every|all)\b", "would \"a\" or \"the\" give the same result?"),
    ("3.8", r"\bwhere\b", "is it a place? If not, use \"if\" or \"when\""),
    ("3.9", r"\b(?:Victim\w*|Offenders?|Perpetrators?)\b", "is this the title of a law? If not, name the person's part"),
    ("4.3", r"\b\w+, [^,.;:]{2,40} (?:and|or) \w+", "a list of three or more needs a comma before the last item"),
    ("7.4", r"\b(custom\w*|tradition\w*|elders?|clans?|ceremon\w+|sacred|spiritual\w*)\b", "does the text leave the content of custom to the nation?"),
    ("7.5", r"\b\d+ (?:U\.S\.C\.|C\.F\.R\.)|\bas amended\b|\b(?:federal|state) law\b", "does the text say which version applies, and is the citation checked?"),
    ("7.7", r"\b(immunit\w+|waiv\w+|consents? to (?:suit|jurisdiction))\b", "is a waiver express, limited and in its own section?"),
]

FAIL = [(rule, re.compile(pattern, 0 if rule in ("3.9", "4.5", "7.1") else re.I), advice) for rule, pattern, advice in FAIL]
READ = [(rule, re.compile(pattern, 0 if rule == "3.9" else re.I), advice) for rule, pattern, advice in READ]
QUOTED = re.compile(r"\"[^\"]*\"|\u201c[^\u201d]*\u201d")
UNIT = re.compile(r"^\s*((?:\([0-9A-Za-z]{1,4}\)\s*)+)(.*)$")
ROMAN = re.compile(r"^[ivx]+$")


class Findings(list):
    def add(self, kind, rule, place, text, advice):
        self.append((kind, rule, place, " ".join(text.split())[:140], advice))


def sentences(text):
    protected = re.sub(r"\b(U\.S\.C|C\.F\.R|Pub|No|Stat|Inc|v|a\.m|p\.m)\.", lambda m: m.group(0).replace(".", "\u0001"), text)
    parts = re.split(r"(?<=[.;:])\s+", protected)
    return [part.replace("\u0001", ".") for part in parts if re.search(r"\w", part)]


def words(text):
    return len(re.findall(r"[\w{}.'\u2019-]*\w[\w{}'\u2019-]*", text))


def check_words(text, place, found):
    unquoted = QUOTED.sub("\"\"", text)
    for kind, checks in (("FAIL", FAIL), ("READ", READ)):
        for rule, pattern, advice in checks:
            for match in pattern.finditer(unquoted):
                # A few words on each side, cut between words.
                before = re.search(r"(?:\S+\s+){0,4}\S*$", unquoted[:match.start()]).group(0)
                after = re.match(r"\S*(?:\s+\S+){0,4}", unquoted[match.end():]).group(0)
                found.add(kind, rule, place, before + match.group(0) + after, advice)


def check_length(units, found):
    lengths = []
    for place, text in units:
        for sentence in sentences(text):
            count = words(sentence)
            lengths.append(count)
            if count > LONGEST_SENTENCE:
                found.add("FAIL", "2.4", place, sentence, f"{count} words; the limit is {LONGEST_SENTENCE}")
    if lengths and sum(lengths) / len(lengths) > AVERAGE_SENTENCE:
        found.add("FAIL", "2.4", "whole section", "", f"sentences average {sum(lengths) / len(lengths):.0f} words; the limit is {AVERAGE_SENTENCE}")


def front_matter(text):
    import yaml
    if not text.startswith("---\n"):
        return {}, text
    _, head, body = text.split("---\n", 2)
    return yaml.safe_load(head) or {}, body


def versions(body):
    """The text as enacted with each alternative: {label: body}. Text outside the fences is in every version."""
    fence = re.compile(r"```alternative ([A-Z])\n(.*?)```", re.S)
    letters = sorted({match.group(1) for match in fence.finditer(body)})
    if not letters:
        return {"": body}, letters
    return {letter: fence.sub(lambda match: match.group(2) if match.group(1) == letter else "", body) for letter in letters}, letters


def units_of(body):
    """(labels, text) for each numbered unit; labels is the full path, such as ('a', '1')."""
    path, units = [], []
    for raw in re.split(r"\n\s*\n|\n(?=\s*\([0-9A-Za-z]{1,4}\))", body):
        line = " ".join(raw.split())
        if not line or line.startswith(("#", "<!--")):
            continue
        match = UNIT.match(line)
        if not match:
            units.append((tuple(path) if units else (), line, not units))
            continue
        labels = re.findall(r"\(([0-9A-Za-z]{1,4})\)", match.group(1))
        for label in labels:
            level = depth_of(label, path)
            path = path[:level] + [label]
        units.append((tuple(path), match.group(2), True))
    return units


def depth_of(label, path):
    if label.isdigit():
        return 1
    if label.isupper():
        return 3 if ROMAN.match(label.lower()) and len(path) >= 3 and path[2].isupper() and follows(label, path, 3) else 2
    if ROMAN.match(label) and len(path) >= 2 and not (len(path) == 1):
        return 3 if len(path) >= 3 else 2
    return 0


def follows(label, path, level):
    return len(path) > level


def check_structure(head, body, name, found):
    title = str(head.get("title", ""))
    if not title:
        found.add("FAIL", "5.2", name, "", "the section has no heading")
    elif len(title.split()) > LONGEST_HEADING:
        found.add("FAIL", "5.2", name, title, f"heading of {len(title.split())} words; the limit is {LONGEST_HEADING}")
    number = str(head.get("number", ""))
    if not re.fullmatch(r"§ \d{1,2}-\d{3}[A-Z]?", number):
        found.add("FAIL", "5.8", name, number or "no number", "number a section by division and section, as § 2-104 or § 2-104A")
    enacted, letters = versions(body)
    listed = sorted(str(entry.get("id")) for entry in head.get("alternatives") or [])
    if letters != listed:
        found.add("FAIL", "7.2", name, f"text has {letters or 'none'}, heading lists {listed or 'none'}", "list every alternative, lettered from A")
    if letters and letters != [chr(65 + index) for index in range(len(letters))] or len(letters) == 1:
        found.add("FAIL", "7.2", name, ", ".join(letters), "letter alternatives from A, and offer at least two")
    used, named = set(re.findall(r"\{\{\s*([\w.]+)\s*\}\}", body)), set(head.get("variables") or [])
    if used != named:
        found.add("FAIL", "7.1", name, ", ".join(sorted(used ^ named)), "the placeholders used and the placeholders listed differ")
    for letter, text in enacted.items():
        check_version(title, text, f"{name}{' alternative ' + letter if letter else ''}", found)


def check_version(title, text, name, found):
    units = units_of(text)
    paths = [path for path, _, numbered in units if numbered and path]
    present = set(paths) | {path[:length] for path in paths for length in range(1, len(path))}
    tops = [path for path in dict.fromkeys(path[:1] for path in paths)]
    if len(tops) > MOST_SUBSECTIONS and not re.search(r"\bdefinitions?\b", title, re.I):
        found.add("FAIL", "5.6", name, f"{len(tops)} subsections", f"the limit is {MOST_SUBSECTIONS}; split the section")
    children = collections.defaultdict(list)
    for path in dict.fromkeys(path for path in present):
        children[path[:-1]].append(path[-1])
    for parent, labels in children.items():
        where = name + " " + "".join(f"({label})" for label in parent)
        if len(labels) == 1:
            found.add("FAIL", "5.3", where, f"({labels[0]}) stands alone", "a divided unit needs at least two parts")
        if len(parent) >= 3:
            found.add("FAIL", "5.3", where, "", "no more than three levels: (a), (1), (A)")
        check_order(labels, len(parent), where, found)
    definitions = re.search(r"\bdefinitions?\b", title, re.I)
    for index, (path, line, numbered) in enumerate(units):
        where = f"{name} {''.join(f'({label})' for label in path)}".strip()
        if not numbered and path:
            found.add("FAIL", "5.4", where, line, "no text after a list; move it before the list or give it its own number")
        if words(line) > LONGEST_UNIT:
            found.add("FAIL", "5.6", where, line, f"{words(line)} words in one unit; the limit is {LONGEST_UNIT}")
        if re.match(r"(?i)^(the )?purposes?\b", title) and re.search(r"\b(shall|must|may)\b", line):
            found.add("FAIL", "5.7", where, line, "a purpose section creates no duty or power")
        defining = re.search(r"\"[^\"]+\" (means|includes|does not include)\b", line)
        if (definitions or defining) and re.search(r"\b(shall|must|may)\b", line.split("means", 1)[-1] if defining else ""):
            found.add("FAIL", "6.3", where, line, "a definition holds no duty or power; move the rule to its own section")
        if defining and re.search(r"\bmeans\b.*\band includes\b", line):
            found.add("FAIL", "6.2", where, line, "use \"means\" or \"includes\", not both")
        for cited in re.findall(r"\bsubsection ((?:\([0-9A-Za-z]{1,4}\))+)", line):
            target = tuple(re.findall(r"\(([0-9A-Za-z]{1,4})\)", cited))
            if target not in present and "this" not in line[max(0, line.find(cited) - 20):line.find(cited)] and " of section" not in line[line.find(cited):line.find(cited) + len(cited) + 12] and " of §" not in line[line.find(cited):line.find(cited) + len(cited) + 6]:
                found.add("FAIL", "5.5", where, f"subsection {cited}", "the subsection cited does not exist in this version")
    defined = [match.group(1) for _, line, _ in units for match in re.finditer(r"\"([^\"]+)\" (?:means|includes)\b", line)]
    if definitions and [term.lower() for term in defined] != sorted(term.lower() for term in defined):
        found.add("FAIL", "6.4", name, ", ".join(defined), "put the terms in alphabetical order")
    for term, count in collections.Counter(term.lower() for term in defined).items():
        if count > 1:
            found.add("FAIL", "6.8", name, term, "the term is defined more than once")
    if definitions and units:
        if not re.match(r"In this (?:code|division)\b", units[0][1]):
            found.add("FAIL", "6.6", name, units[0][1], "open the definitions with \"In this code\" or \"In this division\"")
        lists = [(path, line) for path, line, _ in units if path and not any(other != path and other[:len(path)] == path for other in paths)]
        for path, line in lists:
            if len(path) == min(len(other) for other, _ in lists) and not re.match(r"(?:In this (?:code|division), )?\"[^\"]+\"", line):
                found.add("FAIL", "6.6", name, line, "start each definition with its term in quotation marks")
    if not definitions:
        whole = " ".join(line for _, line, _ in units)
        for term in defined:
            if len(re.findall(rf"\b{re.escape(term)}s?\b", whole, re.I)) < 3:
                found.add("FAIL", "6.1", name, term, "a term defined in a section must be used there at least twice")
    check_length([(f"{name} {''.join(f'({label})' for label in path)}".strip(), line) for path, line, _ in units], found)
    for path, line, _ in units:
        check_words(line, f"{name} {''.join(f'({label})' for label in path)}".strip(), found)


def check_order(labels, level, where, found):
    expected = [str(number + 1) for number in range(26)] if level == 1 else [chr((65 if level == 2 else 97) + number) for number in range(26)]
    plain = [label for label in labels]
    if level < 3 and sorted(plain, key=lambda label: (len(label), label)) != expected[:len(plain)]:
        found.add("FAIL", "5.3", where, ", ".join(f"({label})" for label in labels), "number the parts in order: (a), (b); (1), (2); (A), (B)")


def check_grammar(text, folder, name, found):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as handle:
        handle.write(re.sub(r"\{\{\s*[\w.]+\s*\}\}", "Cedar Nation", text))
    jar = next(Path(folder).rglob("languagetool-commandline.jar"))
    result = subprocess.run(["java", "-Dfile.encoding=UTF-8", "-jar", str(jar), "-l", "en-US", "--json", handle.name], capture_output=True, text=True)
    Path(handle.name).unlink()
    start = result.stdout.find("{\"software")
    for match in json.loads(result.stdout[start:])["matches"] if start >= 0 else []:
        found.add("FAIL", "8.1", name, match["context"]["text"], f"{match['message']} ({match['rule']['id']})")
    if start < 0:
        raise SystemExit("LanguageTool did not run: " + result.stderr[-300:])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--prose", action="store_true")
    parser.add_argument("--grammar")
    parser.add_argument("--summary", action="store_true")
    arguments = parser.parse_args()
    found = Findings()
    for file in arguments.files:
        text = Path(file).read_text(encoding="utf-8").replace("\u201c", "\"").replace("\u201d", "\"")
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        name = Path(file).stem
        if arguments.prose:
            units = [(name, " ".join(part.split())) for part in re.split(r"\n\s*\n", text) if words(part) > 3]
            check_length(units, found)
            for place, part in units:
                check_words(part, place, found)
        else:
            head, body = front_matter(text)
            check_structure(head, body, name, found)
            text = "\n\n".join(versions(body)[0].values())
        if arguments.grammar:
            check_grammar(re.sub(r"(?m)^\s*(?:\([0-9A-Za-z]{1,4}\)\s*)+", "", text), arguments.grammar, name, found)
    unique = list(dict.fromkeys(found))
    failures = [entry for entry in unique if entry[0] == "FAIL"]
    if arguments.summary:
        for (kind, rule), count in sorted(collections.Counter((entry[0], entry[1]) for entry in found).items()):
            print(f"{kind} {rule}: {count}")
    else:
        for kind, rule, place, text, advice in sorted(unique, key=lambda entry: (entry[0], [int(part) for part in entry[1].split(".")])):
            print(f"{kind} {rule} {place}: {text!r}: {advice}")
    print(f"{len(failures)} failure(s), {len(unique) - len(failures)} question(s) for a reader. " + ("The draft does not meet the standard." if failures else "The script found no failure; the reading test comes next."))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
