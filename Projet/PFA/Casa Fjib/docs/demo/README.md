# Casa Fjib — product demo video

`casa-fjib-demo.mp4` is a 1 min 24 s, 1920×1080, 30 fps walkthrough of the app recorded with
Playwright (real backend + real frontend, real OSM tiles/route/weather data) and annotated with
burned-in French captions. No audio track; the narration is the caption bar at the bottom.

## Chapters

| Time | Scene | What is shown |
|------|-------|---------------|
| 0:00 | Title card | Casa Fjib — Votre guide intelligent de Casablanca |
| 0:07 | Home | Hero search, category tiles (restaurants, events, activities, museums), curated thematic trails and cultural agenda |
| 0:19 | Assistant | Ask “Que visiter à Casablanca en une journée ?” in natural language → grounded answer + sourced place cards (neighbourhood, estimated price, source) |
| 0:34 | Create an itinerary | Click **Créer un itinéraire** → browser asks for the current location → itinerary is generated automatically (no second submit) |
| 0:38 | Itinerary | Ordered stops with visit time, walking legs, budget feasibility bar, per-stop justification (verified neighbourhood, price, hours, weather tip) |
| 0:51 | Share | QR code + GPX export for offline use |
| 0:56 | Adjust & re-plan | Move the duration slider, switch transport to tramway, regenerate → itinerary is recalculated |
| 1:05 | Map | Numbered stop pins on the route, tapping a pin opens its detail popup |
| 1:17 | Outro | Back to home, trail cards + agenda, title card |

## How it was produced

1. `scripts/demo-recorder.mjs` drives Chrome (Playwright, 1920×1080, geolocation granted at
   Maarif) through the flow and overlays a caption bar, a custom cursor and title/outro cards
   in the page, then saves the recording as `demo.webm`.
2. The `.webm` (VP9) is transcoded to H.264/AAC-free MP4 with faststart so it plays everywhere
   (WhatsApp, PowerPoint, browsers):

```bash
ffmpeg -y -i demo-out/demo.webm \
  -vf "fps=30,scale=1920:1080:flags=lanczos,format=yuv420p" \
  -c:v libx264 -preset medium -crf 20 -profile:v high -level 4.1 \
  -movflags +faststart -an docs/demo/casa-fjib-demo.mp4
```

Backend env for recording: live OSRM + Open-Meteo enabled (`DISABLE_PUBLIC_OSRM=0`,
`DISABLE_WEATHER=0`), event RSS disabled (`DISABLE_EVENTS_LIVE=1`) for stable timing.
