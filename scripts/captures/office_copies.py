#!/usr/bin/env python3
"""Word and Excel files the site keeps, checked before any is served, and a PDF
of each to read on the site (thread "Make every collected file reachable on the
site"; Trevor chose on Dec. 18, 2026: "PDF to read, original to download").

Why: a Word or Excel file can carry code (macros, ActiveX controls), other
files inside it (embedded objects), fields that run or fetch something when the
file opens (DDE, INCLUDETEXT) and links that make Word load a template or an
object from somewhere else (template injection, MITRE ATT&CK T1221). A browser
runs none of that, but the reader's Word or Excel might. So the site never
shows the file itself: readers see a PDF made from it, and only a file that
passed every check below is offered as a download, as an attachment
(src/lib/server/public-copy-serving.ts).

The checks, for each capture index row whose media type is a Word or Excel
format:
  1. The bucket's file is the indexed file (size and SHA-256).
  2. It really is the format its name and media type say: an Office Open XML
     package with [Content_Types].xml and its word/ or xl/ part, or an OLE
     compound file with its WordDocument or Workbook stream. (On Dec. 18, 2026
     this found 11 "Word files" from a nation's site that were WordPress plugin
     packages, PHP code saved as .docx.)
  3. No macros (vbaProject, OLE VBA streams, found with oletools), no ActiveX
     controls, no embedded objects, no DDE or INCLUDE fields, and no outside
     link of any kind but a plain hyperlink.
  4. The project's malware scanner (ClamAV and YARA, site/scanner/) found
     nothing: its results come in with --scans, a JSON list of file_scans rows
     ({"object_key", "status", "reason", "engine_version"}) read from the
     website's database, since this script has no access to it.

Verdicts (research/office-copies/checks.csv):
  original   passed every check: the PDF is shown and the original downloads.
  pdf-only   is the format it says but failed check 3: only the PDF is served.
  refused    failed check 1, 2 or 4: nothing is served and no PDF is made.
  waiting    the scanner has not answered yet: nothing is served.

Steps:
  check   Download each file, run checks 1-3, add the scanner's answer from
          --scans, and write research/office-copies/checks.csv.
  render  Make a PDF of each file that is not refused with LibreOffice
          (soffice --headless --convert-to pdf), in a network namespace with no
          network (unshare -rn), so nothing a file points to can load. The
          original is never changed.
  store   Put each PDF in the bucket beside its original, as <original key>.pdf,
          and give it a capture index row with derived_from set to the
          original's key (capture_index.write_rows keeps the key order).

Usage:
  python3 scripts/captures/office_copies.py check --work DIR [--scans scans.json]
  python3 scripts/captures/office_copies.py render --work DIR
  python3 scripts/captures/office_copies.py store --work DIR

Needs oletools (pip install oletools), LibreOffice and util-linux's unshare.
Credentials: R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and CLOUDFLARE_ACCOUNT_ID
from the environment, as scripts/captures/mirror_captures.py reads them.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts" / "captures"))
import capture_index  # noqa: E402
import mirror_captures  # noqa: E402

TOOL = "scripts/captures/office_copies.py"
CHECKS = REPO / "research" / "office-copies" / "checks.csv"
CHECK_FIELDS = ["key", "sha256", "media_type", "format_found", "verdict", "findings", "scanner", "checked"]

# The Word and Excel formats, by media type, with the format each must turn out to be.
OFFICE_TYPES = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ("package", "word/"),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ("package", "xl/"),
    "application/msword": ("compound", "WordDocument"),
    "application/vnd.ms-excel": ("compound", "Workbook"),
}
COMPOUND_FILE = bytes.fromhex("d0cf11e0a1b11ae1")
# Relationship types that may point outside the file: a plain link a reader clicks. Any other outside target (an
# attached template, an object, a picture, a frame) is something Word or Excel may load when the file opens.
HARMLESS_OUTSIDE = {"hyperlink"}
FIELD_CODES = re.compile(rb"\b(DDE|DDEAUTO|INCLUDETEXT|INCLUDEPICTURE|IMPORT|LINK)\b")


def office_rows(rows: list[dict]) -> list[dict]:
    """The index rows of Word and Excel originals (not the PDFs made from them)."""
    return [row for row in rows if row["media_type"] in OFFICE_TYPES and not row["derived_from"]]


def package_findings(path: Path, part: str) -> tuple[str, list[str]]:
    """The format found and the problems of an Office Open XML package."""
    try:
        package = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return "not a zip package", []
    names = package.namelist()
    if "[Content_Types].xml" not in names or not any(name.startswith(part) for name in names):
        if any(name.startswith(("ppt/", "word/", "xl/")) for name in names):
            other = next(label for prefix, label in (("ppt/", "PowerPoint"), ("word/", "Word"), ("xl/", "Excel")) if any(name.startswith(prefix) for name in names))
            return f"a {other} package", []
        folders = sorted({name.split("/")[0] for name in names if "/" in name})[:3]
        return f"zip archive of {', '.join(folders)}", []
    findings: list[str] = []
    if any("vbaproject" in name.lower() for name in names):
        findings.append("macros")
    if any("/activex/" in name.lower() for name in names):
        findings.append("ActiveX controls")
    embedded = sorted({name.rsplit(".", 1)[-1].lower() for name in names if "/embeddings/" in name.lower()})
    if embedded:
        findings.append(f"embedded objects ({', '.join(embedded)})")
    outside: dict[str, int] = {}
    for name in names:
        if not name.endswith(".rels"):
            continue
        for relationship in re.findall(rb"<Relationship\b[^>]*>", package.read(name)):
            if b'TargetMode="External"' not in relationship:
                continue
            kind = re.search(rb'Type="[^"]*/([^"/]+)"', relationship)
            label = kind.group(1).decode() if kind else "unknown"
            if label not in HARMLESS_OUTSIDE:
                outside[label] = outside.get(label, 0) + 1
    if outside:
        findings.append("outside links (" + ", ".join(f"{label} {count}" for label, count in sorted(outside.items())) + ")")
    text = b" ".join(package.read(name) for name in names if name.endswith(".xml") and name.startswith(part))
    fields = sorted({match.decode() for match in FIELD_CODES.findall(b" ".join(re.findall(rb"<w:instrText[^>]*>([^<]*)<", text) + re.findall(rb'w:instr="([^"]*)"', text)))})
    if fields:
        findings.append(f"fields ({', '.join(fields)})")
    if b"ddeLink" in text or any(name.startswith("xl/externalLinks/") for name in names):
        findings.append("links to other workbooks")
    return "package", findings


def compound_findings(path: Path, stream: str) -> tuple[str, list[str]]:
    """The format found and the problems of an OLE compound file (.doc, .xls)."""
    import olefile
    from oletools.olevba import VBA_Parser

    if not olefile.isOleFile(str(path)):
        return "not a compound file", []
    with olefile.OleFileIO(str(path)) as ole:
        streams = ["/".join(entry) for entry in ole.listdir(streams=True, storages=True)]
    if stream not in streams:
        return f"compound file without {stream}", []
    findings: list[str] = []
    parser = VBA_Parser(str(path))
    try:
        if parser.detect_vba_macros():
            findings.append("macros")
    finally:
        parser.close()
    if any(name.startswith(("ObjectPool", "MBD")) or name.endswith("Ole10Native") for name in streams):
        findings.append("embedded objects")
    if any("activex" in name.lower() or name.startswith("Ctls") for name in streams):
        findings.append("ActiveX controls")
    data = path.read_bytes()
    # A Word field's code sits between the field-begin (0x13) and separator (0x14) characters.
    codes = re.findall(rb"\x13([^\x13\x14\x15]{0,400})\x14", data) + re.findall(rb"\x13\x00((?:[^\x13\x14\x15]\x00){0,400})\x14\x00", data)
    fields = sorted({match.decode() for code in codes for match in FIELD_CODES.findall(code.replace(b"\x00", b""))})
    if fields:
        findings.append(f"fields ({', '.join(fields)})")
    return "compound", findings


def scanner_answers(path: str | None) -> dict[str, dict]:
    if not path:
        return {}
    return {row["object_key"]: row for row in json.loads(Path(path).read_text())}


def check(args) -> None:
    work = Path(args.work)
    (work / "files").mkdir(parents=True, exist_ok=True)
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    scans = scanner_answers(args.scans)
    today = dt.date.today().isoformat()
    results = []
    for row in office_rows(capture_index.read_rows()):
        local = work / "files" / row["key"]
        local.parent.mkdir(parents=True, exist_ok=True)
        if not local.exists():
            s3.download_file(bucket, row["key"], str(local))
        expected_format, part = OFFICE_TYPES[row["media_type"]]
        findings: list[str] = []
        if hashlib.sha256(local.read_bytes()).hexdigest() != row["sha256"]:
            found, verdict, findings = "", "refused", ["the bucket's file is not the indexed file"]
        else:
            found, findings = (package_findings if expected_format == "package" else compound_findings)(local, part)
            verdict = "refused" if found != expected_format else ("pdf-only" if findings else "original")
            if found != expected_format:
                findings = [f"not a {'Word' if row['media_type'].endswith(('document', 'msword')) else 'Excel'} file: {found}"]
        scan = scans.get(row["key"])
        scanner = f"{scan['status']}{' (' + scan['reason'] + ')' if scan.get('reason') else ''}; {scan.get('engine_version') or ''}".strip("; ") if scan else ""
        if verdict != "refused":
            if not scan or scan["status"] in ("waiting", "scanning"):
                verdict = "waiting"
            elif scan["status"] != "clean":
                verdict, findings = "refused", [*findings, f"the malware scanner answered {scan['status']}"]
        results.append({"key": row["key"], "sha256": row["sha256"], "media_type": row["media_type"], "format_found": found,
                        "verdict": verdict, "findings": "; ".join(findings), "scanner": scanner, "checked": today})
    CHECKS.parent.mkdir(parents=True, exist_ok=True)
    with CHECKS.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, CHECK_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(results, key=lambda result: result["key"]))
    counts: dict[str, int] = {}
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1
    print(f"checked {len(results)} files: " + ", ".join(f"{count} {verdict}" for verdict, count in sorted(counts.items())))


def checked() -> list[dict]:
    with CHECKS.open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def render(args) -> None:
    work = Path(args.work)
    if not shutil.which("soffice") or not shutil.which("unshare"):
        sys.exit("Needs LibreOffice (soffice) and unshare.")
    made = failed = 0
    for result in checked():
        if result["verdict"] not in ("original", "pdf-only"):
            continue
        source = work / "files" / result["key"]
        target = work / "pdf" / f"{result['key']}.pdf"
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        # A copy under a plain name, so LibreOffice's output name is known; its own profile folder, so runs never share state.
        staging = work / "staging"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        plain = staging / f"document{source.suffix}"
        shutil.copyfile(source, plain)
        command = ["unshare", "-rn", "soffice", f"-env:UserInstallation=file://{(work / 'profile').resolve()}", "--headless", "--norestore",
                   "--convert-to", "pdf", "--outdir", str(staging), str(plain)]
        run = subprocess.run(command, capture_output=True, timeout=300)
        output = staging / "document.pdf"
        if run.returncode != 0 or not output.exists():
            print(f"could not make a PDF of {result['key']}: {run.stderr.decode(errors='replace')[:200]}", file=sys.stderr)
            failed += 1
            continue
        shutil.move(output, target)
        made += 1
    print(f"made {made} PDFs, {failed} failed")


def store(args) -> None:
    work = Path(args.work)
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    rows = capture_index.read_rows()
    by_key = {row["key"]: row for row in rows}
    today = dt.date.today().isoformat()
    added = 0
    for result in checked():
        if result["verdict"] not in ("original", "pdf-only"):
            continue
        original = by_key.get(result["key"])
        pdf = work / "pdf" / f"{result['key']}.pdf"
        if not original or not pdf.exists():
            continue
        key = f"{result['key']}.pdf"
        data = pdf.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if key in by_key and by_key[key]["sha256"] == digest:
            continue
        metadata = {"derived_from": result["key"], **({"records": original["records"][:1000]} if original.get("records") else {})}
        if not mirror_captures.store(s3, bucket, key, digest=digest, content_type="application/pdf", data=data, metadata=metadata):
            print(f"upload check failed: {key}", file=sys.stderr)
            continue
        row = {field: "" for field in capture_index.FIELDS}
        row.update({
            "key": key, "bytes": str(len(data)), "sha256": digest, "media_type": "application/pdf", "topic": original["topic"],
            "title": original["title"], "nations": original["nations"],
            "obtained": f"PDF made from the original {original['key']} with LibreOffice, with no network, by {TOOL}, {today}",
            "link": original["link"], "captured": today, "records": original["records"], "record_kinds": original["record_kinds"],
            "listed_in": "", "catalog": "", "derived_from": original["key"], "rights": original["rights"],
            "redistribution": original["redistribution"], "keep_local": "no", "orphan": original["orphan"],
        })
        if key in by_key:
            rows[rows.index(by_key[key])] = row
        else:
            rows.append(row)
        by_key[key] = row
        added += 1
    capture_index.write_rows(rows)
    print(f"stored {added} PDFs and their index rows")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    for name, function in (("check", check), ("render", render), ("store", store)):
        step = steps.add_parser(name)
        step.add_argument("--work", required=True, help="a folder for the downloaded files and the PDFs")
        if name == "check":
            step.add_argument("--scans", help="the scanner's answers, a JSON list of file_scans rows")
        step.set_defaults(function=function)
    args = parser.parse_args()
    args.function(args)


if __name__ == "__main__":
    main()
