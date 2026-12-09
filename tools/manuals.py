#!/usr/bin/env python3
"""Index Ford manuals and a service bulletin catalog without network requests."""

import argparse
from contextlib import closing
import csv
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re
import sqlite3
from tempfile import NamedTemporaryFile
from urllib.parse import quote, unquote, urlsplit
from zipfile import BadZipFile, ZipFile


DATABASE = Path(__file__).resolve().parents[1] / ".local" / "manuals.sqlite"
TRIMS = ("XL", "XLT")
MANUAL = "Repair and Diagnosis (Single Page)"
REPAIR_FOLDERS = {MANUAL, "Repair and Diagnosis"}
OWNER = "owner"
OWNER_TITLE = "2014 E-Series Owner's Manual"
OWNER_URL = ("https://www.fordservicecontent.com/Ford_Content/Catalog/owner_information/"
             "2014-ESeries-Owner-Manual-version-2_EN-US_10_2013.pdf")
BULLETINS = "bulletins"
BULLETIN_CATALOG = Path(__file__).resolve().parents[1] / "data" / "ford-e350-2014-bulletins.csv"
NHTSA_VEHICLE = "https://www.nhtsa.gov/vehicle/2014/FORD/E-350"


class ManualPage(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.links = []
        self.breadcrumbs = []
        self.heading = []
        self.body = []
        self.div_depth = 0
        self.main_depth = 0
        self.heading_open = False
        self.ignore_text = False
        self.href = None
        self.is_breadcrumb = False
        self.link_text = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == "div":
            self.div_depth += 1
            if "main" in (attributes.get("class") or "").split():
                self.main_depth = self.div_depth
        if tag == "a":
            self.is_breadcrumb = "breadcrumb-part" in (attributes.get("class") or "").split()
            if self.main_depth or self.is_breadcrumb:
                self.href = attributes.get("href")
                self.link_text = []
        if not self.main_depth:
            return
        if tag in ("script", "style"):
            self.ignore_text = True
        elif tag == "h1":
            self.heading_open = True

    def handle_endtag(self, tag):
        if tag == "a" and self.href is not None:
            links = self.breadcrumbs if self.is_breadcrumb else self.links
            separator = "" if self.is_breadcrumb else " "
            links.append((self.href, separator.join(self.link_text)))
            self.href = None
        elif tag == "h1":
            self.heading_open = False
        elif tag in ("script", "style"):
            self.ignore_text = False
        elif tag == "div":
            if self.div_depth == self.main_depth:
                self.main_depth = 0
            self.div_depth -= 1

    def handle_data(self, data):
        if self.ignore_text or (not self.main_depth and self.href is None):
            return
        if self.href is not None and self.is_breadcrumb:
            self.link_text.append(data)
        text = " ".join(data.split())
        if text:
            if self.main_depth:
                self.body.append(text)
            if self.heading_open:
                self.heading.append(text)
            if self.href is not None and not self.is_breadcrumb:
                self.link_text.append(text)


def encoded_path(parts):
    return "/".join(quote(part, safe="") for part in parts) + "/"


def manual_url(trim, path):
    if trim == OWNER:
        return OWNER_URL + path
    vehicle = f"E-350 Super Duty {trim}, Van Passenger, 5.4L Eng VIN L"
    return "https://lemon-manuals.la/Ford/2014/" + encoded_path((vehicle, MANUAL)) + path


def toc_sections(filename):
    page = ManualPage(filename.read_text(encoding="utf-8-sig"))
    for href, title in page.links:
        link = urlsplit(href)
        if not title or link.scheme or link.netloc or link.query or link.fragment:
            continue
        parts = tuple(unquote(part) for part in link.path.rstrip("/").split("/"))
        if len(parts) > 1 and not any(part in ("", ".", "..") for part in parts):
            yield encoded_path(parts), title, ""


def archive_sections(filename):
    with ZipFile(filename) as archive:
        names = set(archive.namelist())
        root = next((name[:-len("index.html")] for name in sorted(names)
                     if name.rsplit("/", 1)[-1] == "index.html"
                     and name[:-len("index.html")] + "pages/1.html" in names), None)
        if root is not None:
            yield from numbered_archive_sections(archive, root)
            return
        for member in archive.infolist():
            path = PurePosixPath(member.filename)
            if path.suffix.lower() not in (".html", ".htm"):
                continue
            parts = tuple(unquote(part) for part in path.parts)
            folder = next((i for i, part in enumerate(parts) if part in REPAIR_FOLDERS), None)
            if folder is None:
                continue
            leaf = list(parts[folder + 1:])
            if not leaf or any(part in ("", ".", "..") for part in leaf):
                continue
            if leaf[-1].lower() in ("index.html", "index.htm"):
                leaf.pop()
            else:
                leaf[-1] = leaf[-1][:-len(path.suffix)]
            if not leaf:
                continue
            page = ManualPage(archive.read(member).decode("utf-8-sig", errors="replace"))
            if page.heading and page.body:
                yield encoded_path(leaf), " ".join(page.heading), " ".join(page.body)


def numbered_archive_sections(archive, root):
    home = ManualPage(archive.read(root + "index.html").decode("utf-8-sig", errors="replace"))
    toc = next((href for href, title in home.links
                if title == "Repair and Diagnosis, all links on one page"
                and re.fullmatch(r"pages/\d+\.html", href)), None)
    if toc is None:
        raise ValueError("The offline archive lacks a Repair and Diagnosis table of contents")
    outline = ManualPage(archive.read(root + toc).decode("utf-8-sig", errors="replace"))
    for href, _ in outline.links:
        if not re.fullmatch(r"\.\./pages/\d+\.html", href):
            continue
        page = ManualPage(archive.read(root + href[3:]).decode("utf-8-sig", errors="replace"))
        breadcrumbs = [title for _, title in page.breadcrumbs]
        if MANUAL not in breadcrumbs:
            continue
        leaf = breadcrumbs[breadcrumbs.index(MANUAL) + 1:]
        if len(leaf) > 1 and page.heading and page.body:
            yield encoded_path(leaf), " ".join(page.heading), " ".join(page.body)


def owner_sections(filename):
    try:
        import pypdfium2 as pdfium
    except ModuleNotFoundError as error:
        raise ValueError("Importing the owner's manual requires pypdfium2") from error

    try:
        with pdfium.PdfDocument(filename) as doc:
            chapters = {}
            for bookmark in doc.get_toc():
                if bookmark.level == 0:
                    destination = bookmark.get_dest()
                    if destination is not None:
                        chapters[destination.get_index()] = bookmark.get_title()

            chapter = OWNER_TITLE
            for index in range(len(doc)):
                with closing(doc[index]) as page, closing(page.get_textpage()) as text:
                    body = " ".join(text.get_text_bounded().split())
                if index == 0 and not re.search(r"2014 E[-‑–]SERIES Owner", body, re.I):
                    raise ValueError(f"Expected the 2014 E-Series owner's manual: {filename}")
                chapter = chapters.get(index, chapter)
                yield chapter, OWNER_TITLE, body, OWNER, f"#page={index + 1}"
    except pdfium.PdfiumError as error:
        raise ValueError(f"Could not read the owner's manual {filename}: {error}") from error


def bulletin_sections(filename):
    seen = set()
    with filename.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            number = row["nhtsa_id"]
            title = row["document_id"]
            identifier = number or title
            if not title or (number and not re.fullmatch(r"[0-9]+", number)):
                raise ValueError(f"Invalid bulletin identifier {identifier!r} in {filename}")
            if identifier in seen or not (number or row["pdf"]):
                raise ValueError(f"Duplicate or unsourced bulletin {identifier!r} in {filename}")
            seen.add(identifier)
            category = f'{row["issuer"]} · {row["component"]} · {row["models"]} · {row["date"]}'
            if number:
                category += f" · NHTSA {number}"
            body = " ".join(filter(None, (row["summary"], row["note"])))
            yield title, category, body, BULLETINS, f'{number}|{row["pdf"] or NHTSA_VEHICLE}'
    if not seen:
        raise ValueError(f"No bulletin entries found in {filename}")


def build(database, tocs, archives, owner=None, bulletins=None):
    records = {}
    for sources, sections in ((tocs, toc_sections), (archives, archive_sections)):
        for trim, filename in sources:
            count = 0
            for path, title, body in sections(Path(filename)):
                key = trim, path
                if key not in records or body and not records[key][1]:
                    records[key] = title, body
                count += 1
            if not count:
                raise ValueError(f"No workshop-manual sections found in {filename}")
    owner_pages = list(owner_sections(owner)) if owner is not None else []
    bulletin_records = list(bulletin_sections(bulletins)) if bulletins is not None else []
    if not records and not owner_pages and not bulletin_records:
        raise ValueError("Pass at least one --toc, --archive, --owner, or --bulletins input")

    database.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=database.parent, suffix=".sqlite", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with closing(sqlite3.connect(temporary)) as db, db:
            db.execute("""CREATE VIRTUAL TABLE sections USING fts5(
                          title, category, body, trim UNINDEXED, path UNINDEXED)""")
            db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?, ?)", (
                (title, unquote(path.rsplit("/", 2)[0]).replace("/", " > "), body, trim, path)
                for (trim, path), (title, body) in records.items()
            ))
            db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?, ?)", owner_pages)
            db.executemany("INSERT INTO sections VALUES (?, ?, ?, ?, ?)", bulletin_records)
        temporary.replace(database)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "sections": len({path for _, path in records}),
        "full_text_sections": len({path for (_, path), (_, body) in records.items() if body}),
        "variants": {trim: sum(key[0] == trim for key in records) for trim in TRIMS},
        "owner_pages": len(owner_pages),
        "bulletins": len(bulletin_records),
    }


def search(database, query, trim, limit):
    terms = re.findall(r"[^\W_]+", query)
    if not terms or limit < 1:
        raise ValueError("Use a search term and a positive result limit")
    if not database.is_file():
        raise ValueError(f"Index unavailable at {database}. Run build first.")
    expression = " AND ".join(f'"{term}"' for term in terms)
    with closing(sqlite3.connect(database)) as db:
        rows = db.execute("""SELECT title, category, trim, path,
                                    CASE WHEN trim = ? THEN body
                                         ELSE snippet(sections, 2, '', '', ' … ', 20) END, length(body)
                               FROM sections WHERE sections MATCH ? AND (? IS NULL OR trim = ?)
                               ORDER BY bm25(sections, 8.0, 3.0, 1.0), length(path), path, trim""",
                          (BULLETINS, expression, trim, trim))
        results = {}
        for title, category, variant, path, excerpt, body_length in rows:
            if path not in results and len(results) >= limit:
                continue
            result = results.setdefault(path, {"title": title, "category": category,
                                               "sources": {}, "full_text": {}})
            if variant == BULLETINS:
                number, url = path.split("|", 1)
                result["sources"][variant] = url
                if number:
                    result["nhtsa_id"] = number
            else:
                result["sources"][variant] = manual_url(variant, path)
                if variant == OWNER:
                    result["pdf_page"] = int(path.removeprefix("#page="))
            if body_length:
                result["full_text"][variant] = excerpt
    return list(results.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DATABASE)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="Import manuals and bulletin catalog")
    build_parser.add_argument("--toc", nargs=2, action="append", default=[], metavar=("TRIM", "HTML"))
    build_parser.add_argument("--archive", nargs=2, action="append", default=[], metavar=("TRIM", "ZIP"))
    build_parser.add_argument("--owner", type=Path, metavar="PDF", help="Import the 2014 Ford owner's manual")
    build_parser.add_argument("--bulletins", nargs="?", const=BULLETIN_CATALOG, type=Path, metavar="CSV",
                              help="Import the project bulletin catalog or a supplied CSV")
    search_parser = commands.add_parser("search", help="Find sections and original source URLs")
    search_parser.add_argument("query")
    search_source = search_parser.add_mutually_exclusive_group()
    search_source.add_argument("--trim", choices=TRIMS)
    search_source.add_argument("--owner", dest="trim", action="store_const", const=OWNER,
                               help="Search only the owner's manual")
    search_source.add_argument("--bulletins", dest="trim", action="store_const", const=BULLETINS,
                               help="Search only the bulletin catalog")
    search_parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    try:
        if args.command == "build":
            if any(trim not in TRIMS for trim, _ in args.toc + args.archive):
                raise ValueError("Use XL or XLT as the trim of each input file")
            output = build(args.db, args.toc, args.archive, args.owner, args.bulletins)
        else:
            output = search(args.db, args.query, args.trim, args.limit)
    except (ValueError, OSError, sqlite3.Error, BadZipFile, KeyError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
