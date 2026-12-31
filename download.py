"""Save the catalog’s direct PDFs for personal offline study."""

import argparse
import csv
import gzip
from http.client import HTTPException
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
PDF_TYPES = {"PDF", "In repo"}


def save_pdf(row, destination):
    if destination.exists():
        with destination.open("rb") as existing:
            if existing.read(5) == b"%PDF-":
                return "Already present"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as temporary:
        partial = Path(temporary.name)
        try:
            if row["access"] == "In repo":
                with (ROOT / row["competition"] / row["filename"]).open("rb") as source:
                    shutil.copyfileobj(source, temporary)
            else:
                request = Request(row["url"], headers={"User-Agent": "Mozilla/5.0 (compatible; MathContestArchive/1.0)"})
                with urlopen(request, timeout=30) as response:
                    if response.headers.get("Content-Encoding", "").lower() == "gzip":
                        with gzip.GzipFile(fileobj=response) as source:
                            shutil.copyfileobj(source, temporary)
                    else:
                        shutil.copyfileobj(response, temporary)
            temporary.flush()
            temporary.seek(0)
            if temporary.read(5) != b"%PDF-":
                raise ValueError("The source returned something other than a PDF")
            temporary.close()
            partial.replace(destination)
        finally:
            temporary.close()
            partial.unlink(missing_ok=True)
    return "Saved"


def main():
    with (ROOT / "catalog.csv").open(newline="", encoding="utf-8") as catalog:
        rows = list(csv.DictReader(catalog))
    competitions = sorted({row["competition"] for row in rows})
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("competitions", nargs="*", metavar="COMPETITION", help=", ".join(competitions))
    parser.add_argument("--all", action="store_true", help="Download all direct PDFs")
    parser.add_argument("--output", type=Path, default=ROOT / "downloads", help="Destination folder")
    args = parser.parse_args()
    if args.all == bool(args.competitions):
        parser.error("Choose one or more competitions, or use --all.")
    unknown = sorted(set(args.competitions) - set(competitions))
    if unknown:
        parser.error("Unknown competition: " + ", ".join(unknown))

    failures = 0
    saved_or_present = 0
    manual = 0
    for row in rows:
        competition = row["competition"]
        if not args.all and competition not in args.competitions:
            continue
        if row["access"] not in PDF_TYPES:
            manual += 1
            continue
        filename = Path(row["filename"])
        if filename.name != row["filename"] or filename.suffix != ".pdf" or Path(competition).name != competition:
            parser.error("Invalid path in catalog.csv")
        path = args.output / competition / filename
        try:
            print(f"{save_pdf(row, path)} {competition}/{filename}", flush=True)
            saved_or_present += 1
        except (OSError, HTTPException, ValueError) as error:
            print(f"Failed {competition}/{filename} ({error})", flush=True)
            failures += 1
    print(f"{saved_or_present} PDFs ready, {failures} failed, {manual} other links in the indexes.")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
