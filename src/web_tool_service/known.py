"""The table of known sites, and nothing else.

A new site is one new entry in SITES. Read its terms first: no advice leads to a way that may
not be used by a model. The first entry that fits counts, so one for a subdomain stands before
that of its parent."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Entry:
    # With all their subdomains.
    hosts: tuple[str, ...]
    # For the model, word for word. At most 250 characters, without a full stop at the end.
    advice: str
    # When somebody last saw that it is true.
    checked: date
    # How the addresses of the official way begin, if it is on one of the hosts or needs a key.
    way: str | None = None
    needs_key: bool = False
    # Nothing is sent to a closed site, unless the user has a key for it.
    closed: bool = False
    # An address, and a pattern for what it answers, or for the message if it refuses.
    check: tuple[str, str] | None = None
    # Whether the advice is also for a page with enough text, as what was asked for is often
    # not in it.
    on_full_pages: bool = False


_PAPERS = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:"
_PAPERS_END = "&format=json&resultType=core"

SITES: tuple[Entry, ...] = (
    Entry(
        hosts=("crates.io",),
        advice="For a Rust crate, fetch https://crates.io/api/v1/crates/<name>",
        checked=date(2027, 1, 2),
        way="https://crates.io/api/",
        check=("https://crates.io/api/v1/crates/ureq", '"ureq"'),
    ),
    Entry(
        hosts=("npmjs.com",),
        advice="For an npm package, fetch https://registry.npmjs.org/<name>/latest",
        checked=date(2027, 1, 2),
        check=("https://registry.npmjs.org/express/latest", '"express"'),
    ),
    Entry(
        hosts=("pypi.org",),
        advice="For a Python package, fetch https://pypi.org/pypi/<name>/json",
        checked=date(2027, 1, 2),
        way="https://pypi.org/pypi/",
        check=("https://pypi.org/pypi/requests/json", '"requests"'),
    ),
    Entry(
        hosts=("bmj.com", "science.org", "jamanetwork.com"),
        advice="For a journal article with a DOI, its summary and links to free copies are at "
        f"{_PAPERS}<doi>{_PAPERS_END}",
        checked=date(2027, 1, 2),
        check=(f"{_PAPERS}10.1136/bmj.n71{_PAPERS_END}", "PRISMA"),
    ),
    Entry(
        hosts=("semanticscholar.org",),
        advice="To look for scientific papers, fetch "
        "https://api.openalex.org/works?search=<words>&per-page=5",
        checked=date(2027, 1, 2),
        check=("https://api.openalex.org/works?search=PRISMA&per-page=5", '"results"'),
    ),
    Entry(
        hosts=("courtlistener.com", "casemine.com", "leagle.com", "dockets.justia.com"),
        advice="For decisions of US courts, fetch "
        "https://www.courtlistener.com/api/rest/v4/search/?q=<words>&type=o",
        checked=date(2027, 1, 2),
        way="https://www.courtlistener.com/api/",
        needs_key=True,
        # Without a key, that is the right answer.
        check=(
            "https://www.courtlistener.com/api/rest/v4/search/?q=copyright&type=o",
            "status 401",
        ),
    ),
    Entry(
        hosts=("search.sunbiz.org",),
        advice="No address of this register has worked for programs so far. "
        "Ask the user to look it up in a browser",
        checked=date(2027, 1, 2),
    ),
    Entry(
        hosts=("duckduckgo.com",),
        advice="To search the web, use search_web",
        checked=date(2027, 1, 2),
    ),
    Entry(
        hosts=("reddit.com", "redd.it"),
        advice="Reddit allows no programs, and has no interface that this service can use. "
        "Nothing was sent to Reddit, and its other addresses will not work either. "
        "Look for another source, or ask the user to read it in a browser",
        checked=date(2027, 1, 2),
        closed=True,
        check=("https://www.reddit.com/robots.txt", r"(?m)^Disallow: /\s*$"),
    ),
)
