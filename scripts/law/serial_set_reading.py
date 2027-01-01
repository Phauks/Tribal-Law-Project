#!/usr/bin/env python3
"""The model step for the Serial Set documents: topic tags, and a title for the documents rules could not name (thread
"Make the Serial Set documents findable", Dec. 14, 2026). Summaries come later (Trevor, Dec. 14, 2026: "we can
identify how to do summaries later").

Only the send step reaches a model, and only with Trevor's go-ahead; it started with a 50-document pilot (Trevor,
Dec. 17, 2026: "start on all now").

The model reads every page of every document. Nothing is cut or truncated, however long the document is (Trevor,
Dec. 14, 2026: "we are not cutting documents to review them ... we are not cutting at 90k tokens, full stop"). A volume
too long for one request (some annual reports run past a million tokens) is sent in consecutive pieces split between
pages (PIECE_CHARACTERS), all of them read, and the answers for its pieces are joined.

Steps:
  pilot     choose the 50 pilot documents (research/serial-set/reading-pilot.csv): 10 long volumes, 20 committee reports,
            10 other short papers and 10 that scripts/law/serial_set_titles.py could not title
  requests  write one Message Batches request a document (JSON lines) with the whole text, and the token count
  answers   read a batch's answers into research/serial-set/reading.csv, for review before any record changes
  send      send the requests' documents, each read whole, to the reading Worker (a Worker with an AI binding, so no
            key is outside Cloudflare) and keep the answers in the batch results shape; only with Trevor's go-ahead

Usage:
  python3 scripts/law/serial_set_reading.py pilot
  python3 scripts/law/serial_set_reading.py requests --keys research/serial-set/reading-pilot.csv --out DIR/requests.jsonl
  python3 scripts/law/serial_set_reading.py answers --results DIR/results.jsonl
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "captures"))
sys.path.insert(0, str(REPO / "scripts" / "law"))
import serial_set_titles  # noqa: E402

FOLDER = REPO / "research/serial-set"
PILOT = FOLDER / "reading-pilot.csv"
ANSWERS = FOLDER / "reading.csv"
MODEL = "claude-haiku-5-5"
# A document longer than this is read in consecutive pieces, split between pages, so each request stays under the
# 100,000-token mark where the long-prompt price begins and well inside the model's window. Every page is read: the
# pieces together are the whole document, and their answers are joined into one reading of it.
PIECE_CHARACTERS = 380_000

# The subjects of Indian law (schemas/source.schema.json, `subjects`, a closed list).
SUBJECTS = ["land", "treaties", "jurisdiction", "criminal", "family", "gaming", "environment", "religion", "culture", "government",
            "citizenship", "taxation", "trust", "sovereign-immunity", "tribal-courts", "dispute-resolution"]

# Finer topics for the Serial Set, a closed list so the collection can be filtered by them. Free tags in `topics`.
TOPICS = {
    "private-claims": "A claim or relief for a named person or firm",
    "pensions": "Pensions for soldiers, scouts or their widows",
    "depredations": "Losses from raids or thefts, by or against Native people",
    "appropriations": "Money Congress is asked to give or has given",
    "annuities-and-trust-funds": "Annuities, tribal funds, interest, per capita payments",
    "land-cessions": "Land given up by a nation, and its price",
    "allotment": "Dividing tribal land among members, patents, heirship",
    "reservations": "Setting apart, changing, opening or selling reservations",
    "removal": "Moving nations west or off their land, emigration",
    "treaty-making": "Negotiating, ratifying or carrying out a treaty or agreement",
    "war-and-military": "Wars, campaigns, forts, troops, volunteers",
    "indian-service": "Agents, superintendents, agencies and their employees",
    "education": "Schools, teachers, students",
    "health": "Disease, doctors, hospitals, vaccination",
    "missions-and-religion": "Missionaries, churches, religious practice",
    "trade-and-traders": "Licensed traders, the factory system, the fur trade",
    "liquor": "Liquor in the Indian country",
    "railroads-and-rights-of-way": "Railroads, roads, telegraph lines, rights of way",
    "mining-and-oil": "Mines, minerals, oil and gas",
    "timber": "Timber and logging",
    "water-and-irrigation": "Water rights, irrigation, dams",
    "grazing-and-leasing": "Grazing, cattle and leases of tribal land",
    "fisheries-and-hunting": "Fishing, sealing, hunting rights",
    "citizenship-and-enrollment": "Citizenship, tribal membership, rolls, freedmen",
    "courts-and-crime": "Crimes, courts, jurisdiction, law enforcement",
    "territorial-government": "Territories, statehood, the Indian Territory",
    "state-relations": "A state's dealings with nations within it",
    "boundaries-and-surveys": "Boundaries, surveys and maps",
    "census-and-population": "Counts and conditions of Native people",
    "ethnology-and-history": "Studies of languages, customs, history and antiquities",
    "alaska": "Alaska and its Native peoples",
}

INSTRUCTIONS = """You are reading one document from the United States Congressional Serial Set, a congressional paper about \
American Indians or Alaska Natives. Read the whole document, then answer only with the JSON the answer tool asks for.

- title: a short, plain title for the document, naming what it is about and what kind of paper it is, in the form \
"<subject>: <kind of paper>", such as "Petition of Eliza E. Ogden: Report of the Committee on Claims" or "Ottawa Indians \
of Kansas: Letter from the Secretary of the Interior". Use the words the document itself prints where you can; never \
invent a fact. If the title you are given already does this, return it unchanged.
- document_type: one of the listed types.
- subjects: the subjects of Indian law the document is about, from the listed subjects only; none if it touches none.
- topics: the listed topics the document is mainly about, at most five; only those a reader looking for that topic would want.
- nations: each Native nation, tribe or band the document is about, as the document names it.
- people: the people the document is chiefly about (a claimant, a chief, an agent), as the document names them; at most ten.
- places: the places the document is chiefly about (a reservation, a fort, a river, a territory); at most ten.

The text was read from a scan by OCR and may misread words. Do not repeat a misreading in a name if the document prints \
the name correctly elsewhere."""


def answer_tool() -> dict:
    return {
        "name": "answer",
        "description": "Give the reading of the document.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["title", "document_type", "subjects", "topics", "nations", "people", "places"],
            "properties": {
                "title": {"type": "string"},
                "document_type": {"enum": list(serial_set_titles.TYPES)},
                "subjects": {"type": "array", "items": {"enum": SUBJECTS}},
                "topics": {"type": "array", "items": {"enum": list(TOPICS)}, "maxItems": 5},
                "nations": {"type": "array", "items": {"type": "string"}},
                "people": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
                "places": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
            },
        },
    }


def texts() -> dict[str, tuple[str, int]]:
    """Each record's stored text key and its size, for the records in the Serial Set collection."""
    import capture_index
    records = serial_set_titles.collection_records()
    files = {(record.get("file") or {}).get("storage_key"): record["key"] for _, record in records if record.get("file")}
    return {files[row["derived_from"]]: (row["key"], int(row["bytes"] or 0)) for row in capture_index.read_rows()
            if row["derived_from"] in files and row["media_type"].startswith("text/plain")}


def pilot(args: argparse.Namespace) -> None:
    with serial_set_titles.OUT.open(encoding="utf-8") as handle:
        titles = {row["key"]: row for row in csv.DictReader(handle)}
    held = texts()
    rng = random.Random(20261214)
    keys = sorted(held)
    long = [key for key in keys if held[key][1] > 600_000]
    committee = [key for key in keys if titles[key]["document_type"] == "committee-report" and held[key][1] <= 600_000 and titles[key]["method"] != "needs-reader"]
    short = [key for key in keys if titles[key]["document_type"] != "committee-report" and held[key][1] <= 600_000 and titles[key]["method"] != "needs-reader"]
    untitled = [key for key in keys if titles[key]["method"] == "needs-reader"]
    chosen = ([("long volume", key) for key in rng.sample(long, 10)] + [("committee report", key) for key in rng.sample(committee, 20)]
              + [("other short paper", key) for key in rng.sample(short, 10)] + [("no title by rule", key) for key in rng.sample(untitled, min(10, len(untitled)))])
    with PILOT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["key", "group", "text_bytes", "document_type", "title"])
        for group, key in sorted(chosen, key=lambda item: item[1]):
            writer.writerow([key, group, held[key][1], titles[key]["document_type"], titles[key]["title"]])
    print(f"{len(chosen)} pilot documents in {PILOT.relative_to(REPO)}", file=sys.stderr)


def pieces(text: str, size: int = PIECE_CHARACTERS) -> list[str]:
    """The document whole, or in consecutive pieces of whole pages when it is too long for one request."""
    if len(text) <= size:
        return [text]
    found, current = [], ""
    for page in text.split("\f"):
        while len(page) > size:  # one enormous page (a table run together): split it between lines
            cut = page.rfind("\n", 0, size) or size
            found.append(current + page[:cut]) if current else found.append(page[:cut])
            current, page = "", page[cut:]
        if current and len(current) + len(page) + 1 > size:
            found.append(current)
            current = ""
        current = f"{current}\f{page}" if current else page
    if current:
        found.append(current)
    assert sum(len(piece) for piece in found) + len(found) - 1 >= len(text) - text.count("\f"), "a piece lost text"
    return found


def requests(args: argparse.Namespace) -> None:
    import mirror_captures
    with Path(args.keys).open(encoding="utf-8") as handle:
        keys = [row["key"] for row in csv.DictReader(handle)]
    with serial_set_titles.OUT.open(encoding="utf-8") as handle:
        titles = {row["key"]: row for row in csv.DictReader(handle)}
    held = texts()
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    listing = "Types: " + "; ".join(f"{key} ({label})" for key, label in serial_set_titles.TYPES.items())
    listing += "\nSubjects: " + ", ".join(SUBJECTS) + "\nTopics: " + "; ".join(f"{key} ({meaning})" for key, meaning in TOPICS.items())
    total = count = 0
    with Path(args.out).open("w", encoding="utf-8") as out:
        for key in keys:
            # The whole text, every page: never cut (Trevor, Dec. 14, 2026).
            text = s3.get_object(Bucket=bucket, Key=held[key][0])["Body"].read().decode("utf-8", errors="replace")
            total += len(text)
            row = titles[key]
            parts = pieces(text)
            for number, piece in enumerate(parts, 1):
                where = f"\nThis is piece {number} of {len(parts)} of the document, pages in order; answer for this piece.\n" if len(parts) > 1 else "\n"
                question = f"Title so far: {row['title']}\nType so far: {row['document_type']}{where}\n<document>\n{piece}\n</document>"
                out.write(json.dumps({"custom_id": key if len(parts) == 1 else f"{key}--piece-{number}", "params": {
                    "model": MODEL, "max_tokens": 1024,
                    "system": [{"type": "text", "text": INSTRUCTIONS + "\n\n" + listing, "cache_control": {"type": "ephemeral"}}],
                    "tools": [answer_tool()], "tool_choice": {"type": "tool", "name": "answer"},
                    "messages": [{"role": "user", "content": question}]}}) + "\n")
                count += 1
    print(f"{len(keys)} documents in {count} requests, {total:,} characters of text (about {total // 4:,} tokens) in {args.out}", file=sys.stderr)


def join_pieces(rows: list[list[str]]) -> list[list[str]]:
    """One row a document: a volume's pieces give their tags together; its title and type are the first piece's."""
    joined: dict[str, list[str]] = {}
    for row in sorted(rows, key=lambda row: (row[0].split("--piece-")[0], int(row[0].split("--piece-")[1]) if "--piece-" in row[0] else 0)):
        key = row[0].split("--piece-")[0]
        if key not in joined:
            joined[key] = [key] + row[1:]
            continue
        for column in range(3, 8):
            values = joined[key][column].split(";") if joined[key][column] else []
            joined[key][column] = ";".join(dict.fromkeys(values + [value for value in row[column].split(";") if value]))
    return list(joined.values())


def answers(args: argparse.Namespace) -> None:
    rows = []
    for line in Path(args.results).read_text(encoding="utf-8").splitlines():
        result = json.loads(line)
        key, outcome = result["custom_id"], result["result"]
        if outcome.get("type") != "succeeded":
            print(f"{key}: {outcome.get('type')}", file=sys.stderr)
            continue
        found = next((block["input"] for block in outcome["message"]["content"] if block.get("type") == "tool_use"), None)
        if not found:
            continue
        rows.append([key, found.get("title", ""), found.get("document_type", ""), ";".join(found.get("subjects") or []), ";".join(found.get("topics") or []),
                     ";".join(found.get("nations") or []), ";".join(found.get("people") or []), ";".join(found.get("places") or []), result.get("model", MODEL)])
    rows = join_pieces(rows)
    out = Path(args.out) if args.out else ANSWERS
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["key", "title", "document_type", "subjects", "topics", "nations", "people", "places", "model"])
        writer.writerows(sorted(rows))
    print(f"{len(rows)} answers in {out}", file=sys.stderr)


def documents_from_requests(path: Path) -> list[tuple[str, str, str]]:
    """Each document's key, the question's opening lines and its whole text, put back together from a requests file
    (pieces joined in order), so a model that reads more at once gets bigger pieces; no text is lost or cut."""
    found: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        request = json.loads(line)
        key, _, number = request["custom_id"].partition("--piece-")
        question = request["params"]["messages"][0]["content"]
        head, _, rest = question.partition("\n<document>\n")
        document = found.setdefault(key, {"head": "\n".join(head.splitlines()[:2]), "pieces": {}})
        document["pieces"][int(number or 0)] = rest.rsplit("\n</document>", 1)[0]
    return [(key, value["head"], "\f".join(value["pieces"][number] for number in sorted(value["pieces"]))) for key, value in found.items()]


def model_input(model: str, system: str, question: str) -> dict:
    """The request body: Anthropic Messages for Claude through AI Gateway, Chat Completions for Workers AI."""
    if model.startswith("anthropic/"):
        return {"max_tokens": 2048, "system": system, "messages": [{"role": "user", "content": question}],
                "tools": [answer_tool()], "tool_choice": {"type": "tool", "name": "answer"}}
    tool = answer_tool()
    return {"messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
            "tools": [{"type": "function", "function": {"name": tool["name"], "description": tool["description"], "parameters": tool["input_schema"]}}],
            "tool_choice": "required", "reasoning_effort": "low", "max_completion_tokens": 8192}


def read_answer(model: str, body: dict) -> tuple[dict | None, dict]:
    """The answer tool's input and the tokens used, from either shape of answer."""
    if model.startswith("anthropic/"):
        found = next((block.get("input") for block in body.get("content", []) if block.get("type") == "tool_use"), None)
        usage = body.get("usage", {})
        return found, {"input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0)}
    usage = body.get("usage", {})
    calls = ((body.get("choices") or [{}])[0].get("message") or {}).get("tool_calls") or body.get("tool_calls") or []
    call = next((each for each in calls if (each.get("function") or each).get("name") == "answer"), None)
    arguments = (call.get("function") or call).get("arguments") if call else None
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            arguments = None
    return (arguments if isinstance(arguments, dict) else None), {"input_tokens": usage.get("prompt_tokens", 0), "output_tokens": usage.get("completion_tokens", 0)}


def send(args: argparse.Namespace) -> None:
    """Sends each pilot document, read whole, to the reading Worker (a Worker with an AI binding, so no key leaves
    Cloudflare) and adds its answer to the results file in the Message Batches results shape the answers step reads."""
    import threading
    import time
    import urllib.error
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor

    token = Path(args.token_file).read_text(encoding="utf-8").strip()
    listing = "Types: " + "; ".join(f"{key} ({label})" for key, label in serial_set_titles.TYPES.items())
    listing += "\nSubjects: " + ", ".join(SUBJECTS) + "\nTopics: " + "; ".join(f"{key} ({meaning})" for key, meaning in TOPICS.items())
    system = INSTRUCTIONS + "\n\n" + listing
    results = Path(args.results)
    done = set()
    if results.exists():
        for line in results.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["result"]["type"] == "succeeded":
                done.add(row["custom_id"])
    jobs = []
    for key, head, text in documents_from_requests(Path(args.requests)):
        parts = pieces(text, args.piece_characters)
        for number, piece in enumerate(parts, 1):
            custom_id = key if len(parts) == 1 else f"{key}--piece-{number}"
            if custom_id in done:
                continue
            where = f"\nThis is piece {number} of {len(parts)} of the document, pages in order; answer for this piece.\n" if len(parts) > 1 else "\n"
            jobs.append((custom_id, f"{head}{where}\n<document>\n{piece}\n</document>"))
    lock = threading.Lock()
    totals = {"input_tokens": 0, "output_tokens": 0, "failed": 0}

    def one(job: tuple[str, str]) -> None:
        custom_id, question = job
        payload = json.dumps({"model": args.model, "input": model_input(args.model, system, question)}).encode("utf-8")
        outcome: dict = {"type": "errored", "error": "not sent"}
        usage = {"input_tokens": 0, "output_tokens": 0}
        for attempt in range(4):
            request = urllib.request.Request(args.reader, data=payload, method="POST",
                                             headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=900) as response:
                    body = json.loads(response.read())
                found, usage = read_answer(args.model, body)
                if found:
                    outcome = {"type": "succeeded", "message": {"content": [{"type": "tool_use", "name": "answer", "input": found}]}}
                    break
                outcome = {"type": "errored", "error": "no answer tool call", "body": json.dumps(body)[:2000]}
            except urllib.error.HTTPError as problem:
                outcome = {"type": "errored", "error": f"HTTP {problem.code}: {problem.read()[:500].decode('utf-8', 'replace')}"}
            except (urllib.error.URLError, TimeoutError, OSError) as problem:
                outcome = {"type": "errored", "error": str(problem)}
            time.sleep(10 * (attempt + 1))
        with lock:
            totals["input_tokens"] += usage["input_tokens"]
            totals["output_tokens"] += usage["output_tokens"]
            totals["failed"] += outcome["type"] != "succeeded"
            with results.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"custom_id": custom_id, "model": args.model, "usage": usage, "result": outcome}) + "\n")
            print(f"{custom_id}: {outcome['type']} ({usage['input_tokens']:,} in, {usage['output_tokens']:,} out)", file=sys.stderr, flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, jobs))
    print(f"{len(jobs)} requests sent, {totals['failed']} failed; {totals['input_tokens']:,} tokens in, {totals['output_tokens']:,} out", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    steps.add_parser("pilot")
    step = steps.add_parser("requests")
    step.add_argument("--keys", required=True)
    step.add_argument("--out", required=True)
    step = steps.add_parser("answers")
    step.add_argument("--results", required=True)
    step.add_argument("--out", help="where the answers go (default research/serial-set/reading.csv)")
    step = steps.add_parser("send")
    step.add_argument("--requests", required=True, help="the requests step's JSON lines")
    step.add_argument("--model", required=True, help="a Workers AI model (@cf/...) or anthropic/claude-haiku-5.5 through AI Gateway")
    step.add_argument("--reader", required=True, help="the reading Worker's address")
    step.add_argument("--token-file", required=True, help="a file holding the reading Worker's token")
    step.add_argument("--results", required=True, help="answers are added here, one JSON line a request; a rerun skips those done")
    step.add_argument("--piece-characters", type=int, default=PIECE_CHARACTERS,
                      help="the longest piece the model is sent; 2,400,000 suits a model that reads a million tokens")
    step.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    {"pilot": pilot, "requests": requests, "answers": answers, "send": send}[args.step](args)


if __name__ == "__main__":
    main()
