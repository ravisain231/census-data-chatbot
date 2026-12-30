# Design decisions

## Request path

Streamlit calls FastAPI with a UUID, a question and an optional state. The API owns conversation state. The app container runs the two Python processes together for a single-machine demo. The model container exposes llama.cpp only to the Compose network. The first build downloads the pinned CPU runtime and Qwen3 weights and verifies their hashes. Local inference lets reviewers reproduce real model calls without obtaining a provider account.

1. **Load context.** `agent/service.py` reads prior successful scope and recent dialogue. A new chat or a changed state starts a fresh session.
2. **Select a tool.** `agent/model.py` asks Qwen3 for a schema-constrained JSON call selecting lookup, summary, table, chart or audit. The host supplies the original question and binds arguments to the report catalog. Explicit output requests take priority if the small model disagrees. A failed call is logged and a bounded local route remains available. The protocol uses typed JSON over the chat endpoint.
3. **Retrieve evidence.** `agent/query.py` resolves the geography, measure, year, sex, residence and operation. `agent/tools.py` accepts only catalog and metric paths. It rejects symlinks and out-of-scope state files. The reader parses JSON fields independently of their order. At this scale a scan of one metric file keeps the implementation small.
4. **Compute.** `agent/answer.py` checks completeness and reconciles the requested observations before combining, ranking or comparing them. For a change or gender gap, it pairs the two values per district before ranking. Rankings retain cutoff ties and the evidence for the whole candidate set.
5. **Run analysis.** For a two-row difference or an artifact, the model receives a programming task derived from the resolved operation and input shape. It writes a Python expression over a variable named rows. It can compute the difference, sort chart points or construct the table. The host adds a row-count print and passes the actual data separately. The model never supplies authoritative figures. An independent check compares the scalar or every returned label and value with the expected result. For comparisons, the generated calculation serves as a cross-check on the decimal calculation. The UI uses the validated output order for artifacts.
6. **Render and persist.** A typed reply contains the scope, rows, numbered claims, page-level evidence and events. The UI draws a chart with Vega-Lite or presents a table. A source reference leads to the quoted row or sentence, PDF page and Markdown location. Source IDs for a derived row identify both inputs. The full candidate file is available for rankings.

## Evidence policy

Each fact key includes state, Census code, measure, year, sex, residence and unit. Source document is independent of the subject. Odisha’s population appears in both Karnataka’s national comparison table and Odisha’s report. Indian and international comma groupings normalize to the same Decimal. Counts must agree exactly. Percentages at different precision must agree after rounding. The ingestion checks totals, shares, work participation, sex ratios and the age-seven-and-over literacy denominator where components are present.

The supplied reports are structured enough to avoid vector search for numerical lookups. Summaries use extractive selection from report highlights, with a small cited profile for districts. The audit tool additionally checks the transcribed Odisha state literacy graphs against the tables. For 2011 urban literacy, [Statement 19](sources/odisha.md#L3955) shows 85.7% and [Graph 18](sources/odisha.md#L4014) shows 85.8%. The explicit audit displays both. Ordinary lookups use indexed statements only. Graph coverage is limited and a Markdown transcription can itself contain errors.

## Execution and recovery

Monty runs in a separate subprocess without mounted directories, external functions or OS callbacks. The host restricts syntax and calls, limits memory, execution time and printed output, and collects output and error diagnostics. The API never runs generated text in the host Python interpreter or a shell. A syntax error, runtime failure or invalid result goes back to the model once. If the retry fails, the trace discloses fallback to independently verified source rows. Missing or incompatible evidence blocks the numeric result. Model downtime can still leave local retrieval available after startup.

## Memory and inspection

The named Docker volume holds `workspace/sessions/<session>/history.jsonl` and a directory per turn containing `turn.json` plus `artifact.json` for charts and tables. The history stores the question, answer preview, chosen geography and structured query. The turn file keeps citations, intermediate events, generated code and bounded execution output. The API reads the last eight entries for context and sends at most two recent exchanges to the model. An unsupported turn leaves the last successful scope intact. A failed model suggestion cannot change a requested year or geography.

There is no authentication, concurrent session scheduler or automatic retention policy. UUIDs group local conversations. The app is intended for one reviewer at a time on localhost. Restarting the browser starts a new session.

## Test strategy and cuts

The test suite checks ingestion against Markdown, retrieval, arithmetic, tool access, citations, session isolation, agent recovery, generated code, API validation and UI behavior. The separate live smoke run checks actual model calls. The conflict evaluation injects one-person disagreements into repeated count observations. It measures that policy only.

I kept one model, a file index, fixed rendering contracts and a small set of analytical operations. A short English grammar still limits paraphrases. Comparative rankings use the published values and can be sensitive to mixed rounding. Extending section coverage and evaluating independent questions would be my next priorities. See [failure analysis](FAILURE_ANALYSIS.md).
