#!/usr/bin/env python3
"""Reads long Serial Set volumes section by section with an open model on a rented GPU (thread "Plan reading the long
Serial Set volumes", Jan. 1, 2027; Trevor: "You can start on 1-3").

Runs on the rented machine beside a vLLM server and needs no keys: each text comes from the project's own site. The
volume is divided by scripts/law/serial_set_sections.py and every section is read whole. Neighbouring sections go to
the model together, up to --request-characters characters or --request-sections sections, with [section N] and [page N]
marks in the text. Each request's answer is one line of OUT/answers.jsonl; OUT/status.json says how far it has got.

With --native-only, a section is left out when neither it nor the section on either side names Native people; the
sections left out are listed in OUT/left-out.jsonl, so nothing is dropped silently.

Usage (on the machine):
  python3 serial_set_section_reader.py --jobs section-test.csv --prompt section-prompt.json --out results \\
      --server http://127.0.0.1:8000 --model Qwen/Qwen3.8-27B-FP8
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from serial_set_gpu_reader import SITE, fetch
from serial_set_sections import letters, sections


def marked(text: str, section: dict) -> str:
    """The section's own text, every character of it, with a mark at its start and at the top of each page."""
    pages = text[section["start"]:section["end"]].split("\f")
    body = pages[0] + "".join(f"\n[page {section['page'] + index}]\n{page}" for index, page in enumerate(pages[1:], 1))
    return f"[section {section['section']}] [page {section['page']}]\n{body}\n[end of section {section['section']}]"


FIELDS = {"opens", "continues", "title", "kind", "native", "nations", "people", "places", "topics"}


def problem_with(answer: dict | None, text: str, group: list[dict]) -> str | None:
    """What is wrong with an answer: a section missing, or an entry whose copied opening words are another section's."""
    if not answer or [each.get("section") for each in answer.get("sections") or []] != [section["section"] for section in group]:
        return "the answer does not have every section once, in order"
    for each, section in zip(answer["sections"], group):
        if missing := FIELDS - each.keys():
            return f"section {section['section']} has no {', '.join(sorted(missing))}"
        body, opens = letters(text[section["start"]:section["start"] + 600]), letters(each.get("opens") or "")[:40]
        if len(opens) >= 12 and difflib.SequenceMatcher(None, opens, body[:len(opens) + 12]).ratio() < 0.6 and opens not in body:
            return f"the opening words given for section {section['section']} are not that section's"
    return None


def requests(text: str, native_only: bool, characters: int, most: int) -> tuple[list[list[dict]], list[dict]]:
    """The sections grouped for the model, and the sections left out."""
    found = sections(text)
    wanted = [not native_only or any(near["native_words"] for near in found[max(0, index - 1):index + 2]) for index in range(len(found))]
    groups, current, size = [], [], 0
    for section, keep in zip(found, wanted):
        length = section["end"] - section["start"]
        if current and (not keep or size + length > characters or len(current) >= most):
            groups.append(current)
            current, size = [], 0
        if keep:
            current.append(section)
            size += length
    if current:
        groups.append(current)
    return groups, [section for section, keep in zip(found, wanted) if not keep]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--jobs", required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--server", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--request-characters", type=int, default=40_000)
    parser.add_argument("--request-sections", type=int, default=12)
    parser.add_argument("--native-only", action="store_true")
    parser.add_argument("--workers", type=int, default=40)
    parser.add_argument("--stop-at", type=float, default=0.0)
    args = parser.parse_args()

    prompt = json.loads(Path(args.prompt).read_text(encoding="utf-8"))
    with open(args.jobs, encoding="utf-8") as handle:
        jobs = list(csv.DictReader(handle))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    while True:  # wait for the model server
        try:
            fetch(f"{args.server}/v1/models", timeout=10)
            break
        except Exception:  # noqa: BLE001 - expected while the server loads the model
            time.sleep(10)

    work = []
    with open(out / "left-out.jsonl", "w", encoding="utf-8") as left_out:
        for job in jobs:
            text = fetch(SITE + job["text_key"]).decode("utf-8", errors="replace")
            groups, omitted = requests(text, args.native_only, args.request_characters, args.request_sections)
            work += [(job, text, group) for group in groups]
            left_out.writelines(json.dumps({"key": job["key"], **section}) + "\n" for section in omitted)
    status = {"model": args.model, "volumes": len(jobs), "requests": len(work), "done": 0, "failed": 0, "skipped": 0, "divided": 0, "sections": 0, "input_tokens": 0,
              "output_tokens": 0, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": 0, "failures": []}
    began = time.time()
    lock = threading.Lock()

    def one(item: tuple[dict, str, list[dict]]) -> None:
        job, text, group = item
        if args.stop_at and time.time() > args.stop_at:
            with lock:
                status["skipped"] += 1
            return
        question = (f"Volume: {job['title']}\nSections {group[0]['section']} to {group[-1]['section']} follow.\n\n<text>\n"
                    + "\n".join(marked(text, section) for section in group) + "\n</text>")
        body = {"model": args.model, "max_tokens": 6000, "temperature": 0.3, "top_p": 0.8,
                "messages": [{"role": "system", "content": prompt["system"]}, {"role": "user", "content": question}],
                "tools": [{"type": "function", "function": {"name": "answer", "description": prompt["tool"]["description"],
                                                            "parameters": prompt["tool"]["input_schema"]}}],
                "tool_choice": "required", "chat_template_kwargs": {"enable_thinking": False}}
        answer, usage, error = None, {"prompt_tokens": 0, "completion_tokens": 0}, None
        for _attempt in range(2 if len(group) == 1 else 1):
            try:
                result = json.loads(fetch(f"{args.server}/v1/chat/completions", json.dumps(body).encode(), timeout=1800))
                for name in usage:
                    usage[name] += (result.get("usage") or {}).get(name, 0)
                calls = result["choices"][0]["message"].get("tool_calls") or []
                answer = json.loads(calls[0]["function"]["arguments"]) if calls else None
                error = problem_with(answer, text, group)
            except Exception as problem:  # noqa: BLE001 - recorded with the answer, and counted as failed
                error = str(problem)[:400]
            if not error:
                break
        if error and len(group) > 1:  # read both halves again, apart
            with lock:
                status["divided"] += 1
                status["input_tokens"] += usage["prompt_tokens"]
                status["output_tokens"] += usage["completion_tokens"]
            middle = len(group) // 2
            one((job, text, group[:middle]))
            one((job, text, group[middle:]))
            return
        with lock, open(out / "answers.jsonl", "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"key": job["key"], "marks": group, "answer": answer, "usage": usage, "error": error}) + "\n")
            status["failed" if error else "done"] += 1
            if error:
                status["failures"].append([job["key"], group[0]["section"], error[:120]])
            status["sections"] += len(group)
            status["input_tokens"] += usage["prompt_tokens"]
            status["output_tokens"] += usage["completion_tokens"]
            status["seconds"] = round(time.time() - began)
            (out / "status.json").write_text(json.dumps(status), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for future in as_completed([pool.submit(one, item) for item in work]):
            future.result()
    status["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (out / "status.json").write_text(json.dumps(status), encoding="utf-8")


if __name__ == "__main__":
    main()
