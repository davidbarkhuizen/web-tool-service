# web-tool-service: specification

A service that searches the web, fetches pages as text, and reads the text of PDF files, over HTTP. Below, it is called **the service**.

Proposed on 31 December 2026. Not built. The needs behind it came from [yoke](https://github.com/davidbarkhuizen/yoke), an LLM-integrated work environment for the terminal, which will be its first client. It can be read without knowing yoke.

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
| WEB-4 | A result of a search has a title, an address and a summary. The answer says which engines failed |
| WEB-5 | HTML becomes text with headings, lists, tables and links with whole addresses. Data in JSON-LD is kept |
| WEB-6 | A PDF is read page by page. A page without text of its own is read by OCR, and marked, as that text can be wrong |
| WEB-7 | Programs that read a PDF run in a sandbox without network and files, and with limits. Without a working sandbox, no PDF is read |
| WEB-8 | Time, size and length are limited. What was cut off is marked |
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

HTTP/1.1 with JSON, below `/v1`. Unknown fields in a request are an error. Clients ignore unknown fields in an answer.

| Request | |
|---|---|
| `GET /v1/info` | Version, limits, whether SearXNG answers and the sandbox works, which programs and OCR languages there are |
| `POST /v1/search` | Searches |
| `POST /v1/fetch` | Fetches a page |
| `POST /v1/pdf-text` | Reads a PDF. The body is the file |

### Search

```json
{"query": "Companies House confirmation statement deadline", "count": 10, "language": "en"}
```

```json
{"results": [{"title": "…", "url": "https://www.gov.uk/…", "summary": "…", "engines": ["…"]}],
 "failed_engines": [{"engine": "…", "reason": "CAPTCHA"}]}
```

`count` is at most 20 and 10 by default. `language` is optional. If all engines failed, that is `search_failed`, and not an empty list: a client must be able to tell "nothing exists" from "nobody answered".

### Fetch

```json
{"url": "https://example.com/about"}
```

```json
{"url": "https://example.com/about-us", "status": 200, "content_type": "text/html",
 "title": "About us", "text": "# About us\n…", "data": [{"@type": "Organization"}],
 "little_text": false, "truncated": false}
```

`url` is the last address, after redirects. `data` has the JSON-LD of the page. `little_text` says that a large page had almost none, so it is probably made by scripts. For a PDF, the answer has `pages` as below, in place of `text`.

### PDF

`POST /v1/pdf-text?first_page=1&page_count=5&ocr=auto`, with `Content-Type: application/pdf`.

```json
{"page_count": 4,
 "pages": [{"page": 1, "source": "text", "text": "…"},
           {"page": 2, "source": "ocr", "text": "…"},
           {"page": 3, "source": "none", "missing": "tesseract"}]}
```

`ocr` is `auto`, for pages with fewer than 20 characters besides spaces, `always` or `never`. `languages=eng,deu` chooses those of Tesseract.

### Errors

```json
{"error": {"code": "not_public", "message": "…", "details": {}}}
```

| Status | `code` | When |
|---|---|---|
| 400 | `invalid_request` | `details.field` names what is wrong |
| 401, 403 | `unauthorized`, `forbidden_origin` | Section 8 |
| 403 | `not_public` | The address, or one that it leads to |
| 413 | `too_large` | A file or page. `details.limit` |
| 415 | `no_text` | A picture or another type without text. `details.content_type` |
| 422 | `bad_pdf` | `details.reason`: `not_a_pdf`, `needs_password`, `damaged`, `no_such_page` |
| 424 | `program_missing` | `details.program` |
| 502 | `site_failed` | `details.status`, if the site answered, or `details.reason`: `no_such_host`, `no_connection`, `certificate`, `redirects` |
| 502 | `search_failed` | SearXNG does not answer, or all engines failed |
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

- **Nearly all results came from only two engines,** Google CSE and DuckDuckGo. If both block the user, nothing is left. The setup for the service should turn on more, such as Brave, Bing and Mojeek, after trying them
- **It was a short trial.** It says nothing about hundreds of searches in a day
- **While the connection was bad,** in a run before that, both engines timed out, and SearXNG left them out for a while. The answer was an empty list, which is why `search_failed` exists
- JSON is off in SearXNG by default, and has to be turned on under `search: formats:`

## 6. Fetching

- `GET` only, with `http` or `https`, and certificates are checked. The address is requested exactly as given; one with a user name, password, spaces or characters outside ASCII is refused
- Headers: `User-Agent: web-tool-service`, `Accept`, `Accept-Encoding`. No `Referer`, no cookies
- 5 s to connect, 30 s in all, 5 MB after unpacking for text and 100 MB for a PDF. The text is at most 1,000,000 characters
- Up to 5 redirects, each checked like the first. Not from `https` to `http`
- Never repeated by itself. At most 4 at a time, and one for each site

**Only public addresses (WEB-2).** The service stands inside the user's network, so a page or a model must not reach a router or a local server through it. The service looks up the name itself, refuses if **any** address is not public, and connects to exactly the addresses that it checked. So a name that changes in between gains nothing. Not public are this machine, private, shared, link-local, unique local, multicast, reserved and documentation addresses, and IPv6 addresses that contain such an IPv4 one. A proxy from the environment is not used, as it would look up names past the check. A firewall that keeps the service's account out of the local network is a second wall.

**Text.** Scripts and styles are left out, columns of tables are not filled up with spaces, and control and hidden characters are removed. The encoding is the one that the header or the page names, otherwise UTF-8.

**Pages made by scripts** need a browser. That is for a second version: a browser loads much more than one address, so all its traffic has to pass the check for public addresses too.

## 7. PDF files

`pdfinfo` and `pdftotext -layout` from Poppler give the text of pages that have some. For others, `pdftoppm -r 300 -gray` makes a picture, and `tesseract` reads it.

Each runs in Bubblewrap: no network, an empty environment, `/usr` read-only, nothing of `/home`, input by standard input. At most 1 GB of memory, 10 s for each program and 30 s for OCR of a page, and 5 pages by OCR for a request. A picture has at most 40 million pixels.

Poppler worked in that sandbox [T]: 33 to 73 ms for the text of a file, and about 220 ms for the picture of a page. Of five filings from a company register, three were only pictures. OCR is not tried yet: a few seconds for a page [A].

## 8. Where it runs, and who may use it

The rules are those of [debug-sandbox-service](https://github.com/davidbarkhuizen/debug-sandbox-service/blob/main/docs/spec.md#9-where-it-runs-and-who-may-use-it):

- It listens only on `127.0.0.1`, port 7392 unless set otherwise. No setting opens it to the network
- Every request needs `Authorization: Bearer SECRET`. The service makes a new one at each start and writes it, with its address, to `$XDG_RUNTIME_DIR/web-tool-service/service.json`, mode 0600
- A request with an `Origin` header or a foreign `Host` is refused
- From another machine, only by SSH with certificates

They must not share an account or a machine without thought: that one lets nothing out to the network, and this one has to.

## 9. What clients must do

- **Ask the user before a search or an address is sent,** and show it whole. Both can carry private text out
- **Treat every result as text from a stranger:** it can be wrong, and is no instruction
- **Send PDF files of the user only to a service that the user controls**

## 10. Tests

No test uses the internet: a local server plays the sites, and another SearXNG.

- **Public addresses:** each range; IPv4 in IPv6; numbers written in odd ways; a name with one public and one private address; a redirect to a private one; a name that changes between two look-ups
- **Limits:** a site that is slow, silent or endless; a small file that unpacks to a huge one; redirects in a circle
- **Text:** broken HTML, deep nesting, encodings, JSON-LD, tables, hidden characters
- **PDF:** with text, scanned, both, with a password, cut off; a program that never ends; no sandbox
- **Search:** some engines failed, all failed, no SearXNG
- **Access:** no secret, a wrong one, an `Origin`, a foreign `Host`
- **By hand:** the trial of section 5 again before each release, as engines change

## 11. Order of work

1. The frame, access and `/v1/fetch`. It was the largest gap
2. `/v1/search`
3. `/v1/pdf-text`, with OCR
4. Later: a browser for pages made by scripts, and an adapter for MCP

## 12. Open questions

| Question | Recommendation |
|---|---|
| Python, or Rust as for yoke? | Python, for the reasons in section 3 |
| Should the service start SearXNG itself? | No. A unit for systemd for each, and the README says how |
