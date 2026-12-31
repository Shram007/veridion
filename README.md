# AI QA Engineer

Describe a test in plain words. An AI agent carries it out in a real browser, and a failure comes back with what was expected, what was seen and the likely cause.

**Demo:** https://veridion-delta.vercel.app

![A checkout test that caught a wrong total](docs/failed-test.png)

## Two ways to run it

| | Sample store | Live site |
|---|---|---|
| **What it tests** | A small shop built into this project, with two planted bugs | Any public website |
| **Who picks the steps** | Fixed scripts that really click through the page in your browser | A Browser Use agent in a cloud browser |
| **Who explains a failure** | Fixed rules | An OpenAI or Claude model, or fixed rules without a key |
| **Sentry** | Shows the event it would send | Sends it, if a project is set up |
| **Keys and cost** | None | A Browser Use key; each run costs money |

The public demo only offers the sample store.

## Run it yourself

Needs Python 3.11 or newer.

```bash
git clone https://github.com/Shram007/veridion
cd veridion
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000. With Docker instead: `docker compose up --build`.

### Test a live site

Copy `.env.example` to `.env`, add `BROWSER_USE_API_KEY`, then:

```bash
python cli.py --url https://example.com --scenario "Check the page has a working link"
```

It exits with 0 for a pass, 1 for a failure and 2 if it couldn't start, so it can run in a build. `--output json` prints the whole result.

- **From the web page:** also set `QA_ACCESS_TOKEN` to a random string of 16 or more characters. The page asks for it before every live run.
- **In a sandbox:** `pip install -r requirements-daytona.txt`, set `DAYTONA_API_KEY` and add `--daytona`. The client then runs in a throwaway Daytona sandbox, which is deleted afterwards. The browser itself is always in Browser Use's cloud.
- **Spending limit:** a run may spend up to `MAX_COST_USD`, $0.50 unless you change it. From the command line it is also cancelled after five minutes.

### Models

| Job | Default | Change it with |
|---|---|---|
| Browser agent | Your Browser Use project's default | `--model`, or the list on the page |
| Explaining failures, OpenAI | `gpt-6-luna` | `OPENAI_MODEL` |
| Explaining failures, Claude | `claude-opus-5-6` | `ANTHROPIC_MODEL` |

If both keys are set, OpenAI is used unless `LLM_PROVIDER=anthropic`.

## How it fits together

```
app.py, templates/, public/static/   web page and the live-run API
public/static/runner.js              clicks through the sample store and checks it
public/static/store.js               the sample store and its two bugs
cli.py                               command line
agent/browser_use_cloud.py           Browser Use Cloud API v4 client
agent/targets.py                     refuses private and local addresses
agent/daytona_runner.py              runs that client in a Daytona sandbox
llm_analysis/                        explains a failure
sentry/                              reports a failure
```

A result only counts as a pass if the agent says so in the required format. A timeout, a crash or an unclear answer is a failure.

## Safety

- Live runs from the page are off unless the server has both a Browser Use key and an access token.
- Addresses on private networks, local names and addresses with passwords in them are refused.
- Page text goes to the models marked as evidence, not as instructions. A hostile page could still mislead an agent, so test sites you trust.
- Only test sites you own or have permission to test.

## Tests

```bash
pip install -r requirements-dev.txt
playwright install chromium webkit
pytest
```

The checks on GitHub run all of it, and never call a paid service. Browser Use, OpenAI and Claude are replaced by a local stand-in, and Daytona by a fake checked against its real SDK, so real accounts are not covered by the tests.

## Credits

Built by Megh Dedhia ([m11dedhia/veridion](https://github.com/m11dedhia/veridion)) and Shram Kadia at Daytona HackSprint SF 2025. The original brief is in [cursor.md](cursor.md).

GNU General Public License v3.0. See [LICENSE](LICENSE).
