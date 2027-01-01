#!/usr/bin/env python3
"""Apply the governance facts judged against their sources on 2026-12-23.

research/governance/judged-facts.json holds two lists:

- rereadings: rows shaped like those of readings.json, for nations whose facts
  came from a superseded constitution (or from none) while the library holds a
  newer text. The newer text was read in full; its facts replace the facts read
  from the older one. Facts from the nation's website and the directory stay.
- corrections: single facts whose quoted words do not support them. Each is
  removed, or given the value its quote supports, with the reason.

The script changes the inputs of apply.py (readings.json, website-readings.json,
directory-titles.json) and the `governance` list of the named profiles only, so
a later run of apply.py gives the same facts. Running it again changes nothing.
Run it again after `apply.py readings` or `apply.py websites`, which rebuild
those inputs from the readers' answers.

  python3 scripts/governance/fix_judged_facts.py
"""

from __future__ import annotations

import json

import yaml

import apply

JUDGED = apply.OUT / "judged-facts.json"


def load(name):
    return json.loads((apply.OUT / name).read_text(encoding="utf-8"))


def save(name, rows):
    (apply.OUT / name).write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def corrected(facts, corrections):
    """The facts with each correction made; a fact matches by aspect and old value."""
    kept = []
    for fact in facts:
        match = next((entry for entry in corrections
                      if entry["aspect"] == fact["aspect"] and entry["value"] == fact["value"]
                      and entry.get("source", fact.get("source")) == fact.get("source", entry.get("source"))), None)
        if match is None:
            kept.append(fact)
        elif match.get("new_value"):
            kept.append({**fact, "value": match["new_value"]})
    return kept


def main():
    judged = load(JUDGED.name)
    rereadings = {row["nation"]: row for row in judged["rereadings"]}
    corrections = {}
    for entry in judged["corrections"]:
        corrections.setdefault(entry["nation"], []).append(entry)

    rows = {row["nation"]: row for row in load("readings.json")}
    rows.update(rereadings)
    websites = load("website-readings.json")
    titles = load("directory-titles.json")
    for row in [*rows.values(), *websites]:
        if row["nation"] in corrections:
            row["facts"] = corrected(row["facts"], corrections[row["nation"]])
    for row in titles:
        for entry in corrections.get(row["nation"], []):
            if entry.get("source") == apply.DIRECTORY_SOURCE and entry["value"] == row["title"]:
                row["title"] = None
    save("readings.json", [rows[key] for key in sorted(rows)])
    save("website-readings.json", websites)
    save("directory-titles.json", titles)

    profiles = apply.profiles()
    changed = 0
    for nation in sorted({*rereadings, *corrections}):
        path = profiles[nation]
        text = path.read_text(encoding="utf-8")
        record = yaml.safe_load(text)
        facts = record.get("governance") or []
        if nation in rereadings:
            row = rereadings[nation]
            facts = [fact for fact in facts if (fact.get("document_version") or {}).get("document") != row["document"]]
            facts = apply.reading_facts(row) + facts
        facts = apply.order(corrected(facts, corrections.get(nation, [])))
        block = ("governance:\n" + apply.dump(facts)) if facts else ""
        new_text = apply.replace_block(text, "governance", block)
        expected = {key: value for key, value in record.items() if key != "governance"}
        if facts:
            expected["governance"] = facts
        if yaml.safe_load(new_text) != expected:
            raise SystemExit(f"{path}: the written file does not match the intended record")
        if new_text != text:
            path.write_text(new_text, encoding="utf-8")
            changed += 1
    print(f"{changed} of {len({*rereadings, *corrections})} profiles changed")


if __name__ == "__main__":
    main()
