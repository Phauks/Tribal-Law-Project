"""Which laws each saved opinion cites, for "Cases that cite it" on a law's page.

Downloads the opinion copies research/case-opinions/opinions.csv lists from the project's
bucket and counts the public laws, Statutes at Large pages, executive orders and sections of
Title 25 and 25 C.F.R. each one cites, with the code that links citations on the site
(site/tools/find-law-citations.mjs). Writes research/case-opinions/law-citations.csv: the
case's record, the citation's key and the number of times. The site matches keys to laws when
it is built (site/src/lib/server/cases-citing-law.ts), so a new law record needs no new run;
new opinions do.

    python3 scripts/caselaw/law_citations.py [--cache FOLDER]

Needs R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and CLOUDFLARE_ACCOUNT_ID, and Node 24 or later.
The whole run takes about two minutes. It only reads from the bucket.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OPINIONS = ROOT / "research" / "case-opinions" / "opinions.csv"
OUTPUT = ROOT / "research" / "case-opinions" / "law-citations.csv"
BUCKET = "tribal-law-project-files"


def bucket_client():
    import boto3
    from botocore.config import Config
    account = os.environ.get("R2_ACCOUNT_ID") or os.environ["CLOUDFLARE_ACCOUNT_ID"]
    return boto3.client("s3", endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
                        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
                        region_name="auto", config=Config(max_pool_connections=40, retries={"max_attempts": 6, "mode": "standard"}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", type=Path, help="a folder that keeps the downloaded opinions for the next run")
    arguments = parser.parse_args()
    # A case is read from one copy, the first listed, as its page reads it (case-opinion-texts.ts).
    copies: dict[str, str] = {}
    with OPINIONS.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            copies.setdefault(row["record"], row["copy"])
    with tempfile.TemporaryDirectory() as temporary:
        folder = arguments.cache or Path(temporary)
        folder.mkdir(parents=True, exist_ok=True)
        client = bucket_client()

        def saved(key: str) -> Path:
            path = folder / key.replace("/", "~")
            if not path.exists():
                partial = path.with_suffix(path.suffix + ".partial")
                partial.write_bytes(client.get_object(Bucket=BUCKET, Key=key)["Body"].read())
                partial.rename(path)
            return path

        with ThreadPoolExecutor(32) as pool:
            files = dict(zip(sorted(set(copies.values())), pool.map(saved, sorted(set(copies.values())))))
        listing = Path(temporary) / "opinions.json"
        listing.write_text(json.dumps([[record, str(files[key])] for record, key in copies.items()]), encoding="utf-8")
        subprocess.run(["node", "tools/find-law-citations.mjs", str(listing), str(OUTPUT)], cwd=ROOT / "site", check=True)


if __name__ == "__main__":
    main()
