# Plan de Réalisation Complet — PFA n°32 (*CasaTrip*)
## Application de Navigation & Recommandation Touristique Intelligente à Casablanca
**Périmètre géographique :** Grand Casablanca (13 zones : Maarif, Gauthier, Racine, Anfa/Corniche, Ain Diab, Ancienne Médina, Habous, Californie, Sidi Maarouf, Aïn Sebaâ, Hay Hassani, Bouskoura, Casa Port/Centre)  
**Binôme :** **Boujrada Younes** (Front-end, Carte & Data) · **Maldani Mostafa** (Back-end & Agent IA)  
**Durée :** 10 semaines · **Budget d'infrastructure :** 0 DH (100 % Open Source / Offres gratuites) · **Dataset :** `casablanca_places.json` & `casablanca_places.csv` (4 946 POI réels vérifiés)  
**MVP obligatoire :** Carte interactive + génération d'itinéraires touristiques personnalisés et tracés sur mesure selon budget et préférences

> [!IMPORTANT]
> **Alignement total avec la Fiche de Suivi et le Cahier des Charges :** Ce plan consigne l'ensemble des spécifications validées : dataset multi-sources réel issu d'OpenStreetMap et d'Overture Maps (4 946 lieux sur 12 catégories), interface React + Leaflet, API FastAPI en Python 3.12, moteur de routage OSRM avec fallback Haversine, agent IA Gemini 2.5 Flash à outils déterministes et validation stricte Pydantic anti-hallucination.

---

## 1. Objectifs du MVP, Parcours Utilisateur & Indicateurs Clés (KPIs)

L'application **CasaTrip** génère en moins de 5 secondes un circuit touristique réaliste et personnalisé dans le **Grand Casablanca**, en combinant un dataset local réel nettoyé (`casablanca_places.json`), un agent IA à outils (`search_pois`, `build_route`) et le moteur de routage gratuit **OSRM**.

| Étape 1 : Carte & Filtres par quartier/catégorie | Étape 2 : Saisie des préférences & budget | Étape 3 : Itinéraire tracé & étapes ordonnées |
| :---: | :---: | :---: |
| ![Étape 1 : Carte & Filtres](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/01_carte_principale_1794779160034.jpg) | ![Étape 2 : Formulaire IA](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/02_formulaire_itineraire_1794779183144.jpg) | ![Étape 3 : Résultat Itinéraire](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/03_resultat_itineraire_1794779201712.jpg) |

| Vue Desktop (Écran scindé) : panneau latéral des étapes, justification IA, badges horaires et carte interactive OSRM |
| :---: |
| ![Vue Desktop](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/04_vue_desktop_1794779226497.jpg) |

| Indicateur de réussite (KPI) | Baseline (tri par distance) | Cible MVP CasaTrip (Agent IA + OSRM) | Méthode de vérification |
| :--- | :--- | :--- | :--- |
| **Respect des contraintes (durée, budget, thème)** | ~50 % (ignore le texte libre) | **≥ 85 %** sur les scénarios types | Protocole de test sur 15 requêtes types représentatives |
| **Taux d'hallucination (lieux inventés hors JSON)** | 0 % | **0 % (strict)** | Validation Pydantic systématique des `poi_id` dans `casablanca_places.json` |
| **Temps de génération & Coût d'infrastructure** | < 0,5 s \| 0 DH | **< 5 secondes \| 0 DH (100 % gratuit)** | Chronométrage API FastAPI + OSRM / Fallback Haversine |

---

## 2. Lieux Phares et Pôles Touristiques de Casablanca dans l'Application

Le dataset couvre les 13 quartiers clés du Grand Casablanca avec des visuels haute définition et des données géographiques vérifiées :

| Panorama — Mosquée Hassan-II & Océan Atlantique | Place Mohammed V (Architecture Art Déco & Wilaya) | Quartier des Habous (Nouvelle Médina & Artisanat) |
| :---: | :---: | :---: |
| ![Mosquée Hassan II](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/hero_casablanca_1794782218687.jpg) | ![Place Mohammed V](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/photos/place_mohammed5.jpg) | ![Habous](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/photos/habous.jpg) |

| Parc de la Ligue Arabe (Détente, Gauthier & Racine) | Morocco Mall & Littoral (Aïn Diab & Corniche) | Musée du Judaïsme Marocain (Oasis & Patrimoine) |
| :---: | :---: | :---: |
| ![Parc de la Ligue Arabe](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/photos/parc_ligue_arabe.jpg) | ![Morocco Mall](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/photos/morocco_mall.jpg) | ![Musée du Judaïsme](file:///C:/Users/malda/.gemini/antigravity/brain/2d66cbe6-ac97-409c-a0bc-0d83fbc06ae3/photos/musee_judaisme.jpg) |

| Quartier / Pôle | Thématiques majeures | Coordonnées repères | Répartition typique des POI |
| :--- | :--- | :--- | :--- |
| **Maarif** | Shopping, Cafés, Vie urbaine active | `33.5858, -7.6369` | 650 lieux (Restaurants, Boutiques, Cafés) |
| **Habous** | Nouvelle Médina, Pâtisseries traditionnelles, Mahkama | `33.5786, -7.6067` | 592 lieux (Artisanat, Librairies, Cafés) |
| **Aïn Sebaâ** | Parcs zoologiques, Littoral est, Industrie & Commerces | `33.6062, -7.5312` | 581 lieux (Parcs, Restauration, Commerces) |
| **Casa Port / Centre** | Ancienne gare, Port, Mosquée Hassan-II, Hôtels de standing | `33.5992, -7.6133` | 573 lieux (Hébergements, Monuments, Affaires) |
| **Gauthier** | Galeries d'art contemporain, Bistrots branchés, Parcs | `33.5880, -7.6276` | 517 lieux (Cafés, Restaurants, Galeries) |
| **Racine** | Gastronomie haut de gamme, Salons de thé, Boutiques de luxe | `33.5874, -7.6484` | 480 lieux (Haute gastronomie, Shopping) |
| **Hay Hassani** | Marchés locaux, Espaces de loisirs, Vie résidentielle | `33.5578, -7.6789` | 348 lieux (Cafés populaires, Fast-foods) |
| **Californie** | Résidences calmes, Clubs sportifs, Espaces verts | `33.5350, -7.6250` | 329 lieux (Sports, Cafés, Espaces verts) |
| **Aïn Diab** | Corniche atlantique, Plages privées, Vie nocturne, Hôtels | `33.5743, -7.6838` | 228 lieux (Plages, Nightclubs, Bars, Cafés) |
| **Anfa / Corniche** | Colline d'Anfa, Panoramas océaniques, Beach clubs | `33.5930, -7.6650` | 219 lieux (Littoral, Gastronomie, Parcs) |
| **Sidi Maarouf** | Technopark, Pôle d'affaires, Hôtels d'affaires | `33.5099, -7.6762` | 200 lieux (Hôtels, Restaurants, Cafés) |
| **Old Medina (Ancienne Médina)** | Ruelles historiques, Remparts, Bab El Marsa, Artisanat | `33.6015, -7.6185` | 156 lieux (Monuments historiques, Bazars) |
| **Bouskoura** | Forêt de Bouskoura, Golfs, Écotourisme périurbain | `33.4550, -7.6500` | 73 lieux (Nature, Loisirs, Restaurants plein air) |

---

## 3. Data Engineering : Pipeline Réel, Nettoyage & Métriques (`casablanca_places`)

Le dataset a été entièrement généré par le script Python automatisé `scripts/build_casablanca_dataset.py` à partir de sources publiques réelles :

```mermaid
flowchart TD
    OSM["OpenStreetMap (Overpass API)<br>2 337 éléments bruts"] --> CLEAN_OSM["Filtre coordonnées & 12 catégories<br>1 585 lieux OSM valides"]
    OV["Overture Maps (Places Theme)<br>28 263 lieux bruts"] --> CLEAN_OV["Filtre confiance >= 0.5 & mapping<br>3 717 lieux Overture valides"]
    CLEAN_OSM --> MERGE["Fusion & Déduplication Spatiale/Textuelle<br>(distance <= 150 m & similarité Levenshtein >= 0.82)"]
    CLEAN_OV --> MERGE
    MERGE --> DEDUP["356 doublons fusionnés<br>4 946 POI réels finaux"]
    DEDUP --> ZONE["Affectation aux 13 quartiers (plus proche centroïde)"]
    ZONE --> OUT_CSV["casablanca_places.csv<br>(UTF-8 avec BOM)"]
    ZONE --> OUT_JSON["casablanca_places.json<br>(Format applicatif)"]
    ZONE --> REP["cleaning_report.txt & README_DATASET.md"]
```

### Répartition des 4 946 Lieux par Catégorie Cible

| Catégorie normalisée | Nombre de POI | Part (%) | Exemple emblématique | Fourchette tarifaire estimée (MAD) |
| :--- | :--- | :--- | :--- | :--- |
| **restaurant** | 1 486 | 30.0 % | Le Vélodrome (Racine), Braise (Gauthier) | 80 – 350 DH (`estimated = True`) |
| **cafe** | 1 422 | 28.8 % | Café de France, Cafés de la Corniche | 15 – 45 DH (`estimated = True`) |
| **park** | 477 | 9.6 % | Parc de la Ligue Arabe, Forêt de Bouskoura | Gratuit |
| **accommodation** | 362 | 7.3 % | Radisson Blu Gauthier, Citadines Almaz | 400 – 1 800 DH (`estimated = True`) |
| **bar** | 312 | 6.3 % | Bars lounge de Gauthier et Racine | 60 – 200 DH (`estimated = True`) |
| **fast_food** | 292 | 5.9 % | Burger King Maarif, Tex Mex Racine | 35 – 80 DH (`estimated = True`) |
| **attraction** | 248 | 5.0 % | Mahkama du Pacha (Habous), Phare d'El Hank | Gratuit – 60 DH (`estimated = True`) |
| **shopping** | 105 | 2.1 % | Morocco Mall, Marina Shopping Center | Entrée libre |
| **entertainment** | 94 | 1.9 % | Le Studio des Arts Vivants (Aïn Diab), Megarama | 50 – 120 DH (`estimated = True`) |
| **museum** | 63 | 1.3 % | L'Atelier 21, Musée du Judaïsme Marocain | 20 – 70 DH (`estimated = True`) |
| **beach** | 49 | 1.0 % | Plage Lalla Meryem, Plage Aïn Diab | Gratuit (accès public) |
| **nightclub** | 36 | 0.7 % | Établissements nocturnes de la Corniche | 100 – 300 DH (`estimated = True`) |

> [!NOTE]
> **Transparence sur les prix :** Les données d'OpenStreetMap et d'Overture Maps ne comportant pas de tarif réel, des plages de prix représentatives ont été associées par catégorie et explicitement annotées `price_is_estimated = True`. Aucun prix mesuré n'a été inventé.

---

## 4. Architecture Technique & APIs 100 % Gratuites

| Couche | Technologie / API retenue | Sécurité & Plan de secours (Fallback) |
| :--- | :--- | :--- |
| **Front-end & Carte** | React 18 + Vite + Tailwind CSS + Leaflet (OpenStreetMap) | Tuiles CARTO Voyager / OSM gratuites sans clé bancaire |
| **Back-end API** | Python 3.12 + FastAPI + schémas Pydantic | Validation stricte des `poi_id` et respect durée/budget |
| **Agent IA (LLM)** | Gemini 2.5 Flash API (outils : `search_pois`, `build_route`) | Bascule sur Groq API (Llama-3.3-70B) si quota atteint |
| **Routage & Tracé** | API publique OSRM + algorithme du plus proche voisin | Fallback automatique : distance Haversine × 1,3 |
| **Dataset (Casablanca)** | `casablanca_places.json` (4 946 POI réels : OSM + Overture) | Accès lecture seule, quota max 1 restaurant par circuit |

```mermaid
flowchart LR
    U["Touriste (Mobile / Desktop)"] --> F["Front-end React + Leaflet"]
    F -->|"POST /api/itinerary (zone, query, duration, budget)"| B["Back-end FastAPI"]
    B --> A["Agent IA (Gemini Flash)"]
    A -->|"Outil 1 : search_pois(zone, category, budget)"| DB[("casablanca_places.json<br>(4 946 POI)")]
    A -->|"Outil 2 : build_route(poi_ids, mode)"| R["Service de Routage"]
    R --> O1["OSRM Public API (piéton / voiture)"]
    R -.->|"Fallback si timeout > 3s"| H["Distance Haversine x 1.3"]
    B --> V["Validateur Pydantic (IDs existants + Durée <= max)"]
    V --> F
```

---

## 5. Fonctionnement de l'Agent IA, Garde-fous & Protocole d'Évaluation

| Composant / Règle | Implémentation concrète dans le back-end Python |
| :--- | :--- |
| **Outil 1 : `search_pois()`** | Filtre `casablanca_places.json` par quartier (`zone`), catégorie normalisée, budget estimé et rayon géographique autour du point de départ. |
| **Outil 2 : `build_route()`** | Trie les étapes par algorithme du plus proche voisin et récupère la polyligne OSRM (mode `foot` pour les quartiers piétons comme Habous/Médina, ou `driving`). |
| **Garde-fous anti-hallucination** | Tout identifiant de lieu non présent dans `casablanca_places.json` est rejeté ; max 3 appels d'outils ; timeout de 10 s ; refus des requêtes non touristiques. |
| **Évaluation (15 scénarios)** | 15 requêtes types couvrant tous les profils de visiteurs (étudiant petit budget, famille, passionné d'architecture Art déco, circuit balnéaire express). |

### Structure du Dépôt Git
```text
pfa-casatrip/
├── backend/                 # main.py (FastAPI), agent.py (Gemini), tools.py, schemas.py
├── frontend/                # src/App.jsx, MapView.jsx (Leaflet + OSRM), FilterPanel.jsx, ItineraryCard.jsx
├── data/                    # casablanca_places.csv (BOM), casablanca_places.json (4 946 POI)
├── scripts/                 # build_casablanca_dataset.py (pipeline reproductible OSM + Overture)
├── cleaning_report.txt      # Rapport chiffré des étapes de nettoyage et déduplication
├── README_DATASET.md        # Documentation des sources, licences (ODbL, CDLA-Permissive) et méthodes
├── tests/                   # test_scenarios.py (15 scénarios d'évaluation automatisés)
└── assets/                  # Photos HD Casablanca & maquettes UI (mobile + desktop)
```

---

## 6. Planning sur 10 Semaines & Scénario de Démonstration Live

| Semaine | Boujrada Younes (Front-end, Carte & Data) | Maldani Mostafa (Back-end & Agent IA) | Livrable |
| :--- | :--- | :--- | :--- |
| **S1-S2** | Pipeline Data Engineering (`build_casablanca_dataset.py`), extraction OSM + Overture, 4 946 POI dédupliqués + maquettes UI CasaTrip | Architecture API FastAPI, structure des schémas Pydantic et formalisation du prompt Agent IA | **Jalon 1 (Cadrage & Données)** ✅ |
| **S3-S4** | Intégration Leaflet, clusters de marqueurs pour 4 946 POI, filtres par quartier (13 zones) et par catégorie | Endpoints `/api/places`, `/api/itinerary` et intégration du routage OSRM avec fallback Haversine | Carte interactive + Routage |
| **S5-S6** | Formulaire utilisateur (zone, budget, durée, texte libre), affichage du circuit généré et badges horaires | Intégration de l'Agent Gemini Flash (`agent.py`), invocation des outils déterministes et validation stricte | **Jalon 2 (MVP Fonctionnel)** |
| **S7-S8** | Vue Desktop scindée (carte + résumé du circuit) + design responsive mobile + filtres avancés | Banc de test automatisé sur 15 scénarios réels (`pytest`), calcul des KPIs et gestion des requêtes limites | Résultats & Robustesse |
| **S9-S10** | Polissage UX/UI, fluidité cartographique, guide utilisateur et préparation du support de présentation | Documentation technique, tests de charge légers, optimisation de la latence et répétition de la soutenance | **Soutenance PFA** |

### Scénario de Démonstration Live (Jalon 2 & Soutenance — 3 minutes)
1. **Exploration Cartographique (30 s) :** Affichage de la carte interactive de Casablanca avec ses 4 946 POI regroupés par clusters et filtrage instantané par catégorie (ex. *Monuments*, *Parcs*, *Cafés*) ou par quartier (ex. *Gauthier*, *Habous*).
2. **Génération d'Itinéraire IA (1 min 30 s) :** Saisie d'une demande réelle : *« Après-midi de 3 heures au départ de la Place Mohammed V, axé architecture et culture, avec une pause café, budget 100 DH »*. L'Agent IA répond en `< 4 secondes`, sélectionne 3 étapes du dataset (`Place Mohammed V`, `Parc de la Ligue Arabe`, `Café historique`) et trace le trajet piéton via OSRM.
3. **Preuve de Résilience & Garde-fous (1 min) :** Saisie d'une demande irréaliste (*« 8 musées en 30 minutes »*) pour illustrer le refus argumenté de l'agent, coupure réseau simulée pour afficher le fonctionnement instantané du fallback Haversine, et présentation des métriques d'évaluation (0 % d'hallucination).
