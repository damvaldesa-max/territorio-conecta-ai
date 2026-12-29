"use client";

import "leaflet/dist/leaflet.css";
import { useEffect, useMemo } from "react";
import { Circle, CircleMarker, MapContainer, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import type { CompanySummary } from "@/lib/api";

function colorFor(c: CompanySummary) {
  if (c.best_score == null) return "#7c8a83";
  return c.best_score >= 70 ? "#1f6f50" : c.best_score >= 45 ? "#c2861b" : "#9aa6a0";
}

function ClickHandler({ onPick }: { onPick?: (lat: number, lon: number) => void }) {
  useMapEvents({ click: (e) => onPick?.(e.latlng.lat, e.latlng.lng) });
  return null;
}

function Recenter({ center, radius }: { center: [number, number] | null; radius: number }) {
  const map = useMap();
  useEffect(() => {
    if (!center) return;
    const zoom = radius <= 250 ? 17 : radius <= 500 ? 16 : radius <= 1000 ? 15 : radius <= 2000 ? 14 : radius <= 5000 ? 13 : radius <= 10000 ? 12 : radius <= 20000 ? 11 : 10;
    map.setView(center, zoom);
  }, [center, radius, map]);
  return null;
}

function FollowSelected({ target }: { target: CompanySummary | undefined }) {
  const map = useMap();
  const lat = target?.lat, lon = target?.lon;
  useEffect(() => {
    if (lat == null || lon == null) return;
    // La ficha reduce la altura del mapa: recalcular el tamaño antes de centrar
    const t = setTimeout(() => { map.invalidateSize(); map.panTo([lat, lon]); }, 60);
    return () => clearTimeout(t);
  }, [lat, lon, map]);
  return null;
}

export default function MapView({
  center, radius, companies, selectedId, onSelect, onSelectPlace, onPick,
}: {
  center: [number, number] | null; radius: number; companies: CompanySummary[]; selectedId: number | null;
  onSelect: (id: number) => void; onSelectPlace?: (key: string) => void; onPick?: (lat: number, lon: number) => void;
}) {
  // Muchas empresas comparten edificio: un solo punto por dirección, con su cantidad
  const places = useMemo(() => {
    const m = new Map<string, CompanySummary[]>();
    for (const c of companies) {
      if (c.lat == null || c.lon == null) continue;
      const k = `${c.lat.toFixed(5)},${c.lon.toFixed(5)}`;
      const g = m.get(k);
      if (g) g.push(c); else m.set(k, [c]);
    }
    return [...m.entries()];
  }, [companies]);
  return (
    <MapContainer preferCanvas center={center || [-33.4489, -70.6693]} zoom={center ? 13 : 5} className="h-full w-full" scrollWheelZoom>
      <TileLayer attribution='&copy; colaboradores de <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <ClickHandler onPick={onPick} />
      <Recenter center={center} radius={radius} />
      <FollowSelected target={companies.find((c) => c.id === selectedId)} />
      {center && (
        <>
          <Circle center={center} radius={radius} pathOptions={{ color: "#1f6f50", weight: 1.5, dashArray: "5 4", fillOpacity: 0.06 }} />
          <CircleMarker center={center} radius={5} pathOptions={{ color: "#0f3b2c", fillColor: "#0f3b2c", fillOpacity: 1 }} />
        </>
      )}
      {places.map(([key, group]) => {
        const sel = group.some((c) => c.id === selectedId);
        const c = group.find((x) => x.id === selectedId) || group.reduce((a, b) => ((b.best_score ?? -1) > (a.best_score ?? -1) ? b : a));
        return (
          <CircleMarker key={key} center={[c.lat!, c.lon!]} bubblingMouseEvents={false}
            radius={(sel ? 9 : 5) + Math.min(5, Math.log2(group.length))}
            eventHandlers={{ click: () => (group.length > 1 && onSelectPlace ? onSelectPlace(key) : onSelect(c.id)) }}
            pathOptions={{ color: sel ? "#0f3b2c" : "#ffffff", weight: sel ? 3 : 1.5, fillColor: colorFor(c), fillOpacity: 0.95 }}>
            <Tooltip direction="top" offset={[0, -6]}>
              {group.length > 1 ? <><strong>{group.length} empresas en este punto</strong><br />Clic para listarlas</>
                : <><strong>{c.name}</strong><br />{c.rubro_label}{c.best_score != null ? ` · ${c.best_score}%` : ""}</>}
            </Tooltip>
          </CircleMarker>
        );
      })}
    </MapContainer>
  );
}
