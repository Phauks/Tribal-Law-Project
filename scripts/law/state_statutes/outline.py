"""Each state code's outline for the website (Trevor approved the design on Dec. 18, 2026, design/state-statute-outline): where
every Indian law section sits in its code, from the title down, and the other sections of its chapter around it.

Built from a whole reading of the code (`texts.py run <state> --full`), from the `path` each adapter gives a section:
[kind, number, name] for every level above it, such as ["Title", "7", "Conservation"], ["Part", "VI", "Archaeological and
Geological Resources"], ["Chapter", "54", "Unmarked Human Burials and Human Skeletal Remains"].

The file keeps:
- every title (or other top level), by number and name;
- in a title that holds an Indian law section, every level down to the chapter (the adapter's UNIT), by number and name, so the
  side column can list a title's chapters;
- in a chapter that holds one, every level and every section, with its catchline, status and official address, so the side column
  can list the whole chapter;
- for each level, how many Indian law sections it holds (`count`), and for each such section, its record's key.

Written to content/law/state-codes/<state>.json, which the site reads (site/src/lib/server/state-codes.ts).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import core

FOLDER = core.ROOT / 'content/law/state-codes'


ROMAN = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100}


def number_order(number: str) -> tuple:
    """Code order of a level's number: "2" before "12A" before "13"; roman "IX" before "X"."""
    if number and all(letter in ROMAN for letter in number):
        values = [ROMAN[letter] for letter in number]
        return (sum(-value if index + 1 < len(values) and value < values[index + 1] else value for index, value in enumerate(values)), '')
    match = re.match(r'(\d+)(.*)', number)
    return (int(match.group(1)), match.group(2)) if match else (float('inf'), number)


def node(kind: str, number: str, name: str) -> dict:
    return {'kind': kind, 'number': number, 'name': name, 'count': 0, 'children': []}


def build(adapter, sections: list, records_by_key: dict[str, dict]) -> dict:
    """The code's outline. `sections` are every section the adapter parsed, in code order."""
    unit_kinds = {kind.lower() for kind in getattr(adapter, 'UNIT', ('Chapter',))}
    root = node('Code', '', adapter.CODE_NAME)
    index: dict[tuple, dict] = {}
    held = {number: key for number, key in getattr(adapter, 'HELD', {}).items()}
    seen_keys = set()
    for section in sections:
        if not section.path:
            continue
        parent, trail = root, ()
        for kind, number, name in section.path:
            trail += ((kind, number or name),)  # a level the code names without a number (Maryland's articles) by its name
            child = index.get(trail)
            if child is None:
                child = index[trail] = node(kind, number, name)
                parent['children'].append(child)
            elif name and not child['name']:
                child['name'] = name
            parent = child
        key = held.get(section.number) or adapter.key(section.number)
        record = records_by_key.get(key)
        if record and key in seen_keys:  # a number printed in two versions: the first keeps the page
            record = None
        # A code that prints no catchlines (Maryland's) names each record by its citation: the outline leaves the heading out.
        heading = '' if getattr(adapter, 'NO_CATCHLINES', False) or section.heading == adapter.short_citation(section.number) else section.heading
        leaf = {'kind': 'Section', 'number': section.number, 'label': adapter.section_label(section.number), 'heading': heading,
                'status': section.status, 'url': section.url}
        if record:
            leaf['key'] = key
            seen_keys.add(key)
        parent['children'].append(leaf)

    def count(item: dict) -> int:
        if item['kind'] == 'Section':
            return 1 if item.get('key') else 0
        item['count'] = sum(count(child) for child in item['children'])
        return item['count']

    count(root)

    def first_link(item: dict) -> str:
        """Each level's url: the official page of its first section (every level is visited, not only the first branch)."""
        links = [child['url'].split('#')[0] if child['kind'] == 'Section' else first_link(child) for child in item.get('children') or []]
        link = next((each for each in links if each), '')
        if link:
            item.setdefault('url', link)
        return link

    first_link(root)

    def order(item: dict) -> None:
        """For an adapter that reads the code's pages out of order (SORT_LEVELS): its sections first, then its levels by number."""
        children = item.get('children') or []
        sections = [child for child in children if child['kind'] == 'Section']
        levels = sorted((child for child in children if child['kind'] != 'Section'), key=lambda child: number_order(child['number']))
        item['children'] = sections + levels
        for child in levels:
            order(child)

    if getattr(adapter, 'SORT_LEVELS', False):
        order(root)

    def prune(item: dict, counted: bool = False) -> dict:
        """Levels above the unit keep their containers; a unit with no Indian law keeps only its name; one with Indian law keeps all.
        Inside a title with Indian law every part keeps its chapters' names, for the side column's whole title; a title without
        Indian law keeps only its name."""
        out = {key: value for key, value in item.items() if key != 'children'}
        if item['kind'] == 'Section':
            return out
        has_units_below = any(child['kind'] != 'Section' for child in item['children'])
        if item['kind'].lower() in unit_kinds or not has_units_below:
            # The unit itself (or the deepest level, for a code with no level named as its unit).
            if item['count']:
                out['children'] = item['children']
            return out
        if item['count'] or item is root or counted:
            # Keep every level down to the units, with or without Indian law; sections sitting directly here are kept too.
            out['children'] = [prune(child, counted or (bool(item['count']) and item is not root)) for child in item['children']]
        return out

    tree = prune(root)
    return {
        'state': adapter.STATE,
        'name': adapter.NAME,
        'code': adapter.CODE_TITLE or adapter.CODE_NAME,
        'short': adapter.CODE_SHORT,
        'edition': adapter.EDITION,
        'author': adapter.AUTHOR,
        'unit': list(getattr(adapter, 'UNIT', ('Chapter',))),
        **({'reference': {'pattern': adapter.REFERENCE[0], 'official': adapter.REFERENCE[1]}} if getattr(adapter, 'REFERENCE', ('', ''))[0] else {}),
        'records': sum(1 for _ in records_by_key),
        'placed': len(seen_keys),
        'children': tree.get('children', []),
    }


def write(state: str, outline: dict) -> Path:
    FOLDER.mkdir(parents=True, exist_ok=True)
    path = FOLDER / f'{state.lower()}.json'
    path.write_text(json.dumps(outline, ensure_ascii=False, separators=(',', ':')) + '\n')
    return path
