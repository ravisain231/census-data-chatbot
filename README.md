# Census Desk

Ask questions about the 2011 Census of India in Karnataka, Madhya Pradesh and Odisha. The app runs locally without an API key. Every reported figure comes from an indexed table cell or an explicit calculation over cited cells.

## Run

Use Python 3.12 on Linux, macOS or Windows with WSL. The lookup uses /bin/bash and grep. Run the following commands inside the extracted project folder.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open http://localhost:8501. The checked-in index is ready to query. Internet access is needed for installing packages, opening the linked PDF reports or using the optional model.

To enable optional OpenAI question suggestions, copy .env.example to .env, set OPENAI_API_KEY and enable the sidebar toggle. When local parsing fails, the question and requested context may go to the configured provider. The model can inspect files and propose a supported rephrasing. Confirm by asking the suggested question. All displayed results use the same deterministic pipeline. A scripted provider tests the integration offline. Live model calls require credentials.

## Five-minute demonstration

1. Ask **Compare the population of Karnataka and Odisha**. The absolute gap is 19,121,079. Open Source evidence. Karnataka's national table reports Odisha as 4,19,74,218. Odisha's report gives 41,974,218 on PDF pages 13 and 40. These three observations describe one fact.
2. Ask **Top 5 districts in Karnataka by female literacy rate**. Dakshina Kannada leads at 84.13%. Open Agent activity to see the indexes and the filtered metric file. The ranking excludes the state total and retains ties at the cutoff.
3. Ask **Odisha population**, then **What about rural?**. The second answer is 34,970,562. A place, residence or year can carry over from the last successful question.
4. Ask **Compare literacy in Karnataka in 2001 and 2011**. The difference is 8.72 percentage points. Ask **Population of Odisha in 2021** to see how missing data is handled.
5. Run the evaluation and the injected conflict test below. A count that differs by one person triggers review. The test only changes an in-memory copy.

```sh
python evaluate.py
python -m pytest -q tests/test_chat.py::test_conflicting_read
python -m pytest -q
```

## Directory architecture

```text
app.py                        Streamlit history, state selection and evidence
agent/
  query.py                    English intent and dimension parsing
  answer.py                   scoped lookup, ranking and calculations
  loop.py                     bounded optional model loop
  tools.py, workspace.py      tool definitions and path containment
sources/                      supplied reports in Markdown
ingest.py                     reproducible table extraction and checks
census.py                     dimension keys, evidence and conflict policy
knowledge/
  INDEX.json                  place names and aliases for routing
  ontology.json               shared measures and units
  tenants/{karnataka,mp,odisha}/
    INDEX.json                indicator to file mapping
    ontology.json             Census codes, local names and statement mapping
    facts/*.jsonl             one metric per file
workspace/findings/           generated local audit files, ignored by Git
tests/                        ingestion, tools, conflict policy, UI and queries
```

Each state is a logical tenant for this case study. Selecting All states permits comparisons. Source document and subject geography are independent, so the Karnataka report can corroborate an Odisha fact. This is a local demo with a geography filter. A deployment with private customer data would require authenticated tenant isolation.

The only four capabilities are **Read**, **Bash**, **Write** and **Edit**. The host creates a pending finding using Write. Read loads the routing index, shared ontology and relevant tenant files with a per-turn cache. Bash passes validated arguments to a fixed grep pipeline and returns matching records. It scans a metric file and never executes arbitrary model text. The host checks scope, recomputes evidence agreement and performs arithmetic. Edit atomically finalizes the finding. Source paths are read-only to the agent. A model cannot issue writes. Findings persist on disk after clearing chat and include the question, result and trace. Remove workspace/findings to clear saved sessions.

## How conflict decisions work

A fact key contains state, Census code, measure, year, sex, residence and unit. Child and scheduled-group populations use separate measures. State and district levels use distinct codes. Only evidence sharing a key is compared. Different years, rural and total counts, and different populations remain separate.

- Parse valid Indian and international digit grouping with Decimal. Preserve the raw cell, document, PDF page, Markdown marker, line and column.
- Require exact count agreement. For percentages, the most precise observation must round to each less precise observation at its published precision. Never average incompatible values or use duplicate votes.
- Check sex and residence totals. Check 2011 shares, participation, sex ratios and literacy where components exist. [The Census literacy denominator](https://censusindia.gov.in/nada/index.php/catalog/42604/download/46256/Census%20of%20India%202011-PCA%20Release.pdf#page=34) excludes children aged 0–6.
- Emit FACT for lookups, COMPARISON for rankings and comparisons, DERIVED for combined counts, MISSING_DATA for unsupported or ambiguous inputs, and CONFLICT for incompatible measurements. A conflict blocks the result. An incomplete district set blocks ranking.

## Measured evaluation

| Check | Result |
| --- | ---: |
| Structured facts | 13,221 |
| Extra observations retained | 1,404 |
| Distinct keys with repeated evidence | 1,401 |
| Escalations using raw string inequality on those keys | 6 |
| Unresolved after normalization and validation | 0 |
| One-person count conflicts detected after injection | 564 / 564 |

The six disagreements were the total, male and female state populations for MP and Odisha in two comma conventions. No naturally contradictory count was identified in the indexed sample. The injected cases append one changed observation to each repeated count key. These results establish behavior on this corpus and test set. They do not estimate production recall or general question-answering accuracy.

## Data boundaries and reproduction

The index contains 3 states and 110 districts on 2011 boundaries. The 13 measures cover population, child population, SC and ST populations, population share, density, sex ratio, child sex ratio, decadal growth, literates, literacy rate, workers and work participation rate. Selected 2001 rates, ratios, density and shares are available. Decadal growth describes 2001–2011. Counts default to 2011, both sexes and all residences. Population share requires rural or urban. Sex ratios use females per 1,000 males.

Use short English questions with one measure at a time. City, village, current estimates, unrestricted narrative search and unindexed indicators are outside scope. The grammar is bounded and can misinterpret complicated phrasing. Check the returned dimensions. When comparing more than two records the table shows the records without a pairwise difference.

Run **python ingest.py** from the project root to regenerate the index from the three supplied Markdown files. The parser handles the density/proportion table swap and is specific to these report layouts. The supplied page markers differ from PDF page numbers. The mapping in ingest.py was checked against the indexed statement headings using extracted PDF text for MP and OCR for Karnataka and Odisha. The tests compare every indexed observation with its Markdown cell. The PDF check covered headings and spot checks, not a second transcription of every cell. See [source details and reused code](THIRD_PARTY.md).

## Interview discussion

The application uses ordinary files because three reports fit comfortably on disk and exact scoped lookups are easy to audit. The most important distinction is between repeated evidence and independent facts. A second occurrence increases provenance without giving a value another vote. The main trade-off is maintaining explicit table mappings and a bounded query grammar. At larger scale, measure lookup latency, track manual review outcomes and validate new report layouts before extending coverage.

Implementation was AI-assisted. The third-party notices identify adapted code. The evaluation, regression tests and per-answer evidence are the checks to rerun before presenting a change.
