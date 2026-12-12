#!/usr/bin/env python3
import contextlib
import importlib.util
import io
import os
import shutil
import unittest
from unittest import mock
import urllib.error
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
spec = importlib.util.spec_from_file_location("paper_search", HERE.parent / "scripts/paper_search.py")
paper_search = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paper_search)
HAVE_PDFTOTEXT = bool(shutil.which("pdftotext") or os.path.exists("/opt/homebrew/bin/pdftotext"))


def fixture(name):
    return (FIX / name).read_bytes()


def query_of(url):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)


class Urls(unittest.TestCase):
    def test_arxiv_bare_words_must_all_match(self):
        self.assertEqual(paper_search.arxiv_query("symplectic integrators"), "all:symplectic AND all:integrators")

    def test_arxiv_field_syntax_passes_through(self):
        query_text = 'ti:"symplectic integrators" AND au:wisdom'
        self.assertEqual(paper_search.arxiv_query(query_text), query_text)

    def test_arxiv_search_options_reach_the_query(self):
        self.assertEqual(query_of(paper_search.arxiv_search_url("halo orbit", 3, "submittedDate", "ascending")), {
            "search_query": ["all:halo AND all:orbit"], "start": ["0"], "max_results": ["3"],
            "sortBy": ["submittedDate"], "sortOrder": ["ascending"]})

    def test_requests_carry_the_mailto_of_the_environment(self):
        with mock.patch.dict(os.environ, {"PAPER_SEARCH_MAILTO": "me@localhost"}):
            for url in (paper_search.crossref_search_url("x"), paper_search.crossref_doi_url("10.1/x"), paper_search.openalex_search_url("x")):
                self.assertEqual(query_of(url)["mailto"], ["me@localhost"], url)
            self.assertIn("mailto:me@localhost", paper_search.user_agent())

    def test_requests_carry_no_mailto_without_the_environment(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            for url in (paper_search.crossref_search_url("x"), paper_search.crossref_doi_url("10.1/x"), paper_search.openalex_search_url("x")):
                self.assertNotIn("mailto", query_of(url), url)
            self.assertNotIn("mailto", paper_search.user_agent())

    def test_crossref_search_options_reach_the_query(self):
        params = query_of(paper_search.crossref_search_url("halo", 5, "type:journal-article", "published", "desc"))
        self.assertEqual((params["query"], params["rows"], params["filter"], params["sort"], params["order"]),
                         (["halo"], ["5"], ["type:journal-article"], ["published"], ["desc"]))
        self.assertNotIn("filter", query_of(paper_search.crossref_search_url("halo")))

    def test_openalex_asks_only_for_the_fields_it_reads(self):
        params = query_of(paper_search.openalex_search_url("halo", 4, "publication_year:2020"))
        self.assertEqual((params["search"], params["per-page"], params["filter"]), (["halo"], ["4"], ["publication_year:2020"]))
        self.assertIn("abstract_inverted_index", params["select"][0])

    def test_doi_url_drops_any_resolver_prefix(self):
        for doi in ("10.1088/0951-7715/5/2/011", "https://doi.org/10.1088/0951-7715/5/2/011",
                    "doi:10.1088/0951-7715/5/2/011", " https://dx.doi.org/10.1088/0951-7715/5/2/011 "):
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(paper_search.crossref_doi_url(doi),
                                 "https://api.crossref.org/works/10.1088/0951-7715/5/2/011", doi)


class ArxivIds(unittest.TestCase):
    def test_every_accepted_form(self):
        cases = {"2106.12345": "2106.12345", "2106.12345v2": "2106.12345v2", "arXiv:1506.01084": "1506.01084",
                 "https://arxiv.org/abs/1506.01084": "1506.01084", "http://arxiv.org/pdf/1506.01084v1.pdf":
                 "1506.01084v1", "arxiv.org/html/2401.00001v3/": "2401.00001v3", "math/0601001": "math/0601001",
                 "math.DS/0601001v2": "math.DS/0601001v2"}
        for given, want in cases.items():
            self.assertEqual(paper_search.arxiv_id(given), want, given)

    def test_anything_else_is_refused(self):
        for bad in ("", "1234", "https://example.org/abs/2106.12345", "2106.12345; ls", "../2106.12345"):
            with self.assertRaises(paper_search.Failure, msg=bad):
                paper_search.arxiv_id(bad)


class Parsing(unittest.TestCase):
    def test_arxiv_feed(self):
        records = paper_search.parse_arxiv(fixture("arxiv-search.xml"))
        self.assertEqual([record["id"] for record in records], ["1007.4036v2", "1811.09984v4"])
        record = records[0]
        self.assertEqual(record["title"], "Symplectic reduction of quasi-morphisms and quasi-states")
        self.assertEqual(record["authors"], ["Matthew Strom Borman"])
        self.assertEqual(record["doi"], "10.4310/JSG.2012.v10.n2.a4")
        self.assertEqual(record["journal_ref"], "J. Symplectic Geom. 10(2):225-246, 2012")
        self.assertEqual(record["primary_category"], "math.SG")
        self.assertEqual(record["abs_url"], "https://arxiv.org/abs/1007.4036v2")
        self.assertEqual(record["pdf_url"], "https://arxiv.org/pdf/1007.4036v2")
        self.assertTrue(record["summary"].startswith("We prove that quasi-morphisms"))

    def test_crossref_search(self):
        records = paper_search.parse_crossref_search(fixture("crossref-search.json"))
        self.assertEqual([record["doi"] for record in records], ["10.1007/978-94-011-5510-6_20", "10.1007/978-94-011-2030-2_3"])
        record = records[0]
        self.assertEqual((record["title"], record["authors"], record["journal"], record["pages"], record["published"], record["type"]),
                         ("Symplectic Integrators for Hill’s Lunar Problem", ["J. Waldvogel"],
                          "The Dynamical Behaviour of our Planetary System", "291-305", "1997", "book-chapter"))

    def test_crossref_work(self):
        record = paper_search.parse_crossref_work(fixture("crossref-doi.json"))
        self.assertEqual((record["doi"], record["title"], record["journal"], record["volume"], record["issue"], record["pages"]),
                         ("10.1038/nature12373", "Nanometre-scale thermometry in a living cell", "Nature", "500",
                          "7460", "54-58"))
        self.assertEqual((record["published"], record["published_print"], record["published_online"]),
                         ("2013-07-31", "2013-08", "2013-07-31"))
        self.assertEqual(record["authors"][:2], ["G. Kucsko", "P. C. Maurer"])
        self.assertEqual(record["pdf_links"], ["http://www.nature.com/articles/nature12373.pdf"])

    def test_crossref_abstract_markup_and_preprint_relation(self):
        record = paper_search.parse_crossref_item({
            "DOI": "10.1/x",
            "abstract": "<jats:title>Abstract</jats:title><jats:p>Halo orbits &amp; tori.</jats:p>",
            "relation": {"has-preprint": [{"id-type": "doi", "id": "10.48550/arXiv.2106.12345"}],
                         "cites": [{"id-type": "doi", "id": "10.1/y"}]}})
        self.assertEqual(record["abstract"], "Abstract Halo orbits & tori.")
        self.assertEqual(record["relation"], {"has-preprint": ["10.48550/arXiv.2106.12345"]})
        self.assertIsNone(record["title"])

    def test_openalex_search(self):
        records = paper_search.parse_openalex_search(fixture("openalex-search.json"))
        self.assertEqual([record["id"] for record in records], ["W1864108573", "W2086041453"])
        whfast, correctors = records
        self.assertEqual((whfast["doi"], whfast["venue"], whfast["year"], whfast["pages"]),
                         ("10.1093/mnras/stv1257", "Monthly Notices of the Royal Astronomical Society", 2015, "376-388"))
        self.assertIn({"source": "arXiv (Cornell University)", "version": "submittedVersion",
                       "landing_page_url": "https://arxiv.org/abs/1506.01084",
                       "pdf_url": "https://arxiv.org/pdf/1506.01084"}, whfast["locations"])
        self.assertTrue(whfast["abstract"].startswith("We present whfast, a fast and accurate"))
        self.assertEqual((correctors["doi"], correctors["authors"], correctors["pdf_url"]),
                         ("10.1086/500829", ["Jack Wisdom"], "https://iopscience.iop.org/article/10.1086/500829/pdf"))

    def test_openalex_pdf_falls_back_to_a_location(self):
        record = paper_search.parse_openalex_work({"best_oa_location": None, "locations": [
            {"source": None, "pdf_url": None}, {"source": {"display_name": "arXiv"}, "pdf_url": "https://arxiv.org/pdf/1"}]})
        self.assertEqual(record["pdf_url"], "https://arxiv.org/pdf/1")

    def test_abstract_from_index(self):
        self.assertEqual(paper_search.abstract_from_index({"orbits": [1, 3], "Halo": [0], "and": [2]}), "Halo orbits and orbits")
        self.assertIsNone(paper_search.abstract_from_index(None))


class Commands(unittest.TestCase):
    def run_main(self, argv, answers):
        seen = []

        def fake_fetch(url, timeout=30):
            seen.append(url)
            for prefix, name in answers:
                if url.startswith(prefix):
                    return fixture(name)
            raise paper_search.Failure("not found: %s" % url)

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(paper_search, "fetch", fake_fetch), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = paper_search.main(argv)
        return code, out.getvalue(), err.getvalue(), seen

    def test_doi_prints_one_record(self):
        with mock.patch.dict(os.environ, {"PAPER_SEARCH_MAILTO": "me@localhost"}):
            code, out, _, seen = self.run_main(["doi", "doi:10.1038/nature12373"], [(paper_search.CROSSREF, "crossref-doi.json")])
        self.assertEqual(code, 0)
        self.assertIn('"title": "Nanometre-scale thermometry in a living cell"', out)
        self.assertEqual(seen, ["https://api.crossref.org/works/10.1038/nature12373?mailto=me%40localhost"])

    def test_a_missing_doi_exits_1_on_stderr(self):
        code, out, err, _ = self.run_main(["doi", "10.1/none"], [])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("paper_search: not found", err)

    @unittest.skipUnless(HAVE_PDFTOTEXT, "pdftotext is not installed")
    def test_read_arxiv_prints_metadata_abstract_and_text(self):
        code, out, err, seen = self.run_main(["read-arxiv", "https://arxiv.org/abs/1007.4036"],
                                             [(paper_search.ARXIV_API, "arxiv-search.xml"), (paper_search.ARXIV_PDF, "paper.pdf")])
        self.assertEqual(code, 0, err)
        self.assertEqual(seen, [paper_search.ARXIV_API + "?id_list=1007.4036", "https://arxiv.org/pdf/1007.4036"])
        self.assertTrue(out.startswith("Title: Symplectic reduction of quasi-morphisms and quasi-states\n"))
        self.assertIn("\nAbstract: We prove that quasi-morphisms", out)
        self.assertIn("\nFull text:\n\nCanned arXiv paper body", out)

    def test_read_arxiv_abstract_only_skips_the_pdf(self):
        code, out, _, seen = self.run_main(["read-arxiv", "1007.4036", "--abstract"],
                                           [(paper_search.ARXIV_API, "arxiv-search.xml")])
        self.assertEqual((code, len(seen)), (0, 1))
        self.assertNotIn("Full text:", out)

    def test_read_arxiv_refuses_a_page_that_is_not_a_pdf(self):
        code, _, err, _ = self.run_main(["read-arxiv", "1007.4036"],
                                        [(paper_search.ARXIV_API, "arxiv-search.xml"), (paper_search.ARXIV_PDF, "arxiv-search.xml")])
        self.assertEqual(code, 1)
        self.assertIn("did not return a PDF", err)

    def test_a_bad_id_fails_before_any_request(self):
        code, _, err, seen = self.run_main(["read-arxiv", "not-an-id"], [])
        self.assertEqual((code, seen), (1, []))
        self.assertIn("not an arXiv identifier", err)


class Fetch(unittest.TestCase):
    def test_a_429_is_retried_with_the_user_agent(self):
        calls = []

        class Body(io.BytesIO):
            def __exit__(self, *exc_info):
                return False

        def urlopen(http_request, timeout):
            calls.append(http_request.get_header("User-agent"))
            if len(calls) == 1:
                raise urllib.error.HTTPError(http_request.full_url, 429, "busy", {"Retry-After": "0"}, None)
            return Body(b"ok")

        with mock.patch.object(paper_search.urllib.request, "urlopen", urlopen), mock.patch.object(paper_search.time, "sleep") as sleep:
            self.assertEqual(paper_search.fetch("https://export.arxiv.org/api/query?x"), b"ok")
        self.assertEqual(calls, [paper_search.user_agent(), paper_search.user_agent()])
        sleep.assert_called_once_with(0)

    def test_other_http_errors_fail_at_once(self):
        def urlopen(http_request, timeout):
            raise urllib.error.HTTPError(http_request.full_url, 500, "boom", {}, None)

        with mock.patch.object(paper_search.urllib.request, "urlopen", urlopen), self.assertRaises(paper_search.Failure):
            paper_search.fetch("https://api.crossref.org/works?x")


if __name__ == "__main__":
    unittest.main()
