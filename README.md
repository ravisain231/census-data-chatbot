# Census Desk

Ask questions about the 2011 Census of India reports for Karnataka, Madhya Pradesh and Odisha. The chat returns cited figures, short report summaries, tables and charts. A local Qwen3 model selects tools and writes Python for comparisons and artifacts. No API key is required.

[Walkthrough video](walkthrough.mp4) (download the captioned MP4, 4 min 36 s) · [Design and trade-offs](DESIGN.md) · [Three failure cases](FAILURE_ANALYSIS.md) · [Report sources](sources/README.md)

## Run the complete application

Install Docker with Compose v2 and use Linux containers. From a clean checkout, run

```sh
docker compose up
```

Open **http://localhost:8501** when both services are healthy. The first build needs internet access for packages, the CPU inference runtime and a checksum-verified model download of about 523 MB. Allow several minutes and a few GB of disk space. Subsequent runs use the local images. No GPU or separate model installation is needed. Tested on Linux x86-64.

- Use `docker compose ps` for readiness and `docker compose logs -f` for diagnostics. FastAPI exposes [interactive API docs](http://localhost:8000/docs).
- Open **Source evidence** for page links, snippets and Markdown coordinates. **Agent activity** shows model choices, scopes, tool outputs, generated programs and any retries.
- **New chat** starts a new session. The local Docker volume retains prior sessions. Stop with `docker compose down`. Use `docker compose down -v` only to discard saved sessions.
- Run `docker compose up --build` after changing dependencies or the model. The current checkout is mounted read-only. Restart the app service to reload code changes.

## Questions to try

Start with **All states** selected. Each row below is a separate conversation. Use the follow-up in the same chat or follow the instruction in the right column.

| First message | Follow-up or check |
| --- | --- |
| What was the literacy rate in Cuttack in 2011? | Summarize the key findings in this district report. |
| Cuttack and Puri population | Show me a chart comparing population growth across these districts. |
| Odisha population | Build a table summarizing the urban vs rural breakdown from this report. |
| Summarize the Odisha report | Anything that looks inconsistent in the population numbers across these tables? |
| Check Odisha urban literacy for inconsistencies | Open Source evidence and compare PDF pages 82 and 83. |
| Which district had the highest gender ratio? | Open the evidence panel to download the ranked candidate data. |
| Top 5 districts in Karnataka by female literacy rate | What about rural? |
| Population of Odisha in 2021 | The app should decline the unsupported year. |

## Verify

With Compose running, use the following commands. The automated suite uses scripted model responses for repeatability. The final command calls the running model through FastAPI.

```sh
docker compose exec -T -e MODEL_URL= app python -m pytest -q -p no:cacheprovider
docker compose exec -T app python evaluate.py
docker compose exec -T app python smoke.py
```

The checked-in index covers 13 measures for three states and 110 districts. Counts default to 2011, both sexes and all residences. Some 2001 rates, shares, density and ratios are available. District names follow 2011 boundaries. Ask in English for one measure at a time. Summaries use selected executive-summary passages or a district profile. The app can miss answers outside these sections or indexed statements.

## Data and implementation

The three supplied Markdown reports and derived index are in this repository. Original PDFs are linked for review. To regenerate the index in a writable checkout with Python 3.12 and dependencies installed, run `python ingest.py`. Review the resulting diff before using it. The Compose application does not modify these files.

AI tools assisted implementation and testing. [llama.cpp](https://github.com/ggml-org/llama.cpp) serves [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) locally. [Monty](https://github.com/pydantic/monty) runs generated Python in a restricted interpreter. See [credits](THIRD_PARTY.md) for provenance. This is a private, single-user assignment demo. Keep both ports on localhost.
