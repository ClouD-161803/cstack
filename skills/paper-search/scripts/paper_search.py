#!/usr/bin/python3
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

DESCRIPTION = 'Search arXiv, Crossref, and OpenAlex, and read an arXiv paper, over plain HTTP.'

def mailto():
    return os.environ.get("PAPER_SEARCH_MAILTO", "").strip()


def user_agent():
    return "cstack-paper-search/1.0" + (" (mailto:%s)" % mailto() if mailto() else "")

ARXIV_API = "https://export.arxiv.org/api/query"
ARXIV_PDF = "https://arxiv.org/pdf/"
CROSSREF = "https://api.crossref.org/works"
OPENALEX = "https://api.openalex.org/works"
OPENALEX_FIELDS = ("id,doi,title,publication_year,publication_date,type,cited_by_count,authorships,"
                   "primary_location,locations,best_oa_location,biblio,abstract_inverted_index")
NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
FIELD_QUERY = re.compile(r"\b(ti|au|abs|co|jr|cat|rn|id|all):")
NEW_ID = re.compile(r"\d{4}\.\d{4,5}(v\d+)?")
OLD_ID = re.compile(r"[a-z-]+(\.[A-Z]{2})?/\d{7}(v\d+)?")


class Failure(Exception):
    pass


def fetch(url, timeout=30):
    for attempt in range(3):
        http_request = urllib.request.Request(url, headers={"User-Agent": user_agent()})
        try:
            with urllib.request.urlopen(http_request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise Failure("not found: %s" % url)
            if e.code in (429, 503) and attempt < 2:
                wait = e.headers.get("Retry-After", "")
                time.sleep(min(int(wait), 30) if wait.isdigit() else 5 * (attempt + 1))
                continue
            raise Failure("HTTP %d from %s" % (e.code, url))
        except urllib.error.URLError as e:
            raise Failure("cannot reach %s: %s" % (url, e.reason))


def squash(text):
    return re.sub(r"\s+", " ", text or "").strip()


def strip_markup(text):
    return squash(html.unescape(re.sub(r"<[^>]+>", " ", text or ""))) or None


def arxiv_query(query):
    if FIELD_QUERY.search(query):
        return query
    return " AND ".join("all:" + word for word in query.split())


def arxiv_search_url(query, count=10, sort="relevance", order="descending"):
    return ARXIV_API + "?" + urllib.parse.urlencode({
        "search_query": arxiv_query(query), "start": 0, "max_results": count, "sortBy": sort, "sortOrder": order})


def arxiv_id(text):
    cleaned = text.strip()
    cleaned = re.sub(r"^(https?://)?(www\.|export\.)?arxiv\.org/(abs|pdf|html)/", "", cleaned)
    cleaned = re.sub(r"^arxiv:", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\.pdf$", "", cleaned).rstrip("/")
    if NEW_ID.fullmatch(cleaned) or OLD_ID.fullmatch(cleaned):
        return cleaned
    raise Failure("not an arXiv identifier: %s" % text)


def parse_arxiv(body):
    root = ET.fromstring(body)
    out = []
    for entry in root.findall("a:entry", NS):
        def text(path):
            node = entry.find(path, NS)
            return squash(node.text) if node is not None and node.text else None
        abs_url = text("a:id") or ""
        pdf = next((arxiv_link.get("href") for arxiv_link in entry.findall("a:link", NS) if arxiv_link.get("title") == "pdf"), None)
        primary = entry.find("arxiv:primary_category", NS)
        out.append({
            "id": abs_url.rsplit("/abs/", 1)[-1] or None,
            "title": text("a:title"),
            "authors": [squash(author.text) for author in entry.findall("a:author/a:name", NS)],
            "published": text("a:published"),
            "updated": text("a:updated"),
            "primary_category": primary.get("term") if primary is not None else None,
            "doi": text("arxiv:doi"),
            "journal_ref": text("arxiv:journal_ref"),
            "comment": text("arxiv:comment"),
            "abs_url": abs_url.replace("http://", "https://", 1) or None,
            "pdf_url": pdf,
            "summary": text("a:summary"),
        })
    return out


def pdf_text(pdf):
    tool = shutil.which("pdftotext") or "/opt/homebrew/bin/pdftotext"
    if not os.path.exists(tool):
        raise Failure("pdftotext not found: install Homebrew's poppler")
    with tempfile.TemporaryDirectory(prefix="paper-search-") as temp_dir:
        path = os.path.join(temp_dir, "paper.pdf")
        with open(path, "wb") as f:
            f.write(pdf)
        completed = subprocess.run([tool, "-enc", "UTF-8", path, "-"], capture_output=True)
    if completed.returncode:
        raise Failure("pdftotext failed: %s" % completed.stderr.decode(errors="replace").strip())
    return completed.stdout.decode("utf-8", errors="replace").replace("\f", "\n\n").strip()


def read_arxiv(ident, abstract_only=False):
    paper_id = arxiv_id(ident)
    found = parse_arxiv(fetch(ARXIV_API + "?" + urllib.parse.urlencode({"id_list": paper_id})))
    if not found or not found[0]["title"]:
        raise Failure("arXiv has no record %s" % paper_id)
    paper_info = found[0]
    lines = ["Title: %s" % paper_info["title"], "Authors: %s" % ", ".join(paper_info["authors"]), "arXiv: %s" % paper_info["id"]]
    lines += ["%s: %s" % (field, paper_info[field]) for field in ("published", "doi", "journal_ref") if paper_info[field]]
    lines += ["", "Abstract: %s" % paper_info["summary"]]
    if not abstract_only:
        pdf = fetch(ARXIV_PDF + paper_id, timeout=120)
        if not pdf.startswith(b"%PDF"):
            raise Failure("arXiv did not return a PDF for %s" % paper_id)
        lines += ["", "Full text:", "", pdf_text(pdf)]
    return "\n".join(lines) + "\n"


def crossref_search_url(query, count=10, filter_expr=None, sort=None, order=None):
    params = {"query": query, "rows": count}
    if mailto():
        params["mailto"] = mailto()
    params.update({field: value for field, value in (("filter", filter_expr), ("sort", sort), ("order", order)) if value})
    return CROSSREF + "?" + urllib.parse.urlencode(params)


def crossref_doi_url(doi):
    plain_doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.I)
    url = CROSSREF + "/" + urllib.parse.quote(plain_doi, safe="/")
    return url + "?" + urllib.parse.urlencode({"mailto": mailto()}) if mailto() else url


def date_parts(item, *keys):
    for key in keys:
        parts = ((item.get(key) or {}).get("date-parts") or [[None]])[0]
        if parts and parts[0]:
            return "-".join("%02d" % part if i else str(part) for i, part in enumerate(parts))
    return None


def first(values):
    return values[0] if values else None


def parse_crossref_item(crossref_work):
    pdfs = []
    for link in crossref_work.get("link") or []:
        if link.get("content-type") == "application/pdf" and link.get("URL") not in pdfs:
            pdfs.append(link["URL"])
    relation = {relation_kind: [target.get("id") for target in targets] for relation_kind, targets in (crossref_work.get("relation") or {}).items()
                if relation_kind in ("has-preprint", "is-preprint-of", "has-version", "is-version-of")}
    return {
        "doi": crossref_work.get("DOI"),
        "title": first(crossref_work.get("title")),
        "authors": [squash("%s %s" % (author.get("given", ""), author.get("family", ""))) or author.get("name")
                    for author in crossref_work.get("author") or []],
        "journal": first(crossref_work.get("container-title")),
        "volume": crossref_work.get("volume"),
        "issue": crossref_work.get("issue"),
        "pages": crossref_work.get("page"),
        "article_number": crossref_work.get("article-number"),
        "published": date_parts(crossref_work, "issued", "published"),
        "published_print": date_parts(crossref_work, "published-print"),
        "published_online": date_parts(crossref_work, "published-online"),
        "type": crossref_work.get("type"),
        "publisher": crossref_work.get("publisher"),
        "url": crossref_work.get("URL"),
        "cited_by": crossref_work.get("is-referenced-by-count"),
        "pdf_links": pdfs,
        "relation": relation,
        "abstract": strip_markup(crossref_work.get("abstract")),
    }


def parse_crossref_search(body):
    return [parse_crossref_item(crossref_work) for crossref_work in json.loads(body)["message"].get("items", [])]


def parse_crossref_work(body):
    return parse_crossref_item(json.loads(body)["message"])


def openalex_search_url(query, count=10, filter_expr=None):
    params = {"search": query, "per-page": count, "select": OPENALEX_FIELDS}
    if mailto():
        params["mailto"] = mailto()
    if filter_expr:
        params["filter"] = filter_expr
    return OPENALEX + "?" + urllib.parse.urlencode(params)


def abstract_from_index(index):
    if not index:
        return None
    words = sorted((position, word) for word, positions in index.items() for position in positions)
    return " ".join(word for _, word in words)


def bare_doi(url):
    return re.sub(r"^https?://doi\.org/", "", url) if url else None


def parse_openalex_work(work):
    primary_loc = work.get("primary_location") or {}
    best = work.get("best_oa_location") or {}
    biblio = work.get("biblio") or {}
    pages = "-".join(part for part in (biblio.get("first_page"), biblio.get("last_page")) if part) or None
    locations = [{"source": (location_info.get("source") or {}).get("display_name"), "version": location_info.get("version"),
                  "landing_page_url": location_info.get("landing_page_url"), "pdf_url": location_info.get("pdf_url")}
                 for location_info in work.get("locations") or []]
    return {
        "id": (work.get("id") or "").rsplit("/", 1)[-1] or None,
        "doi": bare_doi(work.get("doi")),
        "title": work.get("title"),
        "authors": [(authorship.get("author") or {}).get("display_name") for authorship in work.get("authorships") or []],
        "year": work.get("publication_year"),
        "published": work.get("publication_date"),
        "type": work.get("type"),
        "venue": (primary_loc.get("source") or {}).get("display_name"),
        "volume": biblio.get("volume"),
        "issue": biblio.get("issue"),
        "pages": pages,
        "cited_by": work.get("cited_by_count"),
        "pdf_url": best.get("pdf_url") or next((location["pdf_url"] for location in locations if location["pdf_url"]), None),
        "locations": locations,
        "abstract": abstract_from_index(work.get("abstract_inverted_index")),
    }


def parse_openalex_search(body):
    return [parse_openalex_work(work) for work in json.loads(body).get("results", [])]


def main(argv=None):
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    subparsers = parser.add_subparsers(dest="cmd", required=True)
    subparser = subparsers.add_parser("arxiv", help="search arXiv")
    subparser.add_argument("query")
    subparser.add_argument("-n", type=int, default=10)
    subparser.add_argument("--sort", default="relevance", choices=("relevance", "submittedDate", "lastUpdatedDate"))
    subparser.add_argument("--order", default="descending", choices=("descending", "ascending"))
    subparser = subparsers.add_parser("read-arxiv", help="print an arXiv paper as text")
    subparser.add_argument("id")
    subparser.add_argument("--abstract", action="store_true", help="print the metadata and abstract only")
    subparser = subparsers.add_parser("crossref", help="search Crossref")
    subparser.add_argument("query")
    subparser.add_argument("-n", type=int, default=10)
    subparser.add_argument("--filter", help="e.g. from-pub-date:2020,type:journal-article")
    subparser.add_argument("--sort", help="relevance, published, updated, deposited, is-referenced-by-count")
    subparser.add_argument("--order", choices=("asc", "desc"))
    subparser = subparsers.add_parser("doi", help="look up one DOI in Crossref")
    subparser.add_argument("doi")
    subparser = subparsers.add_parser("openalex", help="search OpenAlex")
    subparser.add_argument("query")
    subparser.add_argument("-n", type=int, default=10)
    subparser.add_argument("--filter", help="e.g. publication_year:2020,is_oa:true")
    args = parser.parse_args(argv)

    try:
        if args.cmd == "read-arxiv":
            sys.stdout.write(read_arxiv(args.id, args.abstract))
            return 0
        if args.cmd == "arxiv":
            out = parse_arxiv(fetch(arxiv_search_url(args.query, args.n, args.sort, args.order)))
        elif args.cmd == "crossref":
            out = parse_crossref_search(fetch(crossref_search_url(args.query, args.n, args.filter, args.sort, args.order)))
        elif args.cmd == "doi":
            out = parse_crossref_work(fetch(crossref_doi_url(args.doi)))
        else:
            out = parse_openalex_search(fetch(openalex_search_url(args.query, args.n, args.filter)))
    except (Failure, ET.ParseError, ValueError, KeyError) as e:
        print("paper_search: %s" % e, file=sys.stderr)
        return 1
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
