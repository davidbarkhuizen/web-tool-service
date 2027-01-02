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

# When the ways were first tried. Whoever looks at an entry again gives it a date of its own.
_CHECKED = date(2027, 1, 2)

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
        hosts=(
            "bmj.com",
            "science.org",
            "jamanetwork.com",
            "nejm.org",
            "thelancet.com",
            "cell.com",
        ),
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
    Entry(
        hosts=("github.com",),
        advice="For a file of a GitHub repository as plain text, fetch "
        "https://raw.githubusercontent.com/<owner>/<repo>/<branch>/<path>",
        checked=_CHECKED,
        check=("https://raw.githubusercontent.com/rust-lang/rust/HEAD/README.md", "(?i)compiler"),
    ),
    Entry(
        hosts=(
            "openalex.org",
            "sciencedirect.com",
            "onlinelibrary.wiley.com",
            "tandfonline.com",
            "sagepub.com",
            "academic.oup.com",
            "dl.acm.org",
            "ieeexplore.ieee.org",
            "pubs.acs.org",
            "researchgate.net",
        ),
        advice="For a paper with a DOI, its authors, date, citations and the address of a free "
        "copy are at https://api.openalex.org/works/doi:<doi>",
        checked=_CHECKED,
        way="https://api.openalex.org/",
        check=("https://api.openalex.org/works/doi:10.1136/bmj.n71", "PRISMA"),
    ),
    Entry(
        hosts=("gleif.org", "opencorporates.com", "opengovus.com"),
        advice="For a company that has an LEI, its legal name, address, register number and "
        "status are at https://api.gleif.org/api/v1/lei-records?filter[fulltext]=<name>",
        checked=_CHECKED,
        way="https://api.gleif.org/",
        check=("https://api.gleif.org/api/v1/lei-records?filter[fulltext]=Siemens", '"legalName"'),
    ),
    Entry(
        hosts=("search-uk-sanctions-list.service.gov.uk", "sanctionslist.fcdo.gov.uk"),
        advice="For persons, firms and ships under UK sanctions, fetch "
        "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv with find set to the name",
        checked=_CHECKED,
        way="https://sanctionslist.fcdo.gov.uk/docs/",
        check=("https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv", "Unique ID"),
    ),
    Entry(
        hosts=("hn.algolia.com", "news.ycombinator.com"),
        advice="To search Hacker News, fetch "
        "https://hn.algolia.com/api/v1/search?query=<words>&tags=story, and for a whole thread "
        "https://hn.algolia.com/api/v1/items/<id>",
        checked=_CHECKED,
        way="https://hn.algolia.com/api/",
        check=("https://hn.algolia.com/api/v1/search?query=rust&tags=story", '"nbHits"'),
    ),
    Entry(
        hosts=("federalregister.gov", "ecfr.gov"),
        advice="For US rules and notices, fetch "
        "https://www.federalregister.gov/api/v1/documents.json?conditions[term]=<words>, and for "
        "a rule in force "
        "https://www.ecfr.gov/api/versioner/v1/full/<date>/title-<n>.xml?part=<p>&section=<s>",
        checked=_CHECKED,
        way="https://www.federalregister.gov/api/",
        check=(
            "https://www.ecfr.gov/api/versioner/v1/full/2026-12-01/title-15.xml?part=734&section=734.3",
            "(?i)items subject to the EAR",
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("worldbank.org", "imf.org", "unctad.org"),
        advice="For yearly figures of a country, such as GDP (NY.GDP.MKTP.CD) or inflation "
        "(FP.CPI.TOTL.ZG), fetch "
        "https://api.worldbank.org/v2/country/<ISO code>/indicator/<indicator>?format=json",
        checked=_CHECKED,
        way="https://api.worldbank.org/",
        check=(
            "https://api.worldbank.org/v2/country/ZA/indicator/NY.GDP.MKTP.CD?format=json&per_page=2",
            "South Africa",
        ),
    ),
    Entry(
        hosts=("arxiv.org",),
        advice="To search arXiv, fetch "
        "https://export.arxiv.org/api/query?search_query=all:<words>&sortBy=submittedDate, and "
        "for known papers https://export.arxiv.org/api/query?id_list=<id>,<id>",
        checked=_CHECKED,
        way="https://export.arxiv.org/api/",
        check=(
            "https://export.arxiv.org/api/query?id_list=1706.03762",
            "Attention Is All You Need",
        ),
    ),
    Entry(
        hosts=("crossref.org", "doi.org"),
        advice="For the publisher's record of a DOI, with authors, date, journal and references, "
        "fetch https://api.crossref.org/works/<doi>",
        checked=_CHECKED,
        way="https://api.crossref.org/",
        check=("https://api.crossref.org/works/10.1136/bmj.n71", "PRISMA"),
    ),
    Entry(
        hosts=("nvd.nist.gov", "services.nvd.nist.gov"),
        advice="For a CVE with severity and affected versions, fetch "
        "https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=<CVE>",
        checked=_CHECKED,
        way="https://services.nvd.nist.gov/rest/",
        check=(
            "https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2024-3094",
            "(?i)liblzma",
        ),
    ),
    Entry(
        hosts=("opensanctions.org",),
        advice="For a name on any of the world's sanctions lists (free for non-commercial use), "
        "fetch https://data.opensanctions.org/datasets/latest/sanctions/targets.simple.csv with "
        "find set to the name",
        checked=_CHECKED,
        way="https://data.opensanctions.org/datasets/",
        check=(
            "https://data.opensanctions.org/datasets/latest/sanctions/targets.simple.csv",
            '"first_seen"',
        ),
    ),
    Entry(
        hosts=("huggingface.co",),
        advice="For a model on Hugging Face, with licence, size, files and downloads, fetch "
        "https://huggingface.co/api/models/<owner>/<name>",
        checked=_CHECKED,
        way="https://huggingface.co/api/",
        check=("https://huggingface.co/api/models/openai-community/gpt2", '"pipeline_tag"'),
    ),
    Entry(
        hosts=("endoflife.date",),
        advice="For the versions of a product and the end of their support, fetch "
        "https://endoflife.date/api/<product>.json",
        checked=_CHECKED,
        way="https://endoflife.date/api/",
        check=("https://endoflife.date/api/python.json", '"releaseDate"'),
    ),
    Entry(
        hosts=("pubmed.ncbi.nlm.nih.gov", "eutils.ncbi.nlm.nih.gov"),
        advice="For the summary of a PubMed article, fetch "
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=<number>&rettype=abstract&retmode=text",
        checked=_CHECKED,
        way="https://eutils.ncbi.nlm.nih.gov/entrez/",
        check=(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=33782057&rettype=abstract&retmode=text",
            "PRISMA",
        ),
    ),
    Entry(
        hosts=("hub.docker.com",),
        advice="For the tags of a Docker image with dates and sizes, fetch "
        "https://hub.docker.com/v2/repositories/<owner>/<name>/tags?page_size=10, with library as "
        "owner of official images",
        checked=_CHECKED,
        way="https://hub.docker.com/v2/",
        check=(
            "https://hub.docker.com/v2/repositories/library/debian/tags?page_size=3",
            '"last_updated"',
        ),
    ),
    Entry(
        hosts=("mvnrepository.com", "search.maven.org", "central.sonatype.com"),
        advice="For a Java or Kotlin library, fetch "
        "https://search.maven.org/solrsearch/select?q=g:<group>+AND+a:<artifact>&rows=5&wt=json",
        checked=_CHECKED,
        way="https://search.maven.org/solrsearch/",
        check=(
            "https://search.maven.org/solrsearch/select?q=g:com.google.guava+AND+a:guava&rows=2&wt=json",
            '"latestVersion"',
        ),
    ),
    Entry(
        hosts=("rfc-editor.org", "datatracker.ietf.org"),
        advice="For the status of an RFC and what replaced it, fetch "
        "https://www.rfc-editor.org/rfc/rfc<number>.json",
        checked=_CHECKED,
        check=("https://www.rfc-editor.org/rfc/rfc9110.json", "HTTP Semantics"),
    ),
    Entry(
        hosts=("cve.org", "cve.mitre.org", "cveawg.mitre.org"),
        advice="For the official record of a CVE, fetch https://cveawg.mitre.org/api/cve/<CVE>",
        checked=_CHECKED,
        way="https://cveawg.mitre.org/api/",
        check=("https://cveawg.mitre.org/api/cve/CVE-2024-3094", '"cveMetadata"'),
    ),
    Entry(
        hosts=("cisa.gov",),
        advice="To see whether a hole is known to be exploited, fetch "
        "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json with "
        "find set to the CVE or product",
        checked=_CHECKED,
        way="https://www.cisa.gov/sites/default/files/feeds/",
        check=(
            "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
            '"dateAdded"',
        ),
    ),
    Entry(
        hosts=("first.org",),
        advice="For the probability that a CVE will be exploited (EPSS), fetch "
        "https://api.first.org/data/v1/epss?cve=<CVE>",
        checked=_CHECKED,
        way="https://api.first.org/data/",
        check=("https://api.first.org/data/v1/epss?cve=CVE-2024-3094", '"percentile"'),
    ),
    Entry(
        hosts=("gitlab.com",),
        advice="For a project on GitLab, fetch https://gitlab.com/api/v4/projects/<owner>%2F<name>",
        checked=_CHECKED,
        way="https://gitlab.com/api/",
        check=("https://gitlab.com/api/v4/projects/gitlab-org%2Fgitlab-runner", '"star_count"'),
        on_full_pages=True,
    ),
    Entry(
        hosts=("ec.europa.eu",),
        advice="For EU statistics, fetch "
        "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/<dataset>?geo=<CC>&lastTimePeriod=1, "
        "and to check a VAT number "
        "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/<CC>/vat/<number>",
        checked=_CHECKED,
        way="https://ec.europa.eu/eurostat/api/",
        check=("https://ec.europa.eu/taxation_customs/vies/rest-api/ms/IE/vat/6388047V", "GOOGLE"),
    ),
    Entry(
        hosts=("scsanctions.un.org", "main.un.org"),
        advice="For persons and groups under UN sanctions, fetch "
        "https://scsanctions.un.org/resources/xml/en/consolidated.xml with find set to the name",
        checked=_CHECKED,
        way="https://scsanctions.un.org/resources/",
        check=("https://scsanctions.un.org/resources/xml/en/consolidated.xml", "<FIRST_NAME>"),
    ),
    Entry(
        hosts=("hudoc.echr.coe.int",),
        advice="For judgments of the European Court of Human Rights, fetch "
        'https://hudoc.echr.coe.int/app/query/results?query=contentsitename:ECHR%20AND%20appno:"<number>"&select=itemid,docname,kpdate&sort=&start=0&length=5',
        checked=_CHECKED,
        way="https://hudoc.echr.coe.int/app/",
        check=(
            "https://hudoc.echr.coe.int/app/query/results?query=contentsitename:ECHR%20AND%20appno:%225029/71%22&select=itemid,docname,kpdate&sort=&start=0&length=3",
            "KLASS",
        ),
    ),
    Entry(
        hosts=("parliament.uk",),
        advice="For a British MP or Lord, fetch "
        "https://members-api.parliament.uk/api/Members/Search?Name=<name>, and for debates "
        "https://hansard-api.parliament.uk/search.json?queryParameters.searchTerm=<words>&queryParameters.take=5",
        checked=_CHECKED,
        way="https://members-api.parliament.uk/",
        check=(
            "https://members-api.parliament.uk/api/Members/Search?Name=Starmer&take=1",
            "Sir Keir",
        ),
    ),
    Entry(
        hosts=("open-meteo.com", "accuweather.com", "weather.com"),
        advice="For a forecast (non-commercial use only), fetch "
        "https://api.open-meteo.com/v1/forecast?latitude=<n>&longitude=<n>&daily=temperature_2m_max,precipitation_sum&timezone=auto, "
        "and for the place https://geocoding-api.open-meteo.com/v1/search?name=<place>",
        checked=_CHECKED,
        way="https://api.open-meteo.com/",
        check=(
            "https://api.open-meteo.com/v1/forecast?latitude=-33.9&longitude=18.4&daily=temperature_2m_max&timezone=auto",
            '"daily_units"',
        ),
    ),
    Entry(
        # Terms read on 2 January 2027: no ban on programs; no republishing without consent.
        hosts=("resbank.co.za",),
        advice="For the newest South African inflation, interest and exchange rates, fetch "
        "https://custom.resbank.co.za/SarbWebApi/WebIndicators/HomePageRates",
        checked=_CHECKED,
        way="https://custom.resbank.co.za/SarbWebApi/",
        check=(
            "https://custom.resbank.co.za/SarbWebApi/WebIndicators/HomePageRates",
            '"SARB Policy Rate"',
        ),
    ),
    Entry(
        hosts=("pmg.org.za",),
        advice="For bills before the South African parliament, fetch "
        "https://api.pmg.org.za/bill/, and for its committees https://api.pmg.org.za/committee/",
        checked=_CHECKED,
        way="https://api.pmg.org.za/",
        check=("https://api.pmg.org.za/bill/", '"year"'),
    ),
    Entry(
        hosts=("oecd.org",),
        advice="For OECD figures, look for the dataset in "
        "https://sdmx.oecd.org/public/rest/dataflow/all/all/latest?detail=allstubs with find, "
        "then fetch "
        "https://sdmx.oecd.org/public/rest/data/<agency>,<id>,<version>/<key>?format=csv",
        checked=_CHECKED,
        way="https://sdmx.oecd.org/public/",
        check=(
            "https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,1.0/ZAF+USA..._Z.Y._T.Y_GE15..M?lastNObservations=1&format=csv",
            "OBS_VALUE",
        ),
    ),
    Entry(
        hosts=("data.ecb.europa.eu", "data-api.ecb.europa.eu"),
        advice="For ECB series such as exchange rates (EXR/D.USD.EUR.SP00.A), fetch "
        "https://data-api.ecb.europa.eu/service/data/<dataset>/<key>?lastNObservations=5&format=csvdata",
        checked=_CHECKED,
        way="https://data-api.ecb.europa.eu/service/",
        check=(
            "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?lastNObservations=2&format=csvdata",
            "OBS_VALUE",
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("ourworldindata.org",),
        advice="For the figures behind a chart, fetch "
        "https://ourworldindata.org/grapher/<name of the chart>.csv?csvType=filtered&country=~<ISO3 code>",
        checked=_CHECKED,
        check=(
            "https://ourworldindata.org/grapher/life-expectancy.csv?csvType=filtered&country=~ZAF",
            "South Africa",
        ),
    ),
    Entry(
        hosts=("who.int",),
        advice="For WHO health figures, find the code with "
        "https://ghoapi.azureedge.net/api/Indicator?$filter=contains(IndicatorName,'<word>'), "
        "then fetch "
        "https://ghoapi.azureedge.net/api/<code>?$filter=SpatialDim%20eq%20'<ISO3 code>'",
        checked=_CHECKED,
        check=(
            "https://ghoapi.azureedge.net/api/WHOSIS_000001?$filter=SpatialDim%20eq%20'ZAF'",
            '"NumericValue"',
        ),
    ),
    Entry(
        hosts=("clinicaltrials.gov",),
        advice="For clinical trials, fetch "
        "https://clinicaltrials.gov/api/v2/studies?query.term=<words or NCT number>&pageSize=3",
        checked=_CHECKED,
        way="https://clinicaltrials.gov/api/",
        check=(
            "https://clinicaltrials.gov/api/v2/studies?query.term=semaglutide&pageSize=1",
            '"protocolSection"',
        ),
    ),
    Entry(
        hosts=("fda.gov",),
        advice="For the official label of a medicine in the US, fetch "
        "https://api.fda.gov/drug/label.json?search=openfda.generic_name:<name>&limit=1",
        checked=_CHECKED,
        way="https://api.fda.gov/",
        check=(
            "https://api.fda.gov/drug/label.json?search=openfda.generic_name:metformin&limit=1",
            "indications_and_usage",
        ),
    ),
    Entry(
        hosts=("pubchem.ncbi.nlm.nih.gov",),
        advice="For a chemical compound, fetch "
        "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/<name>/property/MolecularFormula,MolecularWeight,IUPACName/JSON",
        checked=_CHECKED,
        way="https://pubchem.ncbi.nlm.nih.gov/rest/",
        check=(
            "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/aspirin/property/MolecularFormula,MolecularWeight,IUPACName/JSON",
            "C9H8O4",
        ),
    ),
    Entry(
        hosts=("biorxiv.org", "medrxiv.org"),
        advice="For a preprint, its summary, authors and versions are at "
        "https://api.biorxiv.org/details/<biorxiv or medrxiv>/<doi>",
        checked=_CHECKED,
        way="https://api.biorxiv.org/",
        check=("https://api.biorxiv.org/details/medrxiv/10.1101/2020.03.24.20042937", '"abstract"'),
    ),
    Entry(
        hosts=(
            "annuaire-entreprises.data.gouv.fr",
            "recherche-entreprises.api.gouv.fr",
            "societe.com",
            "pappers.fr",
            "infogreffe.fr",
        ),
        advice="For a French company, with SIREN, address and managers, fetch "
        "https://recherche-entreprises.api.gouv.fr/search?q=<name or SIREN>&per_page=3",
        checked=_CHECKED,
        way="https://recherche-entreprises.api.gouv.fr/",
        check=("https://recherche-entreprises.api.gouv.fr/search?q=airbus&per_page=1", '"siren"'),
    ),
    Entry(
        hosts=("ms.gov.pl",),
        advice="For a Polish company by its KRS number, fetch "
        "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/<10 digits>?rejestr=P&format=json",
        checked=_CHECKED,
        way="https://api-krs.ms.gov.pl/",
        check=(
            "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/0000028860?rejestr=P&format=json",
            "ORLEN",
        ),
    ),
    Entry(
        hosts=("ares.gov.cz",),
        advice="For a Czech company by its number (ICO), fetch "
        "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/<8 digits>",
        checked=_CHECKED,
        way="https://ares.gov.cz/ekonomicke-subjekty-v-be/",
        check=(
            "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/00177041",
            "obchodniJmeno",
        ),
    ),
    Entry(
        hosts=("brreg.no",),
        advice="For a Norwegian company by its number, fetch "
        "https://data.brreg.no/enhetsregisteret/api/enheter/<9 digits>",
        checked=_CHECKED,
        way="https://data.brreg.no/enhetsregisteret/api/",
        check=("https://data.brreg.no/enhetsregisteret/api/enheter/923609016", "EQUINOR"),
    ),
    Entry(
        hosts=("ytj.fi", "prh.fi"),
        advice="For a Finnish company, fetch "
        "https://avoindata.prh.fi/opendata-ytj-api/v3/companies?businessId=<business ID>",
        checked=_CHECKED,
        way="https://avoindata.prh.fi/",
        check=(
            "https://avoindata.prh.fi/opendata-ytj-api/v3/companies?businessId=0112038-9",
            "Nokia",
        ),
    ),
    Entry(
        hosts=("bls.gov",),
        advice="For US prices and jobs, fetch "
        "https://api.bls.gov/publicAPI/v1/timeseries/data/<series>, such as CUUR0000SA0 (consumer "
        "prices) or LNS14000000 (unemployment)",
        checked=_CHECKED,
        way="https://api.bls.gov/publicAPI/",
        check=("https://api.bls.gov/publicAPI/v1/timeseries/data/LNS14000000", '"periodName"'),
    ),
    Entry(
        hosts=("ons.gov.uk",),
        advice="For a list of datasets of the British statistics office with their addresses, "
        "fetch https://api.beta.ons.gov.uk/v1/datasets?limit=<n>",
        checked=_CHECKED,
        way="https://api.beta.ons.gov.uk/",
        check=("https://api.beta.ons.gov.uk/v1/datasets?limit=2", '"last_updated"'),
    ),
    Entry(
        hosts=("ilostat.ilo.org", "rplumber.ilo.org"),
        advice="For labour figures of a country, such as unemployment (UNE_DEAP_SEX_AGE_RT_A), "
        "fetch "
        "https://rplumber.ilo.org/data/indicator/?id=<indicator>&ref_area=<ISO3 code>&latestyear=TRUE&format=.csv",
        checked=_CHECKED,
        way="https://rplumber.ilo.org/data/",
        check=(
            "https://rplumber.ilo.org/data/indicator/?id=UNE_DEAP_SEX_AGE_RT_A&ref_area=ZAF&latestyear=TRUE&format=.csv",
            "obs_value",
        ),
    ),
    Entry(
        hosts=("unstats.un.org",),
        advice="For UN development goal figures, fetch "
        "https://unstats.un.org/sdgapi/v1/sdg/Series/Data?seriesCode=<series>&areaCode=<UN country number>&pageSize=20, "
        "such as SI_POV_DAY1 and 710 for poverty in South Africa",
        checked=_CHECKED,
        way="https://unstats.un.org/sdgapi/",
        check=(
            "https://unstats.un.org/sdgapi/v1/sdg/Series/Data?seriesCode=SI_POV_DAY1&areaCode=710&pageSize=1",
            '"seriesDescription"',
        ),
    ),
    Entry(
        hosts=("humdata.org",),
        advice="For humanitarian datasets of a country or crisis, fetch "
        "https://data.humdata.org/api/3/action/package_search?q=<words>&rows=3",
        checked=_CHECKED,
        way="https://data.humdata.org/api/",
        check=(
            "https://data.humdata.org/api/3/action/package_search?q=south+africa&rows=1",
            '"dataset_source"',
        ),
    ),
    Entry(
        hosts=("data.europa.eu",),
        advice="For open datasets of the EU and its countries, fetch "
        "https://data.europa.eu/api/hub/search/search?q=<words>&limit=3",
        checked=_CHECKED,
        way="https://data.europa.eu/api/",
        check=("https://data.europa.eu/api/hub/search/search?q=water&limit=1", '"count"'),
    ),
    Entry(
        hosts=("frankfurter.dev", "xe.com"),
        advice="For daily exchange rates, fetch "
        "https://api.frankfurter.dev/v1/latest?base=<USD>&symbols=<ZAR>, or a date such as "
        "2026-12-31 in place of latest",
        checked=_CHECKED,
        way="https://api.frankfurter.dev/",
        check=("https://api.frankfurter.dev/v1/latest?base=USD&symbols=ZAR", '"rates"'),
    ),
    Entry(
        hosts=("archive.org",),
        advice="To see whether an archived copy of a page exists, fetch "
        "https://archive.org/wayback/available?url=<address>, and for books and recordings "
        "https://archive.org/advancedsearch.php?q=<words>&fl[]=identifier&rows=5&output=json",
        checked=_CHECKED,
        way="https://archive.org/wayback/",
        check=("https://archive.org/wayback/available?url=example.com", '"archived_snapshots"'),
    ),
    Entry(
        hosts=("openlibrary.org",),
        advice="For books by title or author, fetch "
        "https://openlibrary.org/search.json?q=<words>&limit=5",
        checked=_CHECKED,
        way="https://openlibrary.org/search.json",
        check=("https://openlibrary.org/search.json?q=dune&limit=2", '"author_name"'),
    ),
    Entry(
        hosts=("rdap.org", "lookup.icann.org", "who.is", "whois.com"),
        advice="For the registration of a domain, with dates and registrar, fetch "
        "https://rdap.org/domain/<domain>",
        checked=_CHECKED,
        way="https://rdap.org/",
        check=("https://rdap.org/domain/example.com", '"ldhName"'),
    ),
    Entry(
        # Terms read on 2 January 2027: programs are allowed; no passing on of the data.
        hosts=("stat.ripe.net",),
        advice="For who holds an IP address or network number (non-commercial use only), fetch "
        "https://stat.ripe.net/data/whois/data.json?resource=<address or AS number>",
        checked=_CHECKED,
        way="https://stat.ripe.net/data/",
        check=("https://stat.ripe.net/data/whois/data.json?resource=193.0.0.0/21", "RIPE-NCC"),
    ),
    Entry(
        hosts=("www.kernel.org",),
        advice="For the newest Linux kernels and which have long-term support, fetch "
        "https://www.kernel.org/releases.json",
        checked=_CHECKED,
        way="https://www.kernel.org/releases.json",
        check=("https://www.kernel.org/releases.json", '"latest_stable"'),
    ),
    Entry(
        hosts=("earthquake.usgs.gov",),
        advice="For the latest strong earthquakes, fetch "
        "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&minmagnitude=6&limit=10",
        checked=_CHECKED,
        way="https://earthquake.usgs.gov/fdsnws/",
        check=(
            "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&minmagnitude=6&limit=3",
            '"magType"',
        ),
    ),
    Entry(
        hosts=("projects.propublica.org",),
        advice="For a US non-profit organisation and its tax returns (free for non-commercial "
        "use), fetch https://projects.propublica.org/nonprofits/api/v2/search.json?q=<name>",
        checked=_CHECKED,
        way="https://projects.propublica.org/nonprofits/api/",
        check=(
            "https://projects.propublica.org/nonprofits/api/v2/search.json?q=wikimedia",
            '"total_results"',
        ),
    ),
    Entry(
        hosts=("fdic.gov",),
        advice="For a US bank, also a closed one, fetch "
        'https://api.fdic.gov/banks/institutions?filters=NAME:"<name>"&limit=3&format=json',
        checked=_CHECKED,
        way="https://api.fdic.gov/",
        check=(
            "https://api.fdic.gov/banks/institutions?filters=CERT:3511&limit=1&format=json",
            "Wells Fargo",
        ),
    ),
    Entry(
        hosts=("thegazette.co.uk",),
        advice="For official UK notices, such as insolvencies, fetch "
        "https://www.thegazette.co.uk/all-notices/notice/data.json?text=<words>&results-page-size=5",
        checked=_CHECKED,
        way="https://www.thegazette.co.uk/all-notices/notice/data.json",
        check=(
            "https://www.thegazette.co.uk/all-notices/notice/data.json?text=insolvency&results-page-size=1",
            '"entry"',
        ),
    ),
    Entry(
        hosts=("find-tender.service.gov.uk",),
        advice="For the newest notices of UK public contracts, fetch "
        "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=5",
        checked=_CHECKED,
        way="https://www.find-tender.service.gov.uk/api/",
        check=(
            "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?limit=1",
            '"releases"',
        ),
    ),
    Entry(
        hosts=("bankofcanada.ca",),
        advice="For Canadian exchange rates, fetch "
        "https://www.bankofcanada.ca/valet/observations/FX<USD>CAD/json?recent=5",
        checked=_CHECKED,
        way="https://www.bankofcanada.ca/valet/",
        check=(
            "https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json?recent=2",
            '"observations"',
        ),
    ),
    Entry(
        hosts=("fiscaldata.treasury.gov",),
        advice="For the debt of the US by day, fetch "
        "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny?sort=-record_date&page[size]=5",
        checked=_CHECKED,
        way="https://api.fiscaldata.treasury.gov/",
        check=(
            "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny?sort=-record_date&page[size]=1",
            "tot_pub_debt",
        ),
    ),
    Entry(
        hosts=("nhtsa.gov",),
        advice="For recalls of a car, fetch "
        "https://api.nhtsa.gov/recalls/recallsByVehicle?make=<make>&model=<model>&modelYear=<year>",
        checked=_CHECKED,
        way="https://api.nhtsa.gov/",
        check=(
            "https://api.nhtsa.gov/recalls/recallsByVehicle?make=toyota&model=corolla&modelYear=2020",
            '"Manufacturer"',
        ),
    ),
    Entry(
        hosts=("datacite.org",),
        advice="For the record of a dataset or program with a DOI, fetch "
        "https://api.datacite.org/dois/<doi>",
        checked=_CHECKED,
        way="https://api.datacite.org/",
        check=("https://api.datacite.org/dois/10.5281/zenodo.3509134", '"publicationYear"'),
    ),
    Entry(
        hosts=("zenodo.org",),
        advice="For datasets and programs on Zenodo, fetch "
        "https://zenodo.org/api/records?q=<words>&size=3",
        checked=_CHECKED,
        way="https://zenodo.org/api/",
        check=("https://zenodo.org/api/records?q=climate&size=1", '"hits"'),
    ),
    Entry(
        hosts=("orcid.org",),
        advice="For the works and posts of a researcher, fetch "
        "https://pub.orcid.org/v3.0/<ORCID iD>/record",
        checked=_CHECKED,
        way="https://pub.orcid.org/",
        check=("https://pub.orcid.org/v3.0/0000-0002-1825-0097/record", "activities-summary"),
    ),
    Entry(
        hosts=("ror.org",),
        advice="For a university or research institute, with its other names and place, fetch "
        "https://api.ror.org/v2/organizations?query=<name>",
        checked=_CHECKED,
        way="https://api.ror.org/",
        check=("https://api.ror.org/v2/organizations?query=cape+town", '"established"'),
    ),
    Entry(
        hosts=("uniprot.org",),
        advice="For a protein, fetch https://rest.uniprot.org/uniprotkb/<accession>.json",
        checked=_CHECKED,
        way="https://rest.uniprot.org/",
        check=("https://rest.uniprot.org/uniprotkb/P04637.json", '"primaryAccession"'),
        on_full_pages=True,
    ),
    Entry(
        hosts=("gbif.org",),
        advice="For the accepted name and family of a plant or animal, fetch "
        "https://api.gbif.org/v1/species/match?name=<Latin name>",
        checked=_CHECKED,
        way="https://api.gbif.org/",
        check=("https://api.gbif.org/v1/species/match?name=Panthera+leo", '"usageKey"'),
    ),
    Entry(
        hosts=("inspirehep.net",),
        advice="For papers on particle physics, fetch "
        "https://inspirehep.net/api/literature?q=<words>&size=5&fields=titles",
        checked=_CHECKED,
        way="https://inspirehep.net/api/",
        check=(
            "https://inspirehep.net/api/literature?q=higgs&size=1&fields=titles",
            '"control_number"',
        ),
    ),
    Entry(
        hosts=("zbmath.org",),
        advice="For papers and reviews in mathematics, fetch "
        "https://api.zbmath.org/v1/document/_search?search_string=<words>&results_per_page=5",
        checked=_CHECKED,
        way="https://api.zbmath.org/",
        check=(
            "https://api.zbmath.org/v1/document/_search?search_string=riemann&results_per_page=1",
            '"nr_total_results"',
        ),
    ),
    Entry(
        hosts=("ssd.jpl.nasa.gov", "ssd-api.jpl.nasa.gov"),
        advice="For the orbit of an asteroid or comet, fetch "
        "https://ssd-api.jpl.nasa.gov/sbdb.api?sstr=<name or number>",
        checked=_CHECKED,
        way="https://ssd-api.jpl.nasa.gov/",
        check=("https://ssd-api.jpl.nasa.gov/sbdb.api?sstr=Ceres", '"orbit_class"'),
        on_full_pages=True,
    ),
    Entry(
        hosts=("metmuseum.org",),
        advice="For a work in the Metropolitan Museum, fetch "
        "https://collectionapi.metmuseum.org/public/collection/v1/objects/<number>, where the "
        "number is the last part of the page's address",
        checked=_CHECKED,
        way="https://collectionapi.metmuseum.org/",
        check=("https://collectionapi.metmuseum.org/public/collection/v1/objects/436535", "Gogh"),
    ),
    Entry(
        hosts=("legislation.gov.au",),
        advice="For Australian laws by name, fetch "
        "https://api.prod.legislation.gov.au/v1/titles?$filter=contains(name,'<words>')&$top=5",
        checked=_CHECKED,
        way="https://api.prod.legislation.gov.au/",
        check=(
            "https://api.prod.legislation.gov.au/v1/titles?$filter=contains(name,'Privacy%20Act')&$top=2",
            '"makingDate"',
        ),
    ),
    Entry(
        hosts=("db.nomics.world",),
        advice="To search the series of many statistics offices and central banks at once, fetch "
        "https://api.db.nomics.world/v22/search?q=<words>&limit=5. Check how old the figures are",
        checked=_CHECKED,
        way="https://api.db.nomics.world/",
        check=(
            "https://api.db.nomics.world/v22/search?q=south+africa+inflation&limit=2",
            '"results"',
        ),
    ),
    Entry(
        hosts=("unicode.org",),
        advice="For the name and class of a character, fetch "
        "https://www.unicode.org/Public/UCD/latest/ucd/UnicodeData.txt with find set to its "
        "hexadecimal number or name",
        checked=_CHECKED,
        way="https://www.unicode.org/Public/",
        check=(
            "https://www.unicode.org/Public/UCD/latest/ucd/UnicodeData.txt",
            "LATIN SMALL LETTER A",
        ),
    ),
    Entry(
        hosts=("weather.gov",),
        advice="For the weather at a place in the US, fetch "
        "https://api.weather.gov/points/<latitude>,<longitude>, and then the address that it "
        "gives under forecast",
        checked=_CHECKED,
        way="https://api.weather.gov/",
        check=("https://api.weather.gov/points/38.8894,-77.0352", '"forecastHourly"'),
    ),
    Entry(
        hosts=("oeis.org",),
        advice="To find a sequence of whole numbers, fetch "
        "https://oeis.org/search?q=<1,2,3,5,8>&fmt=json",
        checked=_CHECKED,
        check=("https://oeis.org/search?q=id:A000045&fmt=json", "Fibonacci"),
    ),
    Entry(
        hosts=("saflii.org", "lawlibrary.org.za"),
        advice="For judgments of South Africa's highest courts, start at "
        "https://www.supremecourtofappeal.org.za/index.php/judgements/sca-judgments (up to 2022) "
        "or https://www.concourt.org.za/index.php/decisions-and-case-flow/recent-judgments",
        checked=_CHECKED,
        check=(
            "https://www.supremecourtofappeal.org.za/index.php/judgements/sca-judgments",
            "Judgments 2009",
        ),
    ),
    Entry(
        hosts=("etenders.gov.za",),
        advice="For South African government tenders and awards, fetch "
        "https://ocds-api.etenders.gov.za/api/OCDSReleases?PageNumber=1&PageSize=20&dateFrom=<yyyy-mm-dd>&dateTo=<yyyy-mm-dd>",
        checked=_CHECKED,
        way="https://ocds-api.etenders.gov.za/api/",
        check=(
            "https://ocds-api.etenders.gov.za/api/OCDSReleases?PageNumber=1&PageSize=2&dateFrom=2026-11-01&dateTo=2026-11-03",
            '"releases"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("municipalmoney.gov.za", "municipaldata.treasury.gov.za", "mfma.treasury.gov.za"),
        advice="For audit results of a South African municipality, fetch "
        "https://municipaldata.treasury.gov.za/api/cubes/audit_opinions/facts?cut=demarcation.code:%22<code>%22, "
        "such as CPT; other data: https://municipaldata.treasury.gov.za/api/cubes",
        checked=_CHECKED,
        way="https://municipaldata.treasury.gov.za/api/",
        check=(
            "https://municipaldata.treasury.gov.za/api/cubes/audit_opinions/facts?cut=demarcation.code:%22CPT%22&pagesize=3",
            '"total_fact_count"',
        ),
        on_full_pages=True,
    ),
    Entry(
        # Terms read on 2 January 2027: no ban on programs; no republishing without consent.
        hosts=("statssa.gov.za",),
        advice="For newest South African inflation and interest rates, fetch "
        "https://custom.resbank.co.za/SarbWebApi/WebIndicators/HomePageRates, and for surveys "
        "https://www.datafirst.uct.ac.za/dataportal/index.php/api/catalog/search?sk=<words>&ps=10",
        checked=_CHECKED,
        check=(
            "https://www.datafirst.uct.ac.za/dataportal/index.php/api/catalog/search?sk=census&ps=2",
            '"idno"',
        ),
    ),
    Entry(
        hosts=("demarcation.org.za", "spatialhub-mdb-sa.opendata.arcgis.com"),
        advice="For official borders of South African wards and municipalities, fetch "
        "https://spatialhub-mdb-sa.opendata.arcgis.com/api/search/v1/collections/dataset/items?q=<words>&limit=5",
        checked=_CHECKED,
        way="https://spatialhub-mdb-sa.opendata.arcgis.com/api/",
        check=(
            "https://spatialhub-mdb-sa.opendata.arcgis.com/api/search/v1/collections/dataset/items?q=ward&limit=2",
            '"numberMatched"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("odp-cctegis.opendata.arcgis.com",),
        advice="For open data of the City of Cape Town, fetch "
        "https://odp-cctegis.opendata.arcgis.com/api/search/v1/collections/dataset/items?q=<words>&limit=5",
        checked=_CHECKED,
        way="https://odp-cctegis.opendata.arcgis.com/api/",
        check=(
            "https://odp-cctegis.opendata.arcgis.com/api/search/v1/collections/dataset/items?q=ward&limit=2",
            '"numberMatched"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("capetown.gov.za",),
        advice="For open data of the City of Cape Town, fetch "
        "https://odp-cctegis.opendata.arcgis.com/api/search/v1/collections/dataset/items?q=<words>&limit=5",
        checked=_CHECKED,
        way="https://odp-cctegis.opendata.arcgis.com/api/",
    ),
    Entry(
        hosts=("open.uct.ac.za",),
        advice="To search the theses and papers of this repository, fetch "
        "https://open.uct.ac.za/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://open.uct.ac.za/server/api/",
        check=(
            "https://open.uct.ac.za/server/api/discover/search/objects?query=drought&size=2",
            '"searchResult"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("scholar.sun.ac.za",),
        advice="To search the theses and papers of this repository, fetch "
        "https://scholar.sun.ac.za/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://scholar.sun.ac.za/server/api/",
        check=(
            "https://scholar.sun.ac.za/server/api/discover/search/objects?query=drought&size=2",
            '"searchResult"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("repository.up.ac.za",),
        advice="To search the theses and papers of this repository, fetch "
        "https://repository.up.ac.za/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://repository.up.ac.za/server/api/",
        check=(
            "https://repository.up.ac.za/server/api/discover/search/objects?query=drought&size=2",
            '"searchResult"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("wiredspace.wits.ac.za",),
        advice="To search the theses and papers of this repository, fetch "
        "https://wiredspace.wits.ac.za/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://wiredspace.wits.ac.za/server/api/",
        check=(
            "https://wiredspace.wits.ac.za/server/api/discover/search/objects?query=drought&size=2",
            '"searchResult"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("researchspace.ukzn.ac.za",),
        advice="To search the theses and papers of this repository, fetch "
        "https://researchspace.ukzn.ac.za/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://researchspace.ukzn.ac.za/server/api/",
        check=(
            "https://researchspace.ukzn.ac.za/server/api/discover/search/objects?query=drought&size=2",
            '"searchResult"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("repository.nwu.ac.za",),
        advice="To search the theses and papers of this repository, fetch "
        "https://repository.nwu.ac.za/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://repository.nwu.ac.za/server/api/",
        check=(
            "https://repository.nwu.ac.za/server/api/discover/search/objects?query=drought&size=2",
            '"searchResult"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("researchspace.csir.co.za",),
        advice="To search the theses and papers of this repository, fetch "
        "https://researchspace.csir.co.za/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://researchspace.csir.co.za/server/api/",
        check=(
            "https://researchspace.csir.co.za/server/api/discover/search/objects?query=drought&size=2",
            '"searchResult"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("saqa.org.za",),
        advice="For a South African qualification by its number, fetch "
        "https://regqs.saqa.org.za/showQualification.php?id=<number>; lists by provider are at "
        "https://allqs.saqa.org.za/search.php?cat=qual",
        checked=_CHECKED,
        way="https://regqs.saqa.org.za/",
        check=("https://regqs.saqa.org.za/showQualification.php?id=48872", "National Certificate"),
    ),
    Entry(
        hosts=("scielo.org.za", "search.scielo.org"),
        advice="To search articles of SciELO South Africa, fetch "
        "https://api.crossref.org/works?query=<words>&filter=prefix:10.17159&rows=10&select=DOI,title,publisher",
        checked=_CHECKED,
        check=(
            "https://api.crossref.org/works?query=drought&filter=prefix:10.17159&rows=2&select=DOI,title,publisher",
            '"total-results"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("medicineprices.org.za",),
        advice="For the legal price of a medicine in South Africa, fetch "
        "https://medicineprices.org.za/api/v2/search?q=<name>",
        checked=_CHECKED,
        way="https://medicineprices.org.za/api/",
        check=("https://medicineprices.org.za/api/v2/search?q=panado", '"nappi_code"'),
        on_full_pages=True,
    ),
    Entry(
        hosts=("health.gov.za",),
        advice="For the legal price of a medicine in South Africa, fetch "
        "https://medicineprices.org.za/api/v2/search?q=<name>",
        checked=_CHECKED,
        way="https://medicineprices.org.za/api/",
    ),
    Entry(
        hosts=("redlist.sanbi.org", "bgis.sanbi.org", "sanbi.org"),
        advice="For where a plant or animal was seen in South Africa, fetch "
        "https://api.gbif.org/v1/occurrence/search?scientificName=<name>&country=ZA&limit=5",
        checked=_CHECKED,
        check=(
            "https://api.gbif.org/v1/occurrence/search?scientificName=Protea%20cynaroides&country=ZA&limit=1",
            '"decimalLatitude"',
        ),
    ),
    Entry(
        hosts=("www.treasury.gov.za",),
        advice="For the South African Budget Review of a year, fetch "
        "https://archive.treasury.gov.za/documents/national%20budget/<year>/review/FullBR.pdf and "
        "search in it",
        checked=_CHECKED,
        check=(
            "https://archive.treasury.gov.za/documents/national%20budget/2026/review/FullBR.pdf",
            r"\A%PDF-",
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("dws.gov.za",),
        advice="For weekly dam levels in South Africa (academic, research or personal use only), "
        "fetch https://www.dws.gov.za/Hydrology/Weekly/ProvinceWeek.aspx?region=<code>, with a "
        "code such as WC, EC or FS",
        checked=_CHECKED,
        way="https://www.dws.gov.za/Hydrology/Weekly/ProvinceWeek.aspx",
        check=(
            "https://www.dws.gov.za/Hydrology/Weekly/ProvinceWeek.aspx?region=WC",
            "Theewaterskloof",
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("repo.sadilar.org",),
        advice="To find word lists, texts and speech data in South Africa's languages, fetch "
        "https://repo.sadilar.org/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://repo.sadilar.org/server/api/",
        check=(
            "https://repo.sadilar.org/server/api/discover/search/objects?query=isizulu&size=2",
            '"searchResult"',
        ),
        on_full_pages=True,
    ),
    Entry(
        hosts=("sadilar.org",),
        advice="To find word lists, texts and speech data in South Africa's languages, fetch "
        "https://repo.sadilar.org/server/api/discover/search/objects?query=<words>&size=5",
        checked=_CHECKED,
        way="https://repo.sadilar.org/server/api/",
    ),
    Entry(
        hosts=("open.africa", "southafrica.opendataforafrica.org"),
        advice="For data sets on South Africa from many bodies, fetch "
        "https://open.africa/api/3/action/package_search?q=<words>&rows=5",
        checked=_CHECKED,
        way="https://open.africa/api/",
        check=("https://open.africa/api/3/action/package_search?q=eskom&rows=1", '"results"'),
    ),
)
