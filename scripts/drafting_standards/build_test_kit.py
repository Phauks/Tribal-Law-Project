#!/usr/bin/env python3
"""Pack the tests of the drafting standards into one zip file that a drafter can run on any computer with Python.

Usage: python3 build_test_kit.py FOLDER   writes FOLDER/drafting-standards-tests-<revision date>.zip
"""
import sys
import zipfile
from pathlib import Path

from test_sections import HERE, ROOT, STANDARDS

READ_ME = """Drafting Standards for the Model Code: tests
Revised {revised}

These files test a draft law against the drafting standards at https://triballawproject.org/drafting-standards.

What you need: Python 3.10 or later. Install two libraries with "pip install PyYAML python-docx". For grammar, unpack LanguageTool (https://languagetool.org/download/) and install Java.

1. Save each section as a file in the sections folder, and its comment under the same name in the commentary folder. 99-101.md in each folder shows the form. Save an essay in the essays folder, with "code_choice: A1" at its top between two lines of three hyphens.
2. Run "python3 test_sections.py --form --report report.html". Add "--grammar FOLDER" with the folder LanguageTool is in.
3. Open report.html. It gives each rule one of three results: pass, fail, or needs a reader.
4. Rewrite the section until no rule fails.
5. Give the file in the reviews folder to a reader who did not write the draft. The reader answers each open rule in it.
6. Run step 2 again. If the draft changes by one word, the reader's answers no longer count.

For a Word file made with our styles, run "python3 check_layout.py FILE.docx".

standards.yaml holds the rules. A nation can change a rule for its own use, but the script's own checks are in check_draft.py.

The standards are licensed under CC BY 4.0, and the scripts under the MIT License.
"""


def commentary(blocks):
    """The comment, illustrations and notes of the sample section, in the form test_sections.py reads."""
    lines = [f"## {block['text']}" if block["kind"] == "label" else block["text"] for block in blocks if block.get("kind") in ("label", "text")]
    return "---\nprovision: 99-101\nauthors: [A. Drafter]\nstatus: draft\n---\n\n" + "\n\n".join(lines) + "\n"


def build(folder):
    revised = str(STANDARDS["revised"])
    sample = STANDARDS["sample"]["blocks"]
    number, title = sample[0]["text"].split(". ", 1)
    text = "\n\n".join(f"({block['label']}) {block['text']}" for block in sample if "level" in block)
    section = f'---\nnumber: "{number}"\ntitle: {title}\nalternatives: []\nvariables: [nation.council]\nstatus: draft\n---\n\n{text}\n'
    files = {
        "README.txt": READ_ME.format(revised=revised),
        "LICENSE-MIT.txt": (ROOT / "LICENSES/MIT.txt").read_text(encoding="utf-8"),
        "standards.yaml": (ROOT / "content/drafting-standards/standards.yaml").read_text(encoding="utf-8"),
        "sections/99-101.md": section,
        "commentary/99-101.md": commentary(sample),
        **{name: (HERE / name).read_text(encoding="utf-8") for name in ("check_commentary.py", "check_draft.py", "check_layout.py", "test_sections.py")},
    }
    path = folder / f"drafting-standards-tests-{revised}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        for name, content in files.items():
            # A fixed time gives the same file each time it is built from the same text.
            entry = zipfile.ZipInfo(f"drafting-standards-tests/{name}", (*map(int, revised.split("-")), 0, 0, 0))
            entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            package.writestr(entry, content)
    return path


def main():
    print(build(Path(sys.argv[1])))


if __name__ == "__main__":
    main()
