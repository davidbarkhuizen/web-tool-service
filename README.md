# web-tool-service

A service that searches the web, fetches pages as text, and reads the text of PDF files: over HTTP, for programs with a language model in them.

**Status: not built yet.** There is only [the specification](docs/spec.md).

- **Local and open:** it runs on your own machine, needs no key and no account. Searching goes through [SearXNG](https://github.com/searxng/searxng), which passes each search on to public search engines
- **For pages and files from strangers:** it reads them away from the client's files and keys
- **Never into your own network:** it fetches only public addresses

Its first client will be [yoke](https://github.com/davidbarkhuizen/yoke), an LLM-integrated work environment for the terminal.

## Licence

[MIT](LICENSE)
