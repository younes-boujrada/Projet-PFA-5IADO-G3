# Casa Fjib discovery assistant

## What the professor can inspect

| Entry point | Path from UI to data | What makes the decision |
| --- | --- | --- |
| Planner place search | `App.jsx` → `fetchPois` in `frontend/src/api.js` → `list_pois` in `backend/main.py` → in-memory records loaded from `data/casablanca_places.json` | Lowercase substring search in name or zone, plus exact category, section, neighborhood and meal filters. Returns catalog order up to a limit. |
| Event calendar | `Home.jsx` / planner agenda → `fetchEvents` → `list_events` → `get_casablanca_events` and `upcoming_events` in `backend/tools.py` | Merges dated feed items with `data/events.json`, removes expired items in Casablanca local time, deduplicates and sorts. Previously there was no personalized event ranking. |
| AI trip planner | `runItinerary` → `POST /api/itinerary` → `create_itinerary` | `backend/llm_client.py:extract_intent` uses configured Gemini/Groq or a rule parser. `backend/tools.py:search_pois` combines spatial lookup, lexical overlap, popularity, distance and optional multilingual MiniLM similarity from `data/poi_vectors.npy`. `backend/solver.py:select_stops` applies a greedy utility score and checks time and cost. `build_why_stop` formats catalog fields into sentences. |
| Ask Casa Fjib | `frontend/src/Assistant.jsx` → `POST /api/assistant` → `backend/assistant.py:recommend` | Conversational retrieval and grounded, extractive generation for both record types. The catalog store is JSON loaded by FastAPI. No separate database server is required. |

The assistant carries bounded search criteria between messages in the browser. It resolves dates with `Africa/Casablanca`, applies eligibility checks first, then combines lexical matches with learned cosine similarity. For places, the assistant embeds shared category, subcategory and meal descriptions. Names and addresses remain available for exact matching. Events have individual title, venue and category descriptions. These assistant embeddings are computed with the same encoder on both sides; they are independent of the itinerary vector file.

The five highest-ranked eligible candidates (or a category-diverse shortlist for open-ended questions) go to a local **Qwen** language model through Ollama. The model selects records and composes reasons from their numbered evidence statements. The API resolves those references into text, rejects unknown indices, and fills remaining cards from eligible retrieval results. This is **extractive RAG**: the model can choose which evidence explains a match; it cannot supply a new price, invented venue or booking URL. The interface shows the actual generator and retrieval mode. With an unavailable generator it explicitly reports **catalog fallback**. Without the cached encoder it uses **keyword** retrieval.

## Run the local demo

1. Install the existing frontend and backend dependencies. Install Ollama and run `ollama serve` if its service is not already active.
2. Fetch the compact generator once with `ollama pull qwen2.5:0.5b`. Cache the assistant encoder once using `python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"`.
3. Start FastAPI from the project root with `python -m uvicorn backend.main:app --port 8000`. To run without downloading the itinerary planner's **separate** multilingual model, set `DISABLE_SEMANTIC_SEARCH=1` before launch. This switch affects the itinerary path; the assistant still uses its own cached encoder.
4. In `frontend`, run `npm ci` and `npm run dev`. Open the homepage and choose **Ask Casa Fjib**. The first query loads the models. Subsequent queries reuse the encoder and document vectors.
5. Optional settings: `OLLAMA_BASE_URL` (defaults to localhost:11434), `ASSISTANT_CHAT_MODEL`, and `ASSISTANT_EMBEDDING_MODEL` (cached model identifier or local directory). With FastAPI inside Docker on Windows, point `OLLAMA_BASE_URL` at `http://host.docker.internal:11434` and make the encoder available inside the container. Existing Gemini/Groq keys are optional for intent extraction. The tested local configuration uses the rule fallback for parsing, a learned encoder for retrieval, and Qwen for grounded explanations.

## Demonstration sequence

- **Brunch** → show the catalog's breakfast/brunch tag and estimated price. Click **Show on map**.
- **Where can I have brunch with friends in Maarif?** → **What about near Oulfa?** → **Something cheaper**. The topic stays active. Cheaper means a starting price strictly below the least expensive preceding card. An empty answer is valid.
- **What can I do in Casablanca this Sunday with a budget of 100 MAD?** → inspect the resolved date and prices. Place opening hours and availability on that date may need confirmation.
- **Are there any concerts in Casablanca this weekend?** → for December 12–13, 2026 the verified catalog has no matching concert. Reply **any date** to keep the concert criterion and find the March 26, 2027 listing.
- **I want somewhere quiet to work near Oulfa.** → inspect the address/name match and the warning about quietness and Wi-Fi.
- **Something cheaper** in a new chat → the assistant asks for a maximum price. Use **Start a new search** between unrelated demos when desired.

## Data boundaries

Oulfa is not one of the 13 canonical zones. Oulfa matching uses explicit name/address evidence; it does not imply a measured radius. Brunch tags describe catalog classifications rather than verified menus. The catalog has no verified noise, Wi-Fi, laptop or group-seating fields. Place prices are mostly category-level estimates. A budget permits an **estimated starting price** within the limit, and cards display the range. Unknown prices cannot qualify for a budget match. The six curated event listings do not include ticket prices; source links are available. This is discovery assistance, not live availability, ticketing or a reservation system.

Run the date, budget and context regression checks with `python -m pytest backend/tests/test_assistant.py -q`.

