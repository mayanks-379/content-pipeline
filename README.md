# Content pipeline

Turns a post idea into a fact-checked LinkedIn draft. Four LLM agents research, write, check and edit it, and nothing is approved without a person.

Built with LangGraph, Gemini, Tavily web search (through its MCP server), Streamlit and Langfuse.

## How it works

```mermaid
flowchart TD
    idea([Idea, audience, tone]) --> researcher[Researcher]
    researcher -- "fewer than 2 relevant sources" --> stop([Stop: failed])
    researcher --> writer[Writer]
    writer --> checker[Fact checker]
    checker -- "all claims supported" --> editor[Editor]
    checker -- "unsupported claim" --> revise{Revise}
    editor -- "rejected" --> revise
    editor -- "approved" --> scoring[Scoring]
    revise -- "claim needs a source" --> researcher
    revise -- "wording or style" --> writer
    revise -- "2 rewrites used up: escalate" --> scoring
    scoring --> human{Human approval}
    human -- "approve, or edit and approve" --> publisher[Publisher]
    human -- "reject with comments" --> writer
    human -- "discard" --> stop2([Stop: discarded])
```

- **Researcher** searches the web, extracts facts from each result and drops results that are off topic.
- **Writer** drafts the post using only those facts, naming who reported them.
- **Fact checker** matches every claim against the facts. An LLM does the matching, and code rules catch numbers and absolute words ("proves", "eliminates") that no source used.
- **Editor** applies fixed rules (150-300 words, 2-4 hashtags, no markdown, only researched URLs) and an LLM review of the hook, structure and tone.
- **Human approval** pauses the run with a LangGraph interrupt. The state is saved in SQLite, so a run can be approved later, even after a restart. Rejection comments stay in force for later rewrites.

Publishing to LinkedIn is **not built yet**. Approving a post marks it approved and nothing is sent.

## Setup

Needs Python 3.11.

```bash
git clone https://github.com/mayanks-379/content-pipeline.git
cd content-pipeline
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

Fill in `.env`:

| Setting | What it is for |
| --- | --- |
| `GOOGLE_API_KEY` | Gemini, from Google AI Studio |
| `TAVILY_API_KEY` | Web search |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | Run traces (set the host for your region) |

`GEMINI_MODEL` is the default model. Any agent can use a different one through `GEMINI_MODEL_WRITER`, `GEMINI_MODEL_CHECKER`, `GEMINI_MODEL_JUDGE` and so on. The free tier has low daily limits, and each post takes several requests.

To use Azure OpenAI, set `LLM_PROVIDER=azure` and the `AZURE_OPENAI_*` values. This path has not been tested against a real deployment.

## Running it

Web app, with a form for new posts, an approval queue and history:

```bash
streamlit run app.py
```

To look around without any API keys, switch on **Stub mode** in the sidebar. The agents are replaced by placeholders and the drafts are dummy text.

From the command line:

```bash
python -m scripts.run_pipeline "The real cost of technical debt" "CTOs" "direct"
python -m scripts.approve start "The real cost of technical debt" --audience CTOs
python -m scripts.approve list
python -m scripts.approve approve RUN_ID
```

## Tests

These need no API keys:

```bash
python -m scripts.run_stub_graph        # routing, including the rewrite limit
python -m scripts.test_approval         # pause, resume and every approval action
python -m scripts.test_app              # the web app, headless
```

## Evaluation

`eval/test_cases.json` holds 16 ideas. Four are deliberately difficult: a recent event, two common myths and a framework that probably does not exist.

```bash
python -m eval.evaluate                 # run what is left; safe to stop and resume
python -m eval.evaluate --summary       # print the score table
```

### Results so far

5 of the 16 ideas have been run. None of the difficult four is among them.

| Idea | Quality (1-5) | Rewrites |
| --- | --- | --- |
| AI agents in customer support | 4.2 | 0 |
| Remote work and productivity | 4.0 | 2 |
| Generative AI for small businesses | 3.2 | 1 |
| Cost of technical debt | 4.6 | 1 |
| Healthcare cybersecurity threats | 4.0 | 0 |
| **Average** | **4.0** | **0.8** |

All five finished without escalating, and passed the length, hashtag and formatting rules.

Quality is scored by an LLM judge on hook, clarity, information density, actionability and tone. The fact checker found no unsupported claims in the final drafts, but a draft has to get past that checker to finish, so this is not an independent measure of accuracy.

## Limitations

- The fact checker confirms that a post matches its sources, not that the sources are right. Search results include personal blogs and vendor pages.
- The researcher searches for the idea only and does not take the audience into account.
- LinkedIn only.

## Layout

```
app.py              web app
src/agents/         researcher, writer, fact checker, editor, scoring
src/graph.py        the LangGraph graph
src/router.py       routing and the rewrite limit
src/approval.py     human approval and saved runs
src/config.py       model selection, retries and fallback
scripts/            command line tools and tests
eval/               test ideas and the evaluation runner
```
