# Casablanca Places Dataset — CasaTrip

A cleaned, merged, real-world dataset of places in Greater Casablanca, Morocco, built for the **CasaTrip** tourism application.

## Bounding Box
- South: 33.45
- West: -7.75
- North: 33.68
- East: -7.45

## Deliverables
- `casablanca_places.csv`: UTF-8 with BOM, tabular dataset.
- `casablanca_places.json`: Complete JSON dataset.
- `scripts/build_casablanca_dataset.py`: Reproducible Python data pipeline script.
- `cleaning_report.txt`: Record counts at each cleaning and merging step.

## Sources & Licenses
1. **OpenStreetMap (OSM)**:
   - Extracted via Overpass API with `out center tags;`.
   - License: **Open Data Commons Open Database License (ODbL)**.
   - © OpenStreetMap contributors.
2. **Overture Maps Foundation (Places Theme)**:
   - Extracted via `overturemaps` CLI with bounding box filter and confidence $\ge 0.5$.
   - License: **Community Data License Agreement – Permissive (CDLA-Permissive v2.0)**.
   - Attribution: Overture Maps Foundation contributors.

## 12 Target Categories
`restaurant`, `cafe`, `fast_food`, `bar`, `nightclub`, `museum`, `attraction`, `accommodation`, `park`, `beach`, `shopping`, `entertainment`.

## Deduplication Method
Places across and within sources are merged when:
1. They share the same target category.
2. Distance $\le 150$ meters (Haversine formula).
3. Name similarity $\ge 0.82$ (accent-stripped, lowercased, common place stopwords removed, Levenshtein/difflib ratio).

## Price Ranges
Real prices are not published by OSM or Overture Maps. Estimated MAD price ranges are provided as category placeholders, flagged with `price_is_estimated = True`. They are estimations and should not be presented as measured data.

## 13 Neighbourhood Zones
Places are assigned to the nearest neighbourhood centroid:
Maarif, Gauthier, Racine, Anfa/Corniche, Ain Diab, Old Medina, Habous, Californie, Sidi Maarouf, Ain Sebaa, Hay Hassani, Bouskoura, Casa Port/Centre.

## Summary of Dataset
- Total unique places: **4946**
- OSM elements processed: **2337**
- Overture places processed: **28263**
- Duplicate pairs merged: **356**
