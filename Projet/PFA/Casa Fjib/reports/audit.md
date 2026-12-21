# Casa Fjib AI audit and demo notes

## Original recommendation logic

The browse and itinerary flows use deterministic filters, spatial indexes, keyword matching, semantic vectors, and business rules for dates, budgets, category diversity, and route ordering. They did not use a language model to invent catalog facts. The earlier event feed was separate from recommendation retrieval and could contain stale source records.

## Current grounded assistant

`src/model/knowledge.py` loads only the hashed processed release and combines BM25 keyword scores with local MiniLM cosine similarity. `src/model/qa.py` performs exact field projection for dates, prices, locations, hours, and duration. `backend/assistant.py` retrieves eligible place or event cards, applies date and budget rules, and optionally asks a local Ollama model to select evidence clauses. The resolver discards any model text and rebuilds reasons from catalog facts. Unknown or low-confidence facts return `Information not available in the dataset`.

Relative dates are evaluated in Casablanca local time. Past events are excluded for future-event requests. Follow-up context is carried in the assistant request and re-used by the criteria parser.

## Local model and measured evaluation

`src/model/train.py` trains a small PEFT LoRA selector over field-selection examples. It does not memorize catalog facts. The generated adapter is in `artifacts/field-selector/` and is tied to the release hash. `reports/eval_summary.md` records a held-out test of 492 catalog entities plus three out-of-domain questions. The guarded base system reached 0.451 exact match with 0 unsupported claims. The LoRA guarded system reached 0.448 exact match with 0 unsupported claims. The small adapter therefore remains optional and the deterministic guard remains authoritative.

## Demo

Run `python -m src.data.clean_dataset`, then start the backend and frontend. Try a keyword such as `Brunch`, a natural-language request such as `Where can I have brunch with friends in Maarif?`, an event request containing `this weekend`, a follow-up such as `Something cheaper`, and an unrelated question. Show the returned cards, source IDs, and the explicit abstention response.

The demo needs the local `sentence-transformers/all-MiniLM-L6-v2` cache for semantic retrieval. Ollama is optional. Without it, the catalog fallback still returns grounded cards. The adapter requires the pinned SmolLM2 base model and the dependencies in `src/model/requirements.txt`.
