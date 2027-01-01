"""Change single facts in a nation profile as text, leaving every other line as it was.

The profiles were written by several scripts and by hand, so loading one and
saving it again would rewrap and requote lines nobody meant to change. These
helpers find a fact by its own values, change only its lines, and check
afterwards that the parsed profile differs from the original only where asked.

    profile = Profile("lime-village")
    profile.set("contacts", {"kind": "phone"}, value="(907) 717-3859")
    profile.add("population", {"count": 5, ...})
    profile.remove("names.alternate", {"name": "the Tribes"})
    profile.save()

Each step does nothing when the profile already has the wanted value, so a fix
script can be run again safely. A step that finds no fact to change raises.
"""

import json
import pathlib
import re

import yaml

TRIBES = pathlib.Path("content/tribes")
SCHEMA = pathlib.Path("schemas/tribe.schema.json")


def profile_path(nation):
    folder = nation[0] if nation[0].isalpha() else "_other"
    return TRIBES / folder / f"{nation}.yaml"


def as_text(value):
    """One YAML value on one line, quoted only when it has to be."""
    text = yaml.safe_dump(value, allow_unicode=True, width=float("inf"), default_flow_style=True)
    return re.sub(r"\n\.\.\.\n?$", "", text).rstrip("\n")


def fact_lines(fact, indent):
    lines = []
    for number, (key, value) in enumerate(fact.items()):
        if isinstance(value, (dict, list)):
            raise TypeError(f"{key}: nested values are not supported")
        lines.append(" " * indent + ("- " if number == 0 else "  ") + f"{key}: {as_text(value)}")
    return lines


class Profile:
    def __init__(self, nation):
        self.nation = nation
        self.path = profile_path(nation)
        self.original = self.path.read_text(encoding="utf-8")
        self.lines = self.original.rstrip("\n").split("\n")
        self.changes = 0

    def data(self):
        return yaml.safe_load("\n".join(self.lines))

    # Finding lines -----------------------------------------------------

    def section(self, field):
        """First and last line numbers of a field's facts, and the indent of its list."""
        start, end, indent = 0, len(self.lines), 0
        for level, name in enumerate(field.split(".")):
            prefix = "  " * level
            header = next((n for n in range(start, end) if self.lines[n] == f"{prefix}{name}:"), None)
            if header is None:
                return None
            start = header + 1
            end = next((n for n in range(start, end)
                        if re.match(rf"{prefix}\S", self.lines[n]) and not self.lines[n].startswith(f"{prefix}- ")
                        or (level and re.match(r"\S", self.lines[n]))), end)
            indent = len(prefix)
        return start, end, indent

    def facts(self, field):
        found = self.section(field)
        if not found:
            return []
        start, end, indent = found
        marks = [n for n in range(start, end) if self.lines[n].startswith(" " * indent + "- ")]
        blocks = []
        for mark, following in zip(marks, marks[1:] + [end]):
            fact = yaml.safe_load("\n".join(line[indent:] for line in self.lines[mark:following]))[0]
            blocks.append((mark, following, fact))
        return blocks

    def find(self, field, wanted):
        return [block for block in self.facts(field)
                if all(str(block[2].get(key)) == str(value) for key, value in wanted.items())]

    # Changing lines ----------------------------------------------------

    def set(self, field, wanted, **values):
        """Give the one fact that matches `wanted` these values; None drops the key."""
        blocks = self.find(field, wanted)
        if not blocks and self.find(field, {**{k: v for k, v in wanted.items() if k not in values},
                                            **{k: v for k, v in values.items() if v is not None}}):
            return
        if len(blocks) != 1:
            raise LookupError(f"{self.nation} {field} {wanted}: {len(blocks)} facts match")
        for key, value in values.items():
            start, end, fact = self._again(field, blocks[0][0])
            if fact.get(key) == value:
                continue
            self._set_key(start, end, key, value, self.section(field)[2])
            self.changes += 1

    def _again(self, field, start):
        return next(block for block in self.facts(field) if block[0] == start)

    def _set_key(self, start, end, key, value, indent):
        inner = " " * (indent + 2)
        first = next((n for n in range(start, end)
                      if re.match(rf"(?:{inner}|{' ' * indent}- ){re.escape(key)}:", self.lines[n])), None)
        if first is None:
            if value is not None:
                self.lines.insert(end, f"{inner}{key}: {as_text(value)}")
            return
        last = next((n for n in range(first + 1, end) if re.match(rf"{inner}\S", self.lines[n])), end)
        opening = self.lines[first][:indent + 2]
        if value is None:
            if first == start:
                raise ValueError(f"{self.nation}: cannot drop a fact's first key ({key})")
            self.lines[first:last] = []
        else:
            self.lines[first:last] = [f"{opening}{key}: {as_text(value)}"]

    def set_text(self, field, value):
        """Give a plain value inside `names` or another top-level object."""
        parent, key = field.split(".")
        header = self.lines.index(f"{parent}:")
        end = next((n for n in range(header + 1, len(self.lines)) if re.match(r"\S", self.lines[n])), len(self.lines))
        first = next((n for n in range(header + 1, end) if self.lines[n].startswith(f"  {key}:")), None)
        if self.data()[parent].get(key) == value:
            return
        if first is None:
            raise LookupError(f"{self.nation}: no {field}")
        last = next((n for n in range(first + 1, end) if re.match(r"  \S", self.lines[n])), end)
        self.lines[first:last] = [] if value is None else [f"  {key}: {as_text(value)}"]
        self.changes += 1

    def remove(self, field, wanted):
        blocks = self.find(field, wanted)
        if not blocks:
            return
        if len(blocks) > 1:
            raise LookupError(f"{self.nation} {field} {wanted}: {len(blocks)} facts match")
        start, end, _ = blocks[0]
        self.lines[start:end] = []
        if not self.facts(field):
            del self.lines[self.section(field)[0] - 1]
        self.changes += 1

    def add(self, field, fact, same=("kind", "source", "locator", "name")):
        """Add a fact at the end of its list, unless one with the same identifying values is there."""
        identity = {key: fact[key] for key in same if key in fact}
        if self.find(field, identity):
            return
        found = self.section(field)
        if not found:
            self._add_section(field)
            found = self.section(field)
        self.lines[found[1]:found[1]] = fact_lines(fact, found[2])
        self.changes += 1

    def _add_section(self, field):
        if "." in field:
            parent, name = field.split(".")
            position = self.section(parent)[1]
            self.lines.insert(position, f"  {name}:")
            return
        order = list(json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"])
        later = set(order[order.index(field) + 1:])
        position = next(n for n, line in enumerate(self.lines)
                        if re.match(r"[a-z_]+:", line) and line.split(":")[0] in later)
        self.lines.insert(position, f"{field}:")

    def replace_text(self, field, wanted, key, old, new):
        """Replace words inside one key of the facts that match, for example a name in a note."""
        for block in self.find(field, wanted):
            if old in str(block[2].get(key) or ""):
                start, end, fact = self._again(field, block[0])
                self._set_key(start, end, key, fact[key].replace(old, new), self.section(field)[2])
                self.changes += 1

    # Saving ------------------------------------------------------------

    def save(self):
        """Write the profile when something changed. Returns True when it did."""
        text = "\n".join(self.lines) + "\n"
        yaml.safe_load(text)
        if text == self.original:
            return False
        self.path.write_text(text, encoding="utf-8")
        return True
