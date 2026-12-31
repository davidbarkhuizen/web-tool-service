# web-tool-service

A service that searches the web, fetches pages and reads PDF files, and gives their text to a program with a language model in it, over HTTP.

- **Local and open:** it runs on your own machine, and needs no key and no account
- **Away from your files:** pages by strangers are read in a process of their own, and PDF files in a sandbox without network
- **Never into your own network:** it fetches only public addresses, also after a redirect

It is a [tool server](https://github.com/davidbarkhuizen/yoke/blob/main/docs/spec-tool-servers.md), made for [yoke](https://github.com/davidbarkhuizen/yoke) 0.2.4 or newer. Any program can use it.

| Tool | Box in yoke | Needs |
|---|---|---|
| `search_web` | `web` | [SearXNG](#searching) |
| `fetch_url` | `web` | |
| `read_pdf`, and `fetch_url` for a PDF | `pdf`, `web` | [Bubblewrap and Poppler, and Tesseract for scans](#pdf-files) |

What is missing is named, and the rest works without it.

## Install

Needed: Linux, and [uv](https://docs.astral.sh/uv/) or `pipx`, with Python 3.11 or newer.

```
uv tool install git+https://github.com/davidbarkhuizen/web-tool-service@v0.1.0
```

### PDF files

On Debian and Ubuntu:

```
sudo apt install bubblewrap poppler-utils tesseract-ocr
```

Tesseract reads English then. For another language, add its package, such as `tesseract-ocr-deu`, and start the service with `--languages deu+eng`.

Ubuntu 24.04 does not let Bubblewrap make a sandbox unless you add a profile for AppArmor. Newer ones have it. Without a sandbox, no PDF is read.

### Searching

Searches go through [SearXNG](https://docs.searxng.org), a program of its own under the AGPL. It runs on your machine and passes each search on to public engines, so **they see your searches and your network address.** There is no index of the web that runs at home.

This puts it in `~/.local/share/searxng`. It needs git and Python with `venv`.

```
mkdir -p ~/.local/share/searxng
cd ~/.local/share/searxng
git clone --depth 1 https://github.com/searxng/searxng src
python3 -m venv venv
venv/bin/pip install -r src/requirements.txt -r src/requirements-server.txt
curl -LO https://raw.githubusercontent.com/davidbarkhuizen/web-tool-service/v0.1.0/searxng/settings.yml
mkdir -p ~/.config/systemd/user
curl -Lo ~/.config/systemd/user/searxng.service https://raw.githubusercontent.com/davidbarkhuizen/web-tool-service/v0.1.0/systemd/searxng.service
systemctl --user daemon-reload
systemctl --user enable --now searxng
```

To see whether it works, open <http://127.0.0.1:8888>. If you have one elsewhere on this machine, start the service with `--searxng http://127.0.0.1:PORT`. JSON must be on in its settings.

Engines block programs now and then. The settings turn on several, and a result names those that did not answer. If searches fail often, update SearXNG with `git -C ~/.local/share/searxng/src pull`.

## Start

```
web-tool-service
```

It listens on `127.0.0.1`, port 7392. `--port` chooses another one, and `Ctrl+C` stops it.

**To start it with your login:**

```
mkdir -p ~/.config/systemd/user
curl -Lo ~/.config/systemd/user/web-tool-service.service https://raw.githubusercontent.com/davidbarkhuizen/web-tool-service/v0.1.0/systemd/web-tool-service.service
systemctl --user daemon-reload
systemctl --user enable --now web-tool-service
```

## Use

**In yoke,** turn on the boxes in `llm.toml`:

```toml
[toolboxes]
web = "offer"
pdf = "offer"
```

**In another program:** the address and a secret, new at each start, are in `$XDG_RUNTIME_DIR/tool-servers/web-tool-service.json`, which only you can read.

```
server=$XDG_RUNTIME_DIR/tool-servers/web-tool-service.json
curl -H "Authorization: Bearer $(jq -r .secret $server)" \
  -d '{"arguments": {"url": "https://example.com/"}}' \
  "$(jq -r .address $server)/v1/tools/fetch_url"
```

```
{"text":"Title: Example Domain\n\nThis domain is for use in …","source":"https://example.com/","notes":[]}
```

`GET /v1/info` says which tools there are, and what does not work now.

**`"email"`, beside `"arguments"`, is optional.** The rules of some sites ask programs to say whom to write to, and Wikipedia refuses those that do not. The address goes only to [these sites](src/web_tool_service/net.py), Wikimedia's and that of the SEC, and only by `https`.

**What to expect**

- A search takes about a second. A page takes 1 to 4, and at most 30
- OCR takes 2 to 4 seconds for a page, and at most 5 pages are read at once. It can be wrong about names and numbers, and handwriting is mostly lost
- Scripts of a page are not run, so a page made by them has little text. The result says so
- Some sites refuse programs, with status 403
- What a page says is text by a stranger. It can be wrong, or try to mislead a model
- A search or an address can carry something private out. A program that lets a model choose them should show them to you first

The log names tools and errors, and never searches, addresses, pages or files.

## Develop

```
uv sync
uv run ruff check && uv run ruff format --check
uv run pytest
```

No test uses the internet. Those for PDF files need Bubblewrap and Poppler, and one each needs Tesseract and Ghostscript.

## Licence

[MIT](LICENSE)
