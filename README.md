# web-tool-service

A service that fetches pages from the web and gives their text to a program with a language model in it, over HTTP. Searching the web and reading PDF files are [planned](docs/spec.md).

- **Local and open:** it runs on your own machine, and needs no key and no account
- **Away from your files:** pages by strangers are read in a process of their own
- **Never into your own network:** it fetches only public addresses, also after a redirect

It is a [tool server](https://github.com/davidbarkhuizen/yoke/blob/main/docs/spec-tool-servers.md), made for [yoke](https://github.com/davidbarkhuizen/yoke), which cannot use it yet. Any program can.

## Install

Needed: Linux, and [uv](https://docs.astral.sh/uv/) or `pipx`, with Python 3.11 or newer.

```
uv tool install git+https://github.com/davidbarkhuizen/web-tool-service
```

## Start

```
web-tool-service
```

It listens on `127.0.0.1`, port 7392. `Ctrl+C` stops it.

`--port` chooses another port.

**To start it with your login,** copy [the unit](systemd/web-tool-service.service) to `~/.config/systemd/user/`, and then:

```
systemctl --user enable --now web-tool-service
```

## Use

The address and a secret, new at each start, are in `$XDG_RUNTIME_DIR/tool-servers/web-tool-service.json`, which only you can read.

```
server=$XDG_RUNTIME_DIR/tool-servers/web-tool-service.json
curl -H "Authorization: Bearer $(jq -r .secret $server)" \
  -d '{"arguments": {"url": "https://example.com/"}}' \
  "$(jq -r .address $server)/v1/tools/fetch_url"
```

```
{"text":"Title: Example Domain\n\nThis domain is for use in …","source":"https://example.com/","notes":[]}
```

`GET /v1/info` says which tools there are.

**`"email"`, beside `"arguments"`, is optional.** The rules of some sites ask programs to say whom to write to, and Wikipedia refuses those that do not. The address goes only to [these sites](src/web_tool_service/net.py), Wikimedia's and that of the SEC, and only by `https`.

**What to expect**

- A page takes 1 to 4 seconds, and at most 30
- Scripts of a page are not run, so a page made by them has little text. The result says so
- Some sites refuse programs, with status 403
- What a page says is text by a stranger. It can be wrong, or try to mislead a model
- An address can carry something private out. A program that lets a model choose addresses should show them to you first

The log names tools and errors, and never addresses or pages.

## Develop

```
uv sync
uv run ruff check && uv run ruff format --check
uv run pytest
```

No test uses the internet.

## Licence

[MIT](LICENSE)
