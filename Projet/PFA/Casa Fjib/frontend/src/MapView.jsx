import { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { COARSE_ACCURACY_M } from './geolocation';
import { i18n } from './i18n';

const CAT_COLORS = {
  museum: '#7c3aed',
  attraction: '#0284c7',
  park: '#16a34a',
  beach: '#06b6d4',
  restaurant: '#dc2626',
  cafe: '#d97706',
  fast_food: '#ea580c',
  shopping: '#db2777',
  entertainment: '#4f46e5',
  bar: '#9333ea',
  nightclub: '#312e81',
  accommodation: '#64748b',
};

const center = {lat:33.5883, lon:-7.6114};
const empty = [];
// Never draw an absurdly large uncertainty circle (a 5000 km fix would zoom out to the world).
const MAX_ACCURACY_RADIUS_M = 100000;
export const hasPin = p => Number.isFinite(p.lat) && Number.isFinite(p.lon) && Math.abs(p.lat)<=90 && Math.abs(p.lon)<=180;

export default function MapView({ language='fr', origin=center, originAccuracy=null, onOriginPick, selected, onPlacePick, pois=empty, itinerary,
  results, activeId, onResultPick }) {
  const pins = useRef(new Map());
  const onPin = useRef(onResultPick);
  onPin.current = onResultPick;
  const mapEl = useRef(null);
  const mapRef = useRef(null);
  const layerPois = useRef(null);
  const layerRoute = useRef(null);
  const originMarker = useRef(null);
  const accuracyCircle = useRef(null);

  const pickOrigin = useRef(onOriginPick);
  pickOrigin.current = onOriginPick;
  const pickPlace = useRef(onPlacePick);
  pickPlace.current = onPlacePick;

  useEffect(() => {
    if (mapRef.current) return;
    const map = L.map(mapEl.current).setView([origin.lat, origin.lon], 13);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    layerPois.current = L.layerGroup().addTo(map);
    layerRoute.current = L.layerGroup().addTo(map);

    map.on('click', (e) => {
      pickOrigin.current?.({ lat: Number(e.latlng.lat.toFixed(6)), lon: Number(e.latlng.lng.toFixed(6)) });
    });

    const resize = new ResizeObserver(() => map.invalidateSize());
    resize.observe(mapEl.current);
    mapRef.current = map;
    return () => {
      resize.disconnect();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!mapRef.current) return;
    accuracyCircle.current?.remove();
    accuracyCircle.current = null;
    originMarker.current?.remove();
    originMarker.current = null;
    if (results) return;

    const map = mapRef.current;
    const reported = Number(originAccuracy);
    const accuracy = Number.isFinite(reported) && reported > 0 ? Math.min(reported, MAX_ACCURACY_RADIUS_M) : null;
    if (accuracy) {
      // Show the uncertainty radius: a 5 km circle reads as "somewhere in this area",
      // unlike a single dot that looks like an exact position.
      accuracyCircle.current = L.circle([origin.lat, origin.lon], {
        radius: accuracy,
        color: '#2563eb',
        weight: 1,
        opacity: 0.7,
        dashArray: '6, 6',
        fillColor: '#3b82f6',
        fillOpacity: 0.08,
        interactive: false,
      }).addTo(map);
    }

    originMarker.current = L.circleMarker([origin.lat, origin.lon], {
      radius: 8,
      color: '#0f3460',
      fillColor: '#3b82f6',
      fillOpacity: 0.9,
      weight: 3,
    })
      .bindPopup(accuracy && accuracy > COARSE_ACCURACY_M
        ? i18n(language, 'map_origin_approx', 'Point de départ approximatif (cliquez sur la carte pour le déplacer)')
        : i18n(language, 'map_origin', 'Point de départ (cliquez sur la carte pour déplacer)'))
      .addTo(map);

    // Follow the start point (e.g. after geolocation) so it is not off-screen.
    // For a coarse network fix, frame the whole uncertainty circle so the user sees it.
    if (accuracy && accuracy > COARSE_ACCURACY_M && accuracyCircle.current) {
      map.fitBounds(accuracyCircle.current.getBounds(), { padding: [24, 24], maxZoom: 14 });
    } else {
      map.setView([origin.lat, origin.lon], Math.max(map.getZoom(), 14));
    }
  }, [origin, originAccuracy, results, language]);

  useEffect(() => {
    if (!layerPois.current) return;
    layerPois.current.clearLayers();
    if (selected) {
      const title = document.createElement('strong');
      title.textContent = selected.name;
      L.marker([selected.lat, selected.lon]).addTo(layerPois.current).bindPopup(title).openPopup();
      if (!itinerary?.stops?.length) {
        mapRef.current.setView([selected.lat, selected.lon], 16);
      }
      return;
    }
    // Render up to 350 POIs at once for snappy mobile performance
    pois.slice(0, 350).forEach((p) => {
      const color = CAT_COLORS[p.category] || '#475569';
      L.circleMarker([p.lat, p.lon], {
        bubblingMouseEvents: false,
        radius: 5,
        color: '#ffffff',
        fillColor: color,
        fillOpacity: 0.85,
        weight: 1,
      })
        .on('click', () => pickPlace.current(p))
        .addTo(layerPois.current);
    });
    if (pois.length) {
      const bounds = L.latLngBounds(pois.slice(0,350).map(p => [p.lat,p.lon]));
      mapRef.current.fitBounds(bounds, {padding:[30,30], maxZoom:16});
    }
  }, [pois, selected]);

  useEffect(() => {
    if (!layerRoute.current || !mapRef.current) return;
    layerRoute.current.clearLayers();
    if (!itinerary?.stops?.length) return;

    const coords = itinerary.polyline_coords?.length
      ? itinerary.polyline_coords
      : itinerary.stops.map((s) => [s.lat, s.lon]);

    const line = L.polyline(coords, {
      color: '#0f3460',
      weight: 4,
      opacity: 0.85,
      dashArray: '8, 6',
    }).addTo(layerRoute.current);

    itinerary.stops.forEach((s, i) => {
      const icon = L.divIcon({
        className: 'stop-pin',
        html: `<div class="stop-pin-badge">${i + 1}</div>`,
        iconSize: [26, 26],
        iconAnchor: [13, 13],
      });
      const description = document.createElement('span');
      description.textContent = `${i + 1}. ${s.name} · ${s.visit_min} ${i18n(language, 'minutes_abbr', 'min')} · ${s.zone}`;
      L.marker([s.lat, s.lon], { icon })
        .bindPopup(description)
        .addTo(layerRoute.current);
    });

    mapRef.current.fitBounds(line.getBounds(), { padding: [40, 40] });
  }, [itinerary, pois, selected, language]);

  useEffect(() => {
    if (!results || !mapRef.current) return;
    const layer = L.layerGroup().addTo(mapRef.current);
    const indexed = new Map();
    results.forEach((card,i) => {
      if (!hasPin(card)) return;
      const icon = L.divIcon({className:'result-pin',html:`<b>${i+1}</b>`,iconSize:[32,32],iconAnchor:[16,16]});
      const preview = document.createElement('div');
      preview.textContent = card.name + ' · ' + card.location;
      const marker = L.marker([card.lat,card.lon],{icon,title:card.name}).addTo(layer)
        .bindPopup(preview).on('click',()=>onPin.current?.(card.id));
      indexed.set(card.id,marker);
    });
    pins.current = indexed;
    const coords = [...indexed.values()].map(marker=>marker.getLatLng());
    if (coords.length) mapRef.current.fitBounds(L.latLngBounds(coords),{padding:[38,38],maxZoom:15,animate:false});
    return () => layer.remove();
  },[results]);

  useEffect(() => {
    const marker = pins.current.get(activeId);
    for (const [id,pin] of pins.current) pin.getElement()?.classList.toggle('current',id===activeId);
    if (marker) {
      mapRef.current.setView(marker.getLatLng(),16,{animate:false});
      marker.openPopup();
    }
  },[activeId,results]);

  return <div ref={mapEl} className="map-container" />;
}
