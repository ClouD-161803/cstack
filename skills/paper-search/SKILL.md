---
name: paper-search
description: Use whenever you need scholarly metadata or the text of a paper for a task, e.g. papers on a topic, the published version of a preprint, the pages of a DOI, or an open-access PDF. Use on "find papers on", "search arXiv", "look up this DOI", "is there a published version", "find the PDF of", "read this arXiv paper", and "what does this paper say".
---

# Search papers on arXiv, Crossref, and OpenAlex

Query all three services through `scripts/paper_search.py` of this skill, whose commands are printed with `--help`. Where `PAPER_SEARCH_MAILTO` is set to an email address, it is sent to Crossref and OpenAlex, which then answer from their faster polite pool.

## Which service to ask

- OpenAlex is the best first search for a topic or a title. In each record, `locations` is the list of hosted versions, i.e. the journal version next to the arXiv preprint and any repository copy, and `pdf_url` is the link of the best open-access PDF when one exists.
- Crossref is the source of the metadata of record, i.e. the journal, volume, issue, pages, article number, and dates of a DOI. `doi` accepts a bare DOI, a `doi:` prefix, or a `https://doi.org/` link. A preprint or published version is recorded in the `relation` field when the publisher deposited one.
- arXiv is the source of preprints, recent work, and full text. Every bare word of a query must match. arXiv stems words and ranks loosely, hence a title phrase or an author is found better through its field syntax, e.g. `'ti:"symplectic integrators"'` or `'au:wisdom AND ti:symplectic'`, which the script passes through unchanged.

## Rules

- Run one arXiv request at a time and never several in parallel, since arXiv answers a burst with HTTP 429. The script waits and retries a 429 or a 503 twice.
- A paper printed by `read-arxiv` is often 50 to 100 kB of text. Redirect it to a file in a scratch directory and read the file by range, or run `--abstract` first to see whether the paper is worth reading.
- The script writes nothing outside a temporary directory that it removes. To keep a PDF, download it with `curl -L -o <target path> "<pdf_url>"`.

## Harness notes

Codex runs the script inside its sandbox, where the network is off. In plain Codex, ask to run it outside the sandbox. In a sandbox whose network stays off for shell commands, use the web search of the harness instead.

## Tests

`tests/paper-search.test.py` runs the parsers and the command line on responses saved from the three services in `tests/fixtures/`, without the network. Run it after any change to the script with

```bash
python3 <this skill>/tests/paper-search.test.py
```
