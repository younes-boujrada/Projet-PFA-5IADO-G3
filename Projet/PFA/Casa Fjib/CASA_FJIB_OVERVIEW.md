# Casa Fjib — Agent Briefing (Complete Overview)

> **Pour un agent IA qui reprend ce projet sans contexte préalable.**
> Dernière mise à jour : 30 novembre 2026 — Statut : fonctionnel, 30 tests passent, eval 100%.

---

## 1. C'est quoi ?

**Casa Fjib** est une application web de **génération d'itinéraires touristiques IA pour Casablanca**, développée comme projet de fin d'études (PFE / Sujet 32).

- Saisie en langage naturel **FR / AR / EN / Darija / Arabizi**
- Solver **orienteering glouton** sur 4 946 POIs OSM+Overture réels
- Contraintes : budget (MAD), durée, transport, mode Halal, météo, Ramadan, Prière du vendredi
- Multi-jours (1–3), audio stories, QR share, carte Leaflet, transports en commun réels (101 arrêts tram/train OSM)
- Stack : **FastAPI + React + Vite + MiniLM embeddings**

**Dépôt** : `c:\Users\malda\OneDrive\Documents\Projects\PFE1`

---

## 2. Arborescence du projet

```
PFE1/
├── backend/
│   ├── main.py           # FastAPI app, tous les endpoints
│   ├── solver.py         # Greedy orienteering + Plan B météo + Ramadan
│   ├── tools.py          # Météo, transits, RSS events, TTS stories
│   ├── llm_client.py     # Gemini → Groq → rule_fallback, sanitize()
│   ├── schemas.py        # Pydantic models
│   ├── requirements.txt
│   ├── Dockerfile
│   └── tests/
│       ├── test_api.py   # 6 tests end-to-end (health, FR+Darija, out-of-scope, feedback, rate limit, multiday)
│       └── test_solver.py# 6 tests solver (budget, quotas, locked, prayer, Ramadan+weather, Plan B)
├── frontend/
│   ├── src/
│   │   ├── App.jsx       # UI principale complète
│   │   ├── MapView.jsx   # Leaflet, transit heuristic, polyline, click-to-pick
│   │   ├── api.js        # Toutes les fonctions fetch + parseJson()
│   │   └── index.css     # Styles + .qr-box, .events-list, .refine-bar
│   ├── public/sw.js      # Service Worker (cache OSM tiles + app shell)
│   ├── package.json      # qrcode dep inclus
│   └── vite.config.js    # Proxy /api → 127.0.0.1:8000
├── data/
│   ├── casablanca_places.json   # 4 946 POIs (OSM + Overture)
│   ├── poi_vectors.npy          # Embeddings MiniLM L12 (384 dims)
│   ├── transit_stops.json       # 101 arrêts tram/train OSM réels
│   ├── heritage_stories.json    # 12 histoires patrimoniales curatées
│   ├── local_tips.json          # 9 tips par zone
│   ├── trails.json              # 3 circuits : art_deco_gauthier, medina_hassan_ii, habous_heritage
│   ├── events.json              # Fallback statique []
│   └── corrections.jsonl        # Feedback append log
├── eval/
│   └── run_eval.py       # 30 scénarios ablation (A/B/C/D)
├── .github/workflows/ci.yml
├── docker-compose.yml
└── CASA_FJIB_OVERVIEW.md  ← ce fichier
```

---

## 3. Stack technique

| Couche | Techno |
|--------|--------|
| Backend | Python 3.12+, FastAPI, Uvicorn |
| Solver | Greedy orienteering maison, sentence-transformers (MiniLM-L6-v2) |
| LLM | Gemini 1.5 Flash → Groq Llama-3 → rule_fallback déterministe |
| Prière / Ramadan | `adhan` (calcul maghrib dynamique), `hijridate` |
| Météo | Open-Meteo (gratuit, cache 30 min) |
| RSS Events | casaevents.ma + visitcasablanca.ma (cache 1h) |
| Routing | OSRM public demo (`router.project-osrm.org`) |
| Frontend | React 18, Vite 5, Leaflet, qrcode |
| Carte | OpenStreetMap tiles (`tile.openstreetmap.org`) |
| CI | GitHub Actions (pip + pytest + npm ci + build) |
| Docker | backend/Dockerfile + frontend/Dockerfile + docker-compose.yml |

---

## 4. Lancer en local

### Backend
```bash
cd c:\Users\malda\OneDrive\Documents\Projects\PFE1
pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```
Ouvrir : **http://127.0.0.1:5173**

### Variables d'environnement optionnelles
| Variable | Effet |
|----------|-------|
| `GEMINI_API_KEY` | Active LLM Gemini (sinon rule_fallback) |
| `GROQ_API_KEY` | Active LLM Groq fallback |
| `DISABLE_WEATHER=1` | Désactive Open-Meteo (pour tests) |
| `DISABLE_EVENTS_LIVE=1` | Désactive RSS live (pour tests/eval) |
| `DISABLE_SEMANTIC_SEARCH=1` | Désactive MiniLM (pour tests rapides) |

### Docker
```bash
docker-compose up --build
```
Ports : backend 8000, frontend 3000.

---

## 5. API Endpoints

### `GET /api/health`
Retourne `{"status": "ok"}`. Polled par le frontend toutes les 3s au démarrage.

### `GET /api/pois?zone=&category=&q=`
Filtre les 4 946 POIs. `q` déclenche la recherche sémantique MiniLM si disponible.

### `GET /api/events`
Events live RSS (casaevents.ma + visitcasablanca.ma). Cache 1h. Fallback statique `events.json`.

### `GET /api/trails`
Retourne les 3 circuits curatés avec stops pré-définis.

### `GET /api/itinerary/{id}`
Récupère un itinéraire précédemment généré par son ID.

### `POST /api/itinerary`
**Corps (ItineraryRequest)** :
```json
{
  "query": "Je veux visiter le patrimoine Art Déco",
  "zone": "Gauthier",
  "duration_min": 180,
  "budget_mad": 150,
  "transport": "petit_taxi",
  "language": "FR",
  "mode": "standard",
  "halal_mode": false,
  "days": 1,
  "exclude_poi_ids": [],
  "locked_poi_ids": [],
  "refinement_text": ""
}
```
**Réponse (ItineraryResponse)** :
```json
{
  "id": "uuid",
  "stops": [
    {
      "poi_id": "...",
      "name": "Cathédrale Sacré-Cœur",
      "category": "museum",
      "lat": 33.587,
      "lon": -7.636,
      "cost_mad": 0,
      "duration_min": 30,
      "transport_to": "petit_taxi 15 DH",
      "weather_warning": null,
      "audio_story": "Construite en 1930 par Paul Tournon...",
      "planned_time_slot": "Golden Hour",
      "day": 1
    }
  ],
  "total_cost_mad": 95,
  "total_duration_min": 165,
  "weather_summary": "Partiellement nuageux, 18°C",
  "events": [...],
  "route_geojson": {...},
  "trail_id": null
}
```

### `POST /api/feedback`
```json
{"itinerary_id": "...", "rating": 4, "comment": "Super!"}
```
Append dans `data/corrections.jsonl`.

**Rate limit** : 60 req/min par IP (via `slowapi`).

---

## 6. Solver Logic (`solver.py`)

### Algorithme principal
1. **Parsing LLM** → `llm_client.py` extrait `{zone, category, duration_min, budget_mad, transport, language, halal_mode, days, refinement_text}`
2. **Filtrage POIs** : zone → catégorie → recherche sémantique MiniLM (cosine similarity)
3. **Score POI** : `base_score * weather_multiplier * halal_filter * category_diversity`
4. **Greedy orienteering** : tri par score décroissant, contraintes budget+durée strictes
5. **Plan B** : si `len(stops) < 2 && duration >= 90` → relaxe zone + catégorie, re-score
6. **OSRM routing** : calcul polyline + durées réelles de trajet en parallèle avec météo
7. **Assign time slots** : Golden Hour (±30min maghrib), Iftar post-Ramadan, etc.
8. **Trim loop** : retire les stops les plus chers si dépassement budget

### Weather Logic (`select_stops`)
Sous météo adverse (pluie/vent > 20km/h) :
- Plage, parc, promenade : score × 0.35
- Musée, café, restaurant : score × 1.35

### Ramadan Logic
- `is_casablanca_ramadan()` via `hijridate` (Hijri calendar)
- Slots post-Iftar (après maghrib) → label `"Post-Iftar 🌙"`
- `is_casablanca_friday_prayer()` → Dhuhr dynamique via `adhan`, bloque les mosquées

### Multi-jours
- `days=1–3` → génère N sous-itinéraires
- Chaque stop porte `day: int`
- `locked_poi_ids` max 12

### Transports réels
`estimate_leg_mobility()` résout le vrai nom de l'arrêt le plus proche depuis `transit_stops.json` (101 arrêts OSM) → ex. `"tram (Place Mohammed V → Avenue Hassan II) 7 DH"`

---

## 7. Frontend Features (`App.jsx`)

| Feature | Détail |
|---------|--------|
| Health polling | Toutes les 3s jusqu'à `status: ok` |
| Zone centroid snap | Carte recentrée automatiquement sur la zone/trail |
| URL deeplink | `?stops=id1,id2` → charge `lockedIds` |
| LocalStorage | Dernier itinéraire persisté |
| Sélecteur jours | 1–3 jours |
| Barre de raffinement | Texte libre + bouton "Ajuster" (re-POST avec `refinement_text`) |
| Swap stop (🔄) | Exclut le stop + re-génère (ne verrouille que les stops Day-1) |
| Audio TTS (🔊) | `window.speechSynthesis` lit `audio_story` |
| QR Share | `qrcode` lib → data URL + copie URL clipboard |
| Tab Events | Liste RSS live avec liens cliquables + source/date |
| Mode Halal | Checkbox → filtre alcool côté backend |
| Offline tiles | Service Worker `sw.js` cache OSM tiles (casafjib-tiles-v1) |
| Carte clic | Click sur carte → définit point de départ |

---

## 8. Données (`data/`)

### `casablanca_places.json`
- 4 946 POIs, format : `{id, name, category, lat, lon, zone, cost_mad, duration_min, tags[]}`
- Source : OSM Overpass + Overture Maps
- Categories : restaurant, museum, cafe, park, beach, mosque, monument, shopping, activity

### `poi_vectors.npy`
- Embeddings MiniLM-L6-v2 (384 dims) pour les 4 946 POIs
- Généré par `enrich_dataset.py`

### `transit_stops.json`
- 101 arrêts tram/train réels (OSM Casablanca)
- Format : `{name, lat, lon, type: "tram"|"train"}`
- Utilisé par `_nearest_transit()` pour calcul distance euclidienne

### `heritage_stories.json`
- 12 histoires curatées (FR) pour : Sacré-Cœur, Mosquée Hassan II, Cinéma Rialto, Villa des Arts, Musée Slaoui, Musée du Judaïsme, Parc de la Ligue Arabe, etc.
- Inclut `hours_note` (horaires) pour chaque lieu

### `trails.json`
- `art_deco_gauthier` : Circuit Art Déco quartier Gauthier
- `medina_hassan_ii` : Médina + Mosquée Hassan II
- `habous_heritage` : Quartier Habous & Mémoire Plurielle

### `local_tips.json`
- 9 tips par zone (Gauthier, Médina, Corniche, Habous, etc.)

---

## 9. LLM Client (`llm_client.py`)

Chaîne : **Gemini 1.5 Flash** → **Groq Llama-3** → **`_rule_extract()` déterministe**

`_rule_extract()` parse FR/AR/EN/Darija/Arabizi avec regex :
- Durée : "3 heures", "nhar", "ساعتين", etc.
- Budget : "150 dirhams", "bla flous", "gratuit"
- Transport : "tramway", "petit taxi", "a pied"
- Mode Halal : "halal", "sans alcool", "7lal"
- Zone : correspondance fuzzy avec 20+ zones Casablanca

`sanitize()` : strip injections prompt (`ignore previous`, `system:`, etc.)

**Guard out-of-scope** : si query ne contient aucun mot-clé Casablanca/tourisme → retourne `{"error": "out_of_scope"}`

---

## 10. Tests

### Lancer les tests
```bash
cd c:\Users\malda\OneDrive\Documents\Projects\PFE1
set DISABLE_WEATHER=1
set DISABLE_EVENTS_LIVE=1
set DISABLE_SEMANTIC_SEARCH=1
python -m pytest backend/tests/ -v
```
**Résultat attendu** : 30 passed, 0 failed, ~2–5s

### Lancer l'évaluation
```bash
set DISABLE_WEATHER=1
set DISABLE_EVENTS_LIVE=1
python eval/run_eval.py
```
**Résultat attendu** :
- `D_full_semantic` : 100% constraint satisfaction, 0.62 diversity, 77.6ms p50, 0 invented POIs

---

## 11. CI/CD (`.github/workflows/ci.yml`)

> Dépôt GitHub : le workflow actif est à la **racine du dépôt** (`.github/workflows/ci.yml`), car GitHub ignore les workflows placés dans un sous-dossier ; celui de ce dossier ne sert que si le projet est publié seul.

```yaml
# pip install → pytest → npm ci → npm run build
```
S'exécute sur chaque push/PR. Pas de déploiement automatisé configuré.

---

## 12. Bugs connus / Limites

| Problème | Statut |
|----------|--------|
| Certains POIs Day-2 sont des locations d'appartements (OSM data quality) | Non bloquant, données OSM brutes |
| `casaevents.ma` parfois retourne des titres vides | Filtrés dans `parse_rss_events()` |
| Institut Français RSS → SSL cert error sur Windows | Feed ignoré |
| Sans `GEMINI_API_KEY` ni `GROQ_API_KEY` → rule_fallback toujours | Fonctionnel mais moins précis |
| `enrich_dataset.py` SPARQL Wikidata → 403 occasionnel | Non bloquant (enrichissement optionnel) |
| MiniLM cold-start 15–25s (réseau) | Mitiger avec `DISABLE_SEMANTIC_SEARCH=1` en test |
| `sw.js` service worker nécessite `serviceWorker.register('/sw.js')` dans `index.html` | À vérifier |

---

## 13. Ce qui différencie Casa Fjib des apps concurrentes

1. **NLP multilingue local** : FR + AR + Darija + Arabizi + Arabizi-numérique (3→ث, 7→ح) sans API externe
2. **Contraintes contextuelles islamiques** : Ramadan (Iftar slots), Prière du vendredi (Dhuhr dynamique), Mode Halal
3. **Plan B météo intelligent** : Down-rank plages/parcs, up-rank musées/cafés en temps de pluie (Open-Meteo gratuit)
4. **Données 100% réelles** : 4 946 POIs OSM/Overture + 101 vrais arrêts tram/train (pas de données inventées)
5. **Audio stories patrimoniales** : 12 récits curatés avec TTS natif (window.speechSynthesis, 0 API)
6. **QR share one-tap** : URL deeplink `?stops=` + QR code généré côté client
7. **Offline tiles** : Service Worker cache OSM tiles pour zones visitées
8. **Multi-jours avec swap** : Remplacer un stop Day-1 sans perturber les autres jours
9. **Circuits thématiques curatés** : Art Déco Gauthier, Médina Hassan II, Habous Mémoire Plurielle
10. **Golden Hour scheduling** : Stops outdoor prioritisés ±30min autour du coucher du soleil

---

## 14. Points de reprise pour un agent IA

Si tu reprends ce projet, voici ce qui reste à faire / ce qu'on peut améliorer :

- [ ] Ajouter `MAX_STOPS = 8` pour les trips multi-jours (actuellement 6/jour, peut sembler creux)
- [ ] Vérifier que `sw.js` est bien `register()`-é dans `index.html`
- [ ] Tester avec de vrais `GEMINI_API_KEY` / `GROQ_API_KEY` (toujours en rule_fallback jusqu'ici)
- [ ] Améliorer le filtre OSM data quality (exclure POIs résidentiels des itinéraires)
- [ ] Ajouter un vrai filtre "opening_hours" (les données OSM ont les heures pour ~30% des POIs)
- [ ] Internationalisation frontend (actuellement tout en FR hardcodé)
- [ ] Déploiement : configurer un vrai hébergement (Render, Railway, Vercel pour le front)

**Ponytail mode actif** : toujours choisir le changement minimal correct. Ne pas over-engineer. Supprimer > ajouter.

---

## 15. Commandes utiles en un coup d'œil

```bash
# Tests
python -m pytest backend/tests/ -v

# Eval
python eval/run_eval.py

# Backend dev
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend dev
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173

# Build prod frontend
cd frontend && npm run build

# Docker tout-en-un
docker-compose up --build

# Regénérer embeddings (long ~10 min)
python enrich_dataset.py
```

---

*Généré automatiquement depuis la session de développement complète. Ce fichier reflète l'état exact du code au 30 novembre 2026.*
