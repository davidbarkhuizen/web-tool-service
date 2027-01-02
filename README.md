# yoke-web-service

A service that searches the web, fetches pages and reads PDF files, and gives their text to a program with a language model in it, over HTTP.

- **Local and open:** it runs on your own machine, and needs no key and no account. If you have [a key for a site](#keys-for-sites), it can use that
- **Away from your files:** pages by strangers are read in a process of their own, and PDF files in a sandbox without network
- **Never into your own network:** it fetches only public addresses, also after a redirect

It is a [tool server](https://github.com/davidbarkhuizen/yoke/blob/main/docs/spec-tool-servers.md), made for [yoke](https://github.com/davidbarkhuizen/yoke) 0.16.0 or newer. Any program can use it.

| Tool | Box in yoke | Needs |
|---|---|---|
| `search_web` | `web` | [SearXNG](#searching) |
| `fetch_url` | `web` | |
| `read_pdf`, and `fetch_url` for a PDF | `pdf`, `web` | [Bubblewrap and Poppler, and Tesseract for scans](#pdf-files) |
| `read_html`, for a saved page | `pdf` | |

What is missing is named, and the rest works without it.

## Install

Needed: Linux, and [uv](https://docs.astral.sh/uv/) or `pipx`, with Python 3.11 or newer.

```
uv tool install git+https://github.com/davidbarkhuizen/yoke-web-service@v0.9.0
```

### PDF files

On Debian and Ubuntu:

```
sudo apt install bubblewrap poppler-utils tesseract-ocr
```

Tesseract reads English then. For another language, add its package, such as `tesseract-ocr-deu`, and start the service with [the option](#options) `--languages deu+eng`. If a language is missing, the text of a scanned page says so.

Ubuntu 24.04 does not let Bubblewrap make a sandbox unless you add a profile for AppArmor. Newer ones have it. Without a sandbox, no PDF is read.

### Searching

Searches go through [SearXNG](https://docs.searxng.org), a program of its own under the AGPL. It runs on your machine and passes each search on to public engines, so **they see your searches and your network address.** There is no index of the web that runs at home.

This puts it in `~/.local/share/searxng`. It needs git, curl, and Python with `venv` (`python3-venv` on Debian and Ubuntu). As the last step, it starts SearXNG now and with each login.

```
mkdir -p ~/.local/share/searxng
cd ~/.local/share/searxng
git clone --depth 1 https://github.com/searxng/searxng src
python3 -m venv venv
venv/bin/pip install -r src/requirements.txt -r src/requirements-server.txt
curl -fLO https://raw.githubusercontent.com/davidbarkhuizen/yoke-web-service/v0.9.0/searxng/settings.yml
mkdir -p ~/.config/systemd/user
curl -fLo ~/.config/systemd/user/searxng.service https://raw.githubusercontent.com/davidbarkhuizen/yoke-web-service/v0.9.0/systemd/searxng.service
systemctl --user daemon-reload
systemctl --user enable --now searxng
```

To see whether it works, open <http://127.0.0.1:8888> after some seconds, and search. If you have one elsewhere on this machine, start the service with [the option](#options) `--searxng http://127.0.0.1:PORT`. JSON must be on in its settings.

Engines block programs now and then. The settings turn on several, and a result names those that did not answer. If that happens often, [update SearXNG](#update).

## Start

**With your login,** and now:

```
mkdir -p ~/.config/systemd/user
curl -fLo ~/.config/systemd/user/yoke-web-service.service https://raw.githubusercontent.com/davidbarkhuizen/yoke-web-service/v0.9.0/systemd/yoke-web-service.service
systemctl --user daemon-reload
systemctl --user enable --now yoke-web-service
```

The unit expects the program in `~/.local/bin`, where `uv` puts it. It also starts SearXNG, if that has its unit. Both end when you log out, unless you run `sudo loginctl enable-linger $USER` once.

**Memory:** the unit allows 3 GB, for two programs that read PDF files at once, with up to 1 GB each. That is rarely needed: two A4 scans at once took 180 MB, and two with nearly the largest pictures 557 MB. On a computer with little memory, allow less:

```
mkdir -p ~/.config/systemd/user/yoke-web-service.service.d
printf '[Service]\nMemoryMax=2G\n' > ~/.config/systemd/user/yoke-web-service.service.d/memory.conf
systemctl --user daemon-reload
systemctl --user restart yoke-web-service
```

If the limit is reached, `systemd` stops the whole service and starts it again after 5 seconds. Calls that run then fail.

**On another machine** than yoke: install and start it there in the same way, with `enable-linger`, and [connect the two by SSH](https://github.com/davidbarkhuizen/yoke/blob/main/docs/install/tool-servers-on-another-machine.md). It needs no options for that, and still listens only on `127.0.0.1`. [Keys for sites](#keys-for-sites) belong on the machine where the service runs.

**Or by hand,** in a terminal, until you press `Ctrl+C`:

```
yoke-web-service
```

### Options

| Option | |
|---|---|
| `--port PORT` | Listen on another port of `127.0.0.1` than 7392. yoke finds it by itself |
| `--searxng ADDRESS` | Where SearXNG is, on this machine, if not at `http://127.0.0.1:8888` |
| `--languages LANGUAGES` | For OCR, such as `deu+eng` |
| `--keys FILE` | Where [the keys for sites](#keys-for-sites) are, if not in `~/.config/yoke-web-service/keys.toml` |

For the service that starts with your login, run `systemctl --user edit yoke-web-service`, and write the options in the file that opens. The empty line `ExecStart=` is needed:

```
[Service]
ExecStart=
ExecStart=%h/.local/bin/yoke-web-service --languages deu+eng
```

Then run `systemctl --user restart yoke-web-service`.

### Keys for sites

Some sites give more, or anything at all, only with a key. Write those that you have into `~/.config/yoke-web-service/keys.toml`, or in `$XDG_CONFIG_HOME` if you have set that. Nobody else may be able to read the file, or the service does not start:

```
mkdir -p ~/.config/yoke-web-service
touch ~/.config/yoke-web-service/keys.toml
chmod 600 ~/.config/yoke-web-service/keys.toml
```

```toml
[[sites]]
host = "api.example.com"
header = "Authorization"
prefix = "Bearer"
key = "invented-key-1234"

[[sites]]
host = "data.example.org"
header = "X-Api-Key"
key = "another-invented-key"
```

Then run `systemctl --user restart yoke-web-service`, and begin a new dialog in yoke. The site says which header it wants. With the two entries, it gets `Authorization: Bearer invented-key-1234` or `X-Api-Key: another-invented-key`.

- **A key goes only to exactly that host, and only by `https`,** at the usual port. `www.api.example.com` is another host. After a redirect to another one, it is not sent any more, also if that leads back
- **A model never sees a key,** only the names of the sites that have one. If a site repeats the key in its answer, it is removed there. It is not in errors and not in the log
- **You see it before a call:** yoke then asks `Let fetch_url send this to any site, with your key if it has one?`, with the address. The result says whether a key was sent
- **What a key opens, the model can read,** and it goes to whoever runs the model. A call only reads (`GET`), but with some sites even that can do something, or cost money. Use a key that can do as little as possible
- For a name and a password, use `header = "Authorization"`, `prefix = "Basic"`, and as `key` what `printf 'NAME:PASSWORD' | base64 -w0` gives. Some sites want their key as the name, without a password
- A key that has to stand in the address cannot be used, as it would be in the logs of others, and shown to the model
- At most 20 sites, and a key has at least 8 characters

## Use

**In yoke,** turn on the boxes in `llm.toml`:

```toml
[toolboxes]
web = "offer"
pdf = "offer"
```

They count for new dialogs. The service has to run on the same machine as yoke, or be [connected to it](https://github.com/davidbarkhuizen/yoke/blob/main/docs/install/tool-servers-on-another-machine.md). If you use yoke itself over SSH, its machine is the other one.

**In another program,** such as `curl`, here with `jq`: the address and a secret, new at each start, are in `$XDG_RUNTIME_DIR/tool-servers/yoke-web-service.json`, which only you can read.

```
server=$XDG_RUNTIME_DIR/tool-servers/yoke-web-service.json
curl -H "Authorization: Bearer $(jq -r .secret $server)" \
  -d '{"arguments": {"url": "https://example.com/"}}' \
  "$(jq -r .address $server)/v1/tools/fetch_url"
```

```
{"text":"Title: Example Domain\n\nThis domain is for use in …","source":"https://example.com/","notes":[]}
```

`GET /v1/info` says which tools there are, and what does not work now.

**If pages of a PDF are left,** the answer also has `more`, a sentence for the model on how to get them, such as `Call fetch_url again with first_page 6 for more`. Leave it out if no model can call the tool.

**`"email"`, beside `"arguments"`, is optional.** The rules of some sites ask programs to say whom to write to, and Wikipedia refuses those that do not. The address goes only to [these sites](src/yoke_web_service/net.py), Wikimedia's and that of the SEC, and only by `https`.

**To look for something** in a long page or a large file, give up to 20 phrases as `find`:

```
"arguments": {"url": "https://example.com/list.csv", "find": ["annual report", "jose munoz", "lee ann"]}
```

```
No line has all words of: "lee ann". Other spellings and transliterations were not looked for

"annual report": 1 place
line 48211: 48211;Report, annual;2024

"jose munoz": 1 place
line 50112: 50112;MUÑOZ, José;2024
```

- A line matches if it has all the words of a phrase, in any order, and also inside longer words. Case and accents do not matter. You get the first 10 places for each phrase. In a line of more than 2,000 characters, the words must be near each other, which the result says if nothing was found, and only what is around them is shown
- **No match is no proof that a name is not there.** It can be written in another way (`Mueller` for `Müller`, `Yuri` for `Юрий`), have an initial or a slip in it, or stand on two lines
- A file of plain text, CSV, JSON or XML is searched while it arrives, up to 500 MB and 150 seconds, also if it is packed by `gzip`. For HTML, the text of the first 5 MB is searched, or its source with `"raw": true`, and that also up to 500 MB. Of a PDF, the pages are searched that one call can read
- A note says how much was searched. If that was not all, the result says `No line in the part that was searched has …`

**What to expect**

- A search takes about a second. A page takes 1 to 4, and at most 30
- A PDF from the web stays in memory for 10 minutes after its last use, so that reading on in it does not fetch it again. The result says so. Pages, searches and your own files are not kept
- OCR takes 2 to 4 seconds for a page, and at most 5 pages are read at once. It can be wrong about names and numbers, and handwriting is mostly lost
- Scripts of a page are not run, so a page made by them has little text. The result says so
- `read_html` gives the text of an HTML file in the workspace, as `fetch_url` does for a page, from its first 5 MB. Links that do not have a whole address stay as they are
- With `"raw": true` beside `"url"`, you get the source of a page as it is
- Some sites refuse programs, with status 401 or 403. That is often so only for some of their addresses, and the message says so. It also says how to look for an old copy in the Wayback Machine, which is not done by itself. For some known sites, it names the official way instead, such as the interface of crates.io. For some of them, that is also a note on pages that work, as these often do not have what was asked for. Reddit allows no programs, so nothing is sent there, unless you have a key for it. With 429, it says when to try again, if the site does. If that is at most 10 seconds, it waits and asks once more by itself. Calls for the same site start at least 1 second after each other
- What a page says is text by a stranger. It can be wrong, or try to mislead a model
- A search or an address can carry something private out. A program that lets a model choose them should show them to you first

## Look after it

| | |
|---|---|
| Do they run? | `systemctl --user status searxng yoke-web-service` |
| What happened? | `journalctl --user -u searxng -u yoke-web-service` |
| Start again | `systemctl --user restart searxng yoke-web-service` |
| Stop, and do not start with the login | `systemctl --user disable --now searxng yoke-web-service` |

The log of yoke-web-service names tools and errors, and never searches, addresses, pages or files. That of SearXNG names the engines that failed. It writes some errors about engines at each start, which do no harm.

### If something goes wrong

| What you see | What to do |
|---|---|
| `no search engine answered`, with `timeout` for all | Your connection was probably gone for a moment. Try again after half a minute |
| The same, with `CAPTCHA`, `access denied` or `too many requests` | The engines refuse you for now. Wait, or [update SearXNG](#update) |
| `Nothing was found by …. Other engines did not answer` | Some engines found nothing, and those in the note failed. Try other words, or wait |
| `SearXNG does not run at …` | Start it. If it was started just now, wait some seconds |
| `SearXNG does not give JSON` | Its `settings.yml` needs `formats: [html, json]` under `search`, as [here](searxng/settings.yml) |
| `cannot use the keys: …` in the log | There is a mistake in [the file with your keys](#keys-for-sites). The message says where, and the service starts once it is right |
| `this tool is not what it was` in yoke | You have added the first key, or removed the last. Begin a new dialog |
| `cannot use port 7392` | It runs already, or another program has the port. See `--port` |
| `… is not installed` | Install [the programs for PDF files](#pdf-files), and start the service again |
| `… cannot be reached (no such host)` | The address is wrong, or your connection was gone |
| `web: no server` in yoke | The service does not run. If it is on another machine, the connection may be gone: `journalctl --user -u 'tool-servers-from@*'` |

### Update

**yoke-web-service:** install the new version over the old one, with its number in place of `v0.9.0`. `uv tool upgrade` does not do it, as it stays with the version that was named.

```
uv tool install git+https://github.com/davidbarkhuizen/yoke-web-service@v0.9.0
systemctl --user restart yoke-web-service
```

**SearXNG,** now and then, as engines change. Your settings stay:

```
cd ~/.local/share/searxng
git -C src pull
venv/bin/pip install -r src/requirements.txt -r src/requirements-server.txt
systemctl --user restart searxng
```

### From web-tool-service to yoke-web-service

Up to 0.8.0, this service was called web-tool-service. Do this once, on the machine where it runs. Both use port 7392, so the old one has to stop first:

```
systemctl --user disable --now web-tool-service
```

**Move what you have.** Leave out the line for a folder that is not there. The first has [your keys](#keys-for-sites), and is in `$XDG_CONFIG_HOME` if you have set that. The second has [the limit for memory](#start) and [your options](#options). The service keeps nothing else on disk.

```
mv ~/.config/web-tool-service ~/.config/yoke-web-service
mv ~/.config/systemd/user/web-tool-service.service.d ~/.config/systemd/user/yoke-web-service.service.d
```

If you wrote options, the old name also stands in the second folder, in the path of the program. This changes it:

```
sed -i 's/web-tool-service/yoke-web-service/g' ~/.config/systemd/user/yoke-web-service.service.d/override.conf
```

**Install and start the new one:**

```
uv tool install git+https://github.com/davidbarkhuizen/yoke-web-service@v0.9.0
curl -fLo ~/.config/systemd/user/yoke-web-service.service https://raw.githubusercontent.com/davidbarkhuizen/yoke-web-service/v0.9.0/systemd/yoke-web-service.service
systemctl --user daemon-reload
systemctl --user enable --now yoke-web-service
```

**Check it.** The first command says `active (running)`, and the second shows the file by which yoke finds it:

```
systemctl --user status yoke-web-service
ls $XDG_RUNTIME_DIR/tool-servers/yoke-web-service.json
```

**Remove the old one:**

```
rm ~/.config/systemd/user/web-tool-service.service
systemctl --user daemon-reload
uv tool uninstall web-tool-service
```

SearXNG stays as it is. Begin a new dialog in yoke, as one that has used the old service cannot use the new one.

**If yoke is on another machine,** its connection names the service too. Run this there, with your own name and machine in place of `me@server.local`:

```
sed -i 's/web-tool-service/yoke-web-service/g' ~/.config/systemd/user/tool-servers-from@.service
systemctl --user daemon-reload
systemctl --user restart tool-servers-from@me@server.local
```

### Remove

```
systemctl --user disable --now searxng yoke-web-service
rm ~/.config/systemd/user/searxng.service ~/.config/systemd/user/yoke-web-service.service
systemctl --user daemon-reload
uv tool uninstall yoke-web-service
rm -rf ~/.local/share/searxng
```

If you have a file with keys, delete it too: `rm ~/.config/yoke-web-service/keys.toml`. If you wrote options with `systemctl --user edit`, run `systemctl --user revert yoke-web-service` first.

## Develop

```
uv sync
uv run ruff check && uv run ruff format --check
uv run pytest
```

No test uses the internet. Those for PDF files need Bubblewrap and Poppler, and one each needs Tesseract and Ghostscript.

`uv run python -m yoke_web_service.sites` tries the advice for known sites with real requests, one for each, and prints only what fails, and how many fit. Run it twice before a release, at least an hour apart. To add a site, read its terms first: the advice must not lead to a way that a model may not use. Then write one more `Entry` in [`known.py`](src/yoke_web_service/known.py), and nothing else.

## Licence

[MIT](LICENSE)
