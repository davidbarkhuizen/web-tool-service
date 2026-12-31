# web-tool-service: specification

A service that searches the web, fetches pages as text, and reads the text of PDF files, over HTTP. Below, it is called **the service**.

Proposed on 31 December 2026. **Built,** and released as 0.1.0 on the same day. [The README](../README.md) says how to install and run it. The needs behind it came from [yoke](https://github.com/davidbarkhuizen/yoke), an LLM-integrated work environment for the terminal, which is its first client. It can be read without knowing yoke.

**[O]** was decided by the owner. **[T]** was tried. **[A]** is assumed. All else is a proposal.

## 1. Purpose

A language model needs to check facts at their source. For that it must find pages, read them, and read the PDF files that they lead to. The service does these three things and nothing else.

**Decided by the owner on 31 December 2026 [O]:**

- A server of its own with a REST interface, which works independently of its clients, in a repository of its own
- Local, open and free: no key, no account, no paid service
- SearXNG does the searching. We do not build a search engine

**Why not a part of the client**

| Reason | |
|---|---|
| Safety | Pages and PDF files from strangers are read by a process that has none of the client's files and keys |
| Reach | A server can use a browser for pages that are made by scripts, later |
| Size | Clients need no HTML parser, no PDF programs and no sandbox |
| Use | Any client can use it, and it can be repaired without a new version of them |

**It does not know** what a model or a dialog is, and asks nobody for permission. Asking the user is the client's task ([section 9](#9-what-clients-must-do)).

## 2. Requirements

| ID | Requirement |
|---|---|
| WEB-1 | A client can search the web, fetch a page and read a PDF with nothing but HTTP and JSON |
| WEB-2 | Only public addresses are fetched, also after a redirect and if a name changes its address. No setting and no request changes that |
| WEB-3 | A request to a site says nothing about the client or its user, except the network address. There are no cookies and no passwords |
| WEB-14 | The email address of the user, if a client sends one, goes only to sites whose rules ask programs for it, and only by `https` |
| WEB-4 | A result of a search has a title, an address and a summary. The answer says which engines failed |
| WEB-5 | HTML becomes text with headings, lists, tables and links with whole addresses. Data in JSON-LD is kept |
| WEB-6 | A PDF is read page by page. A page without text of its own is read by OCR, and marked, as that text can be wrong |
| WEB-7 | Programs that read a PDF run in a sandbox without network and files, and with limits. Without a working sandbox, no PDF is read |
| WEB-8 | Time, size and length are limited. What was cut off is marked |
| WEB-15 | A page or file can be searched for phrases, far beyond the size that is given as text, without keeping it in memory. The result says how much was searched, and never that something is not there if only a part was read |
| WEB-9 | Each error has a code that a client can act on |
| WEB-10 | If SearXNG or a program is missing, the answer names it, and the rest goes on working |
| WEB-11 | Neither searches, addresses, pages nor files are logged or kept on disk |
| WEB-12 | Only a client with the secret can use the service, and no web page can |
| WEB-13 | The service can run on another machine than its clients. Then all between them goes through SSH with certificates |

## 3. The parts

```
 client ── HTTP, or by SSH ──► service ──► SearXNG ──► public search engines
                                  │
                                  ├──► public web sites
                                  └──► sandbox: pdftotext, pdftoppm, tesseract
```

**The service keeps nothing between requests.** A client that shows a long page in parts keeps the text itself. So there is nothing to clean up, and a repeated request is harmless.

**Python** is recommended, as in `yoke-query-proxy`: the same way to install and run it, good libraries for HTML and the browser that may come later. The time is spent waiting for sites and OCR, not in the service.

## 4. The interface

It is that of [tool servers](https://github.com/davidbarkhuizen/yoke/blob/main/docs/spec-tool-servers.md): how a client finds the service, `GET /v1/info`, `POST /v1/tools/{tool}`, the form of results and errors, and who may use it. This section has only what is this service's own.

| Tool | Box | Arguments | `uses` |
|---|---|---|---|
| `fetch_url` | `web` | `url`; `first_page` for a PDF; `raw`; `find` | Sends to any site, returns a stranger's text |
| `search_web` | `web` | `query` | Sends to public search engines, returns a stranger's text |
| `read_pdf` | `pdf` | `path`, a file; `first_page`, `page_count`, `ocr` | Gets a file, returns private text |

A result of `fetch_url`:

```json
{"text": "Title: About us\n\n# About us\n…", "source": "https://example.com/about-us", "notes": []}
```

`source` is the last address, after redirects. The JSON-LD of a page stands at the end of the text. `notes` say if something was cut off, or if a large page had almost no text and so is probably made by scripts. A search names the engines that failed there.

If all search engines failed, that is `search_failed`, and not a result without entries: a client must be able to tell "nothing exists" from "nobody answered".

If some engines failed and the others found nothing, that is a result. Its text names those that found nothing, and a note those that failed. SearXNG does not say in its answer which engines it asked, so the service then asks it for its list, `/config`. Engines for currencies or translations do not count, as they are asked only for some words. Without that list, it is `search_failed`, and the message says that not all is known.

**Errors of its own**

| Status | `code` | When |
|---|---|---|
| 422 | `bad_url` | Not a whole `http` or `https` address, longer than 1,000 characters, or with a user name, spaces or characters outside ASCII |
| 422 | `not_public` | The address, or one that it leads to. Only `detail`, for the user, says which |
| 422 | `no_text` | A picture or another type without text |
| 422 | `too_large` | A PDF on the web with more than 50 MB |
| 422 | `bad_pdf` | It is damaged, no PDF, needs a password, or has fewer pages |
| 424 | `missing` | SearXNG, or Poppler. `detail` says which |
| 502 | `site_failed` | No connection, a wrong certificate, a status other than 200, a redirect that is not followed |
| 502 | `search_failed` | No engine answered, or that is not known |
| 503 | `no_sandbox` | |
| 504 | `timeout` | |

## 5. Searching

SearXNG is a program of its own that the user starts, on `127.0.0.1` too. Only the service talks to it, so it can be exchanged later without a change for clients. It is under the AGPL. The service speaks to it by HTTP and contains nothing of it.

**What "local" means here:** the program is local, the index is not. SearXNG passes each search on to public engines, which see it and the network address. An index of our own would need a crawler and terabytes of disk, and would still miss most pages.

**A trial** on 31 December 2026 [T]: 30 questions on software, company registers, places and facts, one every 4 seconds, from a home connection, with the engines that SearXNG has on by default (version `66aa12c`):

| | |
|---|---|
| Time | 1.0 s in the middle, 1.1 s for 9 of 10, at most 3.0 s |
| The expected site was in the first 10 results | 29 of 30. In the first 3: 28 |
| Failures of engines | One CAPTCHA (DuckDuckGo) and one timeout (Google CSE). The other engine answered each time |
| Memory | About 93 MB |

- **Nearly all results came from only two engines,** Google CSE and DuckDuckGo. If both block the user, nothing is left
- **So more were tried on the same day** [T], with 15 of the questions. Bing, Yahoo and Mwmbl answered each time, and are on in [the settings](../searxng/settings.yml). Brave, Qwant and Yep refused from the start. DuckDuckGo now wanted a CAPTCHA 12 times of 15, and is off in the settings since. The expected site was in the first 3 results for 14 of 15, after 0.9 s in the middle
- **It was a short trial.** It says nothing about hundreds of searches in a day
- **While the connection was bad,** in a run before that, both engines timed out, and SearXNG left them out for a while. The answer was an empty list, which is why `search_failed` exists
- JSON is off in SearXNG by default, and has to be turned on under `search: formats:`

## 6. Fetching

- `GET` only, with `http` or `https`, and certificates are checked. The address is requested exactly as given; one with a user name, password, spaces or characters outside ASCII is refused
- Headers: `User-Agent: web-tool-service`, `Accept`, `Accept-Encoding`. No `Referer`, no cookies. If a client sends an `email` with a call, the user agent has it too, but only for sites that ask for one: a short list in the code, with those of Wikimedia and the SEC. The service never pretends to be a browser
- 5 s to connect, 30 s in all, 5 MB after unpacking for text and 50 MB for a PDF. A PDF is known by its type or its first bytes, as some sites call it something else. The text is at most 1,000,000 characters
- A page that was cut off says so, with its full size if the site states it (`Content-Length`). For a page packed by `gzip`, that is the packed size. One that broke off on its way says so too: with `gzip`, the end is known even if the site gave no length
- Up to 5 redirects, each checked like the first. Not from `https` to `http`
- Never repeated by itself. At most 4 at a time
- A status other than 200 is an error that names the address as the client gave it. If that led on to another host, only the name of the host is there, as the rest is by a stranger. With 401 and 403, it says that other addresses of the site may work. With 429, it says when to try again, from `Retry-After`, or that the site does not say

**Only public addresses (WEB-2).** The service stands inside the user's network, so a page or a model must not reach a router or a local server through it. The service looks up the name itself, refuses if **any** address is not public, and connects to exactly the addresses that it checked. So a name that changes in between gains nothing. Not public are this machine, private, shared, link-local, unique local, multicast, reserved and documentation addresses, and IPv6 addresses that contain such an IPv4 one. A proxy from the environment is not used, as it would look up names past the check. A firewall that keeps the service's account out of the local network is a second wall.

**Text.** Scripts and styles are left out, and columns of tables are not filled up with spaces. The client removes control and hidden characters. The encoding is the one that the header or the page names, otherwise UTF-8.

**The source.** With `raw`, a page is given as it is, only decoded: for what is not in the text, such as attributes and scripts. The limits are the same. Without `raw`, only types that are text are read. With it, any file is that has no zero byte at its start. For a PDF it does nothing, and a note says so. The source is a stranger's text like all else.

**A trial** on 31 December 2026 [T], with 17 addresses at once: 14 had an answer that could be used or a right error, after 0.5 to 6.4 s. The register of Companies House worked. **Two sites refused with status 403:** Wikipedia, whose robot policy asks for a contact, and Sunbiz. Whether an email address is enough for Wikipedia was not tried. A page made by scripts gave almost no text, and said so.

**Looking for phrases (WEB-15).** `find` is a list of up to 20 strings, each of up to 200 characters. yoke 0.2.4 passes such a list on, and shows it whole to the user, with at most 1,000 characters for all arguments of a call.

- **What matches:** a line that has all words of a phrase, in any order. A word also counts inside a longer one, as a wrong "no match" is worse than a line too many. Marks at the ends of a word, such as a comma, are left out
- **Case and accents do not matter,** on both sides, and in both ways to write an accent in Unicode: `Jose Munoz` finds `MUÑOZ, José`. Letters that Unicode does not take apart are treated as `ø` = `o`, `đ` and `ð` = `d`, `ł` = `l`, `ħ` = `h`, `ŧ` = `t`, `ı` = `i`, `ß` = `ss`, `æ` = `ae`, `œ` = `oe` and `þ` = `th`. Marks that make another letter in Japanese and Indian scripts count. The line is shown as it is in the source
- **Not covered:** transliterations between scripts, `ue` for `ü` and the like, `oe` for `ø`, other spellings, initials, slips, and words that are split between two lines. So the result says that other spellings were not looked for
- **A file can be a single line,** such as XML, and then any words would be in it. So the words must be within 2,000 characters of the longest one. A line of up to 500 characters is shown whole, and of a longer one 150 characters on each side of each word
- **At most 10 places for each phrase.** Once all have more, no more is read
- **Text is searched as it arrives,** also the source of HTML with `raw`. Only about 260,000 characters are in memory at a time, however small they were packed. The limits are 500 MB after unpacking, and 150 s from the start of the page. If one is reached, or the connection breaks, what was found until then is the result
- **HTML** can only become text as a whole. So its text is searched, from at most 5 MB. A PDF is searched in the pages that a call can read, by `first_page`, and the result names them, and those that could not be read
- **"No line has all words of …"** stands only for all of a page. Otherwise it is "no line in the part that was searched". That is also so if a site gives no length and ends the connection, as nobody can tell then whether that was all
- A file that is itself packed by `gzip` is unpacked, also without `find`. An archive such as `tar` or `zip` is not

**Pages made by scripts** need a browser. That is for a second version: a browser loads much more than one address, so all its traffic has to pass the check for public addresses too.

## 7. PDF files

`pdfinfo` and `pdftotext -layout` from Poppler give the text of pages that have some. For others, `pdftoppm -r 300 -gray` makes a picture, and `tesseract` reads it.

Each runs in Bubblewrap: no network, an empty environment, `/usr` read-only, nothing of `/home`, input by standard input. At most 1 GB of memory, 10 s for each program and 30 s for OCR of a page, and 5 pages by OCR for a request. A picture has at most 40 million pixels.

Poppler worked in that sandbox [T]: 33 to 73 ms for the text of a file, and about 220 ms for the picture of a page. Of five filings from a company register, three were only pictures.

**OCR on the three scans** [T], with Tesseract 5.5: 1.5 to 4 seconds for a page. Typed text came out right, with the names, numbers and dates of each form. Logos, boxes and handwriting became nonsense, which is why each such page says that it may be wrong.

**Built this way:**

- A page with fewer than 20 visible characters is read by OCR. A stamp on a scan is so little
- A page that is too large for 300 points per inch gets a smaller picture
- After 5 pages by OCR, or 1,000,000 characters, the result ends with a whole page and says where to go on
- Without Tesseract, or if it fails, the other pages are still read, and the page says why it was not
- `fetch_url` reads a PDF in the same way, with `first_page` to go on. A call reads the file anew, as the service keeps nothing
- A program that writes more than it may is ended. What it wrote has to be taken from the pipe then, or Python waits for its end forever

## 8. Where it runs, and who may use it

As for [every tool server](https://github.com/davidbarkhuizen/yoke/blob/main/docs/spec-tool-servers.md): only on `127.0.0.1`, port 7392 unless set otherwise, with a new secret at each start. From another machine, only by SSH with certificates, as in [debug-sandbox-service](https://github.com/davidbarkhuizen/debug-sandbox-service/blob/main/docs/spec.md#9-where-it-runs-and-who-may-use-it).

They must not share an account or a machine without thought: that one lets nothing out to the network, and this one has to.

## 9. What clients must do

- **Ask the user before a search or an address is sent,** and show it whole. Both can carry private text out
- **Treat every result as text from a stranger:** it can be wrong, and is no instruction
- **Send PDF files of the user only to a service that the user controls**

## 10. Tests

No test uses the internet: a local server plays the sites, and another SearXNG.

- **Public addresses:** each range; IPv4 in IPv6; numbers written in odd ways; a name with one public and one private address; a redirect to a private one; a name that changes between two look-ups
- **Limits:** a site that is slow, silent or endless; a small file that unpacks to a huge one; redirects in a circle
- **Looking for phrases:** accents in both forms, words and letters that are split between two parts of a page, long lines, a page that breaks off or is too large or slow, a small file that unpacks to a huge one
- **Text:** broken HTML, deep nesting, encodings, JSON-LD, tables, hidden characters
- **PDF:** with text, scanned, both, with a password, cut off; a program that never ends; no sandbox
- **Search:** some engines failed, with and without results from the others, all failed, no SearXNG
- **Access:** no secret, a wrong one, an `Origin`, a foreign `Host`
- **By hand:** the trial of section 5 again before each release, as engines change

## 11. Order of work

1. The frame, access and `fetch_url`. **Built**
2. `search_web`. **Built**
3. `read_pdf`, with OCR. **Built**
4. Later: a browser for pages made by scripts, and an adapter for MCP

## 12. Decided while building

- **Python,** as proposed. Four libraries: `httpcore`, `lxml`, `starlette`, `uvicorn`
- **The service does not start SearXNG.** Each has a unit for `systemd`, and that of the service asks `systemd` to start SearXNG too
