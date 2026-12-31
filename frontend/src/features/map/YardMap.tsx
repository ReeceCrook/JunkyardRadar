import 'leaflet/dist/leaflet.css';

import L from 'leaflet';
import { useEffect, useRef } from 'react';

import type { YardWithMatches } from '@/api/yards';
import { countOf } from '@/features/matches/format';

/*
 * Leaflet is used directly: it owns the DOM inside one div, and effects keep it in step with
 * props. Everything the map shows is also in the yard list beside it, for anyone who can't
 * use a map.
 *
 * OpenStreetMap's public tiles are free and need no key, but come with no uptime promise and
 * aren't meant for busy commercial sites, so the tile source can be swapped by env var:
 * https://operations.osmfoundation.org/policies/tiles/
 */
const env = import.meta.env as Record<string, string | undefined>;
const TILE_URL = env.VITE_TILE_URL ?? 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const TILE_ATTRIBUTION =
  env.VITE_TILE_ATTRIBUTION ??
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

const METERS_PER_MILE = 1609.344;

export interface YardMapProps {
  home: { lat: number; lng: number };
  radiusMiles: number;
  yards: YardWithMatches[];
  selectedId: number | null;
  onSelect: (yardId: number) => void;
}

export default function YardMap({ home, radiusMiles, yards, selectedId, onSelect }: YardMapProps) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const markers = useRef(new Map<number, L.Marker>());
  const { lat, lng } = home;

  useEffect(() => {
    if (!container.current) return;
    const m = L.map(container.current, { scrollWheelZoom: false });
    L.tileLayer(TILE_URL, { attribution: TILE_ATTRIBUTION, maxZoom: 19 }).addTo(m);
    map.current = m;
    return () => {
      m.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const center = L.latLng(lat, lng);
    const radiusM = radiusMiles * METERS_PER_MILE;
    m.fitBounds(center.toBounds(radiusM * 2));
    const layers = L.layerGroup([
      L.circle(center, {
        radius: radiusM,
        color: '#b45309',
        weight: 1,
        fillOpacity: 0.05,
        interactive: false,
      }),
      L.circleMarker(center, {
        radius: 6,
        color: '#fff',
        weight: 2,
        fillColor: '#1c1917',
        fillOpacity: 1,
        interactive: false,
      }),
    ]).addTo(m);
    return () => {
      layers.remove();
    };
  }, [lat, lng, radiusMiles]);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const added = new Map(yards.map((yard) => [yard.id, L.marker(yard, { icon: yardIcon(yard) })]));
    for (const yard of yards) {
      const marker = added.get(yard.id)?.addTo(m);
      const element = marker?.getElement();
      if (!marker || !element) continue;
      element.title = yard.name;
      element.setAttribute('aria-label', `${yard.name}, ${matchesText(yard)}`);
      marker.on('click', () => {
        onSelect(yard.id);
      });
      // Leaflet makes markers focusable buttons but only answers the mouse.
      element.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        onSelect(yard.id);
      });
    }
    markers.current = added;
    return () => {
      for (const marker of added.values()) marker.remove();
    };
  }, [yards, onSelect]);

  // Restyle rather than rebuild, or selecting a marker by keyboard would drop its focus.
  useEffect(() => {
    for (const yard of yards) {
      const marker = markers.current.get(yard.id);
      const selected = yard.id === selectedId;
      marker?.setZIndexOffset(selected ? 1000 : yard.matchCount > 0 ? 500 : 0);
      marker?.getElement()?.setAttribute('aria-pressed', String(selected));
    }
  }, [yards, selectedId]);

  return (
    <div
      ref={container}
      // isolate: Leaflet's z-indexes go up to 1000 and would sit on top of the page.
      className="isolate h-96 rounded-lg border border-stone-300 md:h-[32rem]"
      role="region"
      aria-label="Map of yards"
    />
  );
}

function matchesText(yard: YardWithMatches): string {
  return countOf(yard.matchCount, 'matching car');
}

function yardIcon(yard: YardWithMatches): L.DivIcon {
  const pin = document.createElement('span');
  pin.textContent = String(yard.matchCount);
  pin.className = [
    'flex h-8 w-8 items-center justify-center rounded-full border-2 border-white text-xs font-bold shadow',
    'group-aria-pressed:border-stone-900 group-aria-pressed:ring-2 group-aria-pressed:ring-stone-900',
    yard.matchCount > 0 ? 'bg-amber-600 text-white' : 'bg-white text-stone-700',
  ].join(' ');
  return L.divIcon({ html: pin, className: 'group', iconSize: [32, 32] });
}
