#!/usr/bin/env python3
"""Reads Serial Set documents with an open model on a rented GPU (thread "Make the Serial Set documents findable",
Dec. 18, 2026), for the Qwen3.8-27B pilot Trevor asked for ("run the qwen pilot test"; "we aren't running everything"), and then for the
9,179 shorter documents (under 400,000 characters) he paid for on Dec. 18 ("You will have $10, go ahead").

Runs on the rented machine beside a vLLM server. It needs no keys: each text comes from the project's own site, which
serves the stored texts publicly at https://triballawproject.org/copies/<text key>. Every page is read: a document too
long for the model's 262,144-token window goes in consecutive pieces of whole pages, all of them read, the same way as
scripts/law/serial_set_reading.py. Each answer is written to OUT/<key>.json in the shape the Cloudflare pilot wrote
(_work/serial-set-reading/results/<model>/<key>.json in R2), and OUT/status.json says how far it has got. Each answer is
also added as one line to OUT/part-NNNN.jsonl (--part-size answers a file), so a few files carry the whole run off the
machine. With --stop-at, no document is started after that time (Unix seconds), so the run ends before the rented
machine's prepaid credit does; the documents left are counted as skipped.

Usage (on the machine):
  python3 serial_set_gpu_reader.py --jobs reading-pilot.csv --prompt reading-prompt.json --out results \\
      --server http://127.0.0.1:8000 --model Qwen/Qwen3.8-27B-FP8
"""
from __future__ import annotations

import argparse
import csv
import json
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SITE = "https://triballawproject.org/copies/"


def pieces(text: str, size: int) -> list[str]:
    """The document whole, or consecutive pieces of whole pages (split at form feeds) no longer than size."""
    if len(text) <= size:
        return [text]
    found, current = [], ""
    for page in text.split("\f"):
        while len(page) > size:  # one enormous page: split it between lines
            cut = page.rfind("\n", 0, size)
            cut = cut if cut > 0 else size
            if current:
                found.append(current)
                current = ""
            found.append(page[:cut])
            page = page[cut:]
        if current and len(current) + len(page) + 1 > size:
            found.append(current)
            current = ""
        current = f"{current}\f{page}" if current else page
    if current:
        found.append(current)
    return found


def fetch(url: str, data: bytes | None = None, timeout: int = 120) -> bytes:
    headers = {"User-Agent": "tribal-law-project-reader", "Content-Type": "application/json"}
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt == 4:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--jobs", required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--server", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--piece-characters", type=int, default=550_000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--part-size", type=int, default=250)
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
            time.sleep(15)
    status = {"model": args.model, "total": len(jobs), "done": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0,
              "skipped": 0,
              "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": 0, "failures": []}
    lock = threading.Lock()
    began = time.time()

    def one(job: dict) -> None:
        if args.stop_at and time.time() > args.stop_at:
            with lock:
                status["skipped"] += 1
            return
        text = fetch(SITE + job["text_key"]).decode("utf-8", errors="replace")  # the whole document, never cut
        parts = pieces(text, args.piece_characters)
        answers = []
        for number, piece in enumerate(parts, 1):
            where = f"\nThis is piece {number} of {len(parts)} of the document, pages in order; answer for this piece.\n" if len(parts) > 1 else "\n"
            question = f"Title so far: {job['title']}\nType so far: {job['document_type']}{where}\n<document>\n{piece}\n</document>"
            body = {"model": args.model, "max_tokens": 8192, "temperature": 0.7, "top_p": 0.8,
                    "messages": [{"role": "system", "content": prompt["system"]}, {"role": "user", "content": question}],
                    "tools": [{"type": "function", "function": {"name": "answer", "description": prompt["tool"]["description"],
                                                                "parameters": prompt["tool"]["input_schema"]}}],
                    "tool_choice": "required", "chat_template_kwargs": {"enable_thinking": False}}
            started = time.time()
            answer, usage, error = None, {}, None
            for _attempt in range(2):
                try:
                    result = json.loads(fetch(f"{args.server}/v1/chat/completions", json.dumps(body).encode(), timeout=1800))
                    usage = result.get("usage") or {}
                    calls = result["choices"][0]["message"].get("tool_calls") or []
                    arguments = calls[0]["function"]["arguments"] if calls else None
                    answer = json.loads(arguments) if isinstance(arguments, str) else arguments
                    if answer:
                        break
                    error = "no answer tool call"
                except Exception as problem:  # noqa: BLE001 - recorded with the answer, and counted as failed
                    error = str(problem)[:400]
            answers.append({"piece": number, "of": len(parts), "characters": len(piece), "seconds": round(time.time() - started, 1),
                            "usage": usage, "answer": answer, "error": None if answer else error})
        record = json.dumps({"key": job["key"], "model": args.model, "characters": len(text), "answers": answers})
        (out / f"{job['key']}.json").write_text(record, encoding="utf-8")
        with lock:
            written = status["done"] + status["failed"]
            with open(out / f"part-{written // args.part_size:04d}.jsonl", "a", encoding="utf-8") as part:
                part.write(record + "\n")
            failed = any(not each["answer"] for each in answers)
            status["failed" if failed else "done"] += 1
            if failed:
                status["failures"].append(job["key"])
            for each in answers:
                status["input_tokens"] += each["usage"].get("prompt_tokens", 0)
                status["output_tokens"] += each["usage"].get("completion_tokens", 0)
            status["seconds"] = round(time.time() - began)
            (out / "status.json").write_text(json.dumps(status), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for future in [pool.submit(one, job) for job in jobs]:
            try:
                future.result()
            except Exception as problem:  # noqa: BLE001 - one document's failure must not stop the rest
                with lock:
                    status["failed"] += 1
                    status["failures"].append(str(problem)[:200])
    status["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (out / "status.json").write_text(json.dumps(status), encoding="utf-8")


if __name__ == "__main__":
    main()
