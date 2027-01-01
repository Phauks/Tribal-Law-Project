"""Correct the Statutes at Large page of two treaties' signings on the signers' pages.

The signer lists took these treaties' pages from a printed citation that was wrong
("7 Stat. 288" for the Cherokee treaty of Oct. 24, 1804, "14 Stat. 637" for the
Chippewa treaty of Oct. 18, 1864). The stored Statutes at Large text prints the
signatures on 7 Stat. 229 and 14 Stat. 660. Rerunning it changes nothing.

Usage: python3 scripts/biographies/fix_statute_page_pinpoints.py <repo>
"""
import pathlib
import re
import sys

PAGES = {
    "treaty-with-the-cherokee-1804": ("7 Stat. 288", "7 Stat. 229"),
    "treaty-with-the-chippewa-of-saginaw-swan-creek-and-black-river-1864": ("14 Stat. 637", "14 Stat. 660"),
}

changed = 0
for path in sorted((pathlib.Path(sys.argv[1]) / "content" / "biographies").glob("*.yaml")):
    before = path.read_text(encoding="utf-8")
    after = before
    for source, (wrong, right) in PAGES.items():
        after = re.sub(rf"(source: {re.escape(source)}\n\s+where: ){re.escape(wrong)}(?=\n)", rf"\g<1>{right}", after)
    if after != before:
        path.write_text(after, encoding="utf-8")
        changed += 1
print("pages changed", changed)
