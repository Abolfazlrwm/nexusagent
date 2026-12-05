# Support

Where to get help with NexusAgent, in the order that will get you an answer
fastest.

## Documentation

- **README** — full feature list, quickstart, runnable snippets and the
  honest "not implemented" table:
  https://github.com/Abolfazlrwm/nexusagent#readme
- **Guides & concepts** — custom tools, custom providers, async, streaming,
  memory: https://github.com/Abolfazlrwm/nexusagent/tree/main/docs
- **Protocol reference** — the vendor-neutral HTTP wire format:
  https://github.com/Abolfazlrwm/nexusagent/blob/main/docs/protocol.md
- **Architecture decision records** — why the core is shaped the way it is:
  https://github.com/Abolfazlrwm/nexusagent/tree/main/docs/adr

## Try it first

The fastest answer to "does it work with X?" is usually the in-browser demo:
it loads the real wheel from PyPI (via Pyodide) and runs the actual agent
loop, tool loop and conversation memory — no install, no API keys.

- GitHub Pages: https://abolfazlrwm.github.io/nexusagent/
- Mirrors: https://nexusagent-demo.vercel.app ·
  https://huggingface.co/spaces/Abol0pati/nexusagent-demo

## Bugs and feature requests

Open an issue on https://github.com/Abolfazlrwm/nexusagent/issues — blank
issues are disabled on purpose, so use the template that fits:

- **Bug report** — include reproduction steps, expected vs. actual behavior,
  and your Python version. A failing snippet beats a paragraph.
- **Feature request** — describe the problem you are solving, not just the
  API you want. Big ideas: read
  [CONTRIBUTING.md](https://github.com/Abolfazlrwm/nexusagent/blob/main/CONTRIBUTING.md)
  first; public-API changes need an issue and usually an ADR.

## Security

Do **not** open a public issue for a vulnerability. Follow
[SECURITY.md](https://github.com/Abolfazlrwm/nexusagent/blob/main/SECURITY.md)
and use GitHub's private vulnerability reporting.

## Response expectations

NexusAgent is maintained by a single maintainer. Issues are triaged when
time allows — there is no SLA. Please search existing issues before filing;
duplicates slow everyone down.
