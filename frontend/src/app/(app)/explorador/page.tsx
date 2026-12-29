"use client";

import { History, LocateFixed, Search } from "lucide-react";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useAuth } from "@/components/auth";
import { CompanyPanel } from "@/components/company/CompanyPanel";
import { ReportPanel } from "@/components/ReportPanel";
import { Alert, Badge, Button, cx, Empty, scoreTone, Spinner } from "@/components/ui";
import { api, type CompanySummary, type SearchOut } from "@/lib/api";
import { fmtDate, fmtKm, RUBROS, SIZES } from "@/lib/labels";

const MapView = dynamic(() => import("@/components/MapView"), { ssr: false, loading: () => <Spinner label="Cargando mapa…" /> });

const RADII = [0.25, 0.5, 1, 2, 5, 10, 20, 30, 50];
type Mode = "direccion" | "coordenadas" | "comuna" | "mapa";
const STATUS_TONE: Record<string, "brand" | "warn" | "danger" | "neutral"> = { ok: "brand", error: "danger", no_configurado: "neutral", sin_resultados: "warn" };

export default function Explorador() {
  const { can } = useAuth();
  const [mode, setMode] = useState<Mode>("direccion");
  const [form, setForm] = useState({ address: "", lat: "", lon: "", comuna: "", region: "", radius_km: 2 });
  const [regions, setRegions] = useState<{ name: string }[]>([]);
  const [center, setCenter] = useState<[number, number]>([-33.4489, -70.6693]);
  const [search, setSearch] = useState<SearchOut | null>(null);
  const [results, setResults] = useState<CompanySummary[]>([]);
  const [history, setHistory] = useState<SearchOut[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [filters, setFilters] = useState({ rubro: "", size: "", minScore: 0, contact: false, q: "", where: "", place: "" });
  const [visible, setVisible] = useState(200);
  useEffect(() => setVisible(200), [filters, search]);

  const loadHistory = useCallback(() => api.get<SearchOut[]>("/territory/searches?limit=15").then(setHistory).catch(() => {}), []);
  useEffect(() => {
    api.get<{ name: string }[]>("/territory/regions").then(setRegions).catch(() => {});
    loadHistory();
  }, [loadHistory]);

  async function run() {
    setErr(null);
    const body: Record<string, unknown> = { radius_km: form.radius_km };
    if (mode === "direccion") {
      if (form.address.trim().length < 3) return setErr("Ingresa una dirección");
      body.address = form.address;
    } else if (mode === "coordenadas" || mode === "mapa") {
      const lat = parseFloat(form.lat.replace(",", ".")), lon = parseFloat(form.lon.replace(",", "."));
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) return setErr(mode === "mapa" ? "Haz clic en el mapa para elegir el centro" : "Coordenadas no válidas");
      Object.assign(body, { lat, lon });
    } else {
      if (!form.comuna.trim()) return setErr("Ingresa una comuna");
      Object.assign(body, { comuna: form.comuna, region: form.region || undefined });
    }
    setBusy(true);
    try {
      const r = await api.post<SearchOut>("/territory/search", body);
      applySearch(r);
      loadHistory();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function applySearch(r: SearchOut) {
    setSearch(r);
    setResults(r.results || []);
    setCenter([r.lat, r.lon]);
    setForm((f) => ({ ...f, radius_km: r.radius_m / 1000 }));
    setSelected(null);
    setFilters((f) => ({ ...f, place: "" }));
  }

  async function openHistory(id: number) {
    setBusy(true);
    try {
      applySearch(await api.get<SearchOut>(`/territory/searches/${id}`));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const refreshResults = useCallback(async () => {
    setRefreshKey((k) => k + 1);
    if (search) {
      const r = await api.get<SearchOut>(`/territory/searches/${search.id}`);
      setResults(r.results || []);
    }
  }, [search]);

  const shown = useMemo(() => results.filter((c) =>
    (!filters.rubro || c.rubro === filters.rubro) && (!filters.size || c.size === filters.size) &&
    (!filters.minScore || (c.best_score ?? 0) >= filters.minScore) && (!filters.contact || c.has_contact) &&
    (!filters.where || (filters.where === "comuna") === (c.lat == null)) &&
    (!filters.place || (c.lat != null && `${c.lat.toFixed(5)},${c.lon!.toFixed(5)}` === filters.place)) &&
    (!filters.q || c.name.toLowerCase().includes(filters.q.toLowerCase()))), [results, filters]);

  const inRadius = useMemo(() => results.filter((c) => c.lat != null).length, [results]);

  const pick = (lat: number, lon: number) => {
    setMode("mapa");
    setForm((f) => ({ ...f, lat: lat.toFixed(6), lon: lon.toFixed(6) }));
    setCenter([lat, lon]);
  };

  return (
    <div className="grid grid-cols-1 lg:h-full lg:grid-cols-[320px_1fr] xl:grid-cols-[320px_1fr_340px]">
      {/* Panel izquierdo: búsqueda, filtros, resultados */}
      <aside className="flex min-h-0 flex-col border-r border-line bg-surface">
        <div className="space-y-3 border-b border-line p-4">
          <h1 className="text-[16px] font-semibold">Explorador territorial</h1>
          <div className="grid grid-cols-4 gap-1 rounded-lg bg-surface-2 p-1 text-[12px]" role="tablist" aria-label="Modo de búsqueda">
            {(["direccion", "coordenadas", "comuna", "mapa"] as Mode[]).map((m) => (
              <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
                className={cx("rounded-md py-1 capitalize", mode === m ? "bg-surface font-medium shadow-sm" : "text-ink-2")}>{m === "direccion" ? "Dirección" : m}</button>
            ))}
          </div>
          {mode === "direccion" && <input className="input" placeholder="Av. Libertador 1234, Talca" aria-label="Dirección" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} onKeyDown={(e) => e.key === "Enter" && run()} />}
          {(mode === "coordenadas" || mode === "mapa") && (
            <div className="grid grid-cols-2 gap-2">
              <input className="input" placeholder="Latitud" aria-label="Latitud" value={form.lat} readOnly={mode === "mapa"} onChange={(e) => setForm({ ...form, lat: e.target.value })} />
              <input className="input" placeholder="Longitud" aria-label="Longitud" value={form.lon} readOnly={mode === "mapa"} onChange={(e) => setForm({ ...form, lon: e.target.value })} />
              {mode === "mapa" && <p className="col-span-2 flex items-center gap-1 text-[11px] text-ink-3"><LocateFixed className="h-3 w-3" /> Haz clic en el mapa para fijar el centro.</p>}
            </div>
          )}
          {mode === "comuna" && (
            <div className="grid gap-2">
              <input className="input" placeholder="Comuna" aria-label="Comuna" value={form.comuna} onChange={(e) => setForm({ ...form, comuna: e.target.value })} />
              <select className="input" aria-label="Región" value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })}>
                <option value="">Región (opcional)</option>
                {regions.map((r) => <option key={r.name}>{r.name}</option>)}
              </select>
            </div>
          )}
          <div>
            <span className="label">Radio</span>
            <div className="flex flex-wrap gap-1">
              {RADII.map((r) => (
                <button key={r} onClick={() => setForm({ ...form, radius_km: r })}
                  className={cx("rounded-md border px-2 py-0.5 text-[12px]", form.radius_km === r ? "border-brand bg-brand-soft text-brand-ink" : "border-line text-ink-2 hover:bg-surface-2")}>
                  {r === 50 ? "30+ km" : r < 1 ? `${r * 1000} m` : `${r} km`}
                </button>
              ))}
            </div>
          </div>
          {can("territory.search")
            ? <Button variant="primary" className="w-full" loading={busy} onClick={run}><Search className="h-4 w-4" /> Buscar empresas</Button>
            : <Alert tone="warn">Su rol solo permite consultar búsquedas existentes.</Alert>}
          {err && <Alert tone="danger">{err}</Alert>}
        </div>

        {search && (
          <div className="space-y-2 border-b border-line p-3">
            <div className="text-[12px] text-ink-2"><b className="font-medium text-ink">{inRadius.toLocaleString("es-CL")}</b> empresas en el radio{results.length > inRadius && <> · {(results.length - inRadius).toLocaleString("es-CL")} de la comuna sin ubicación exacta</>} · {search.label}</div>
            <div className="flex flex-wrap gap-1">
              {search.sources_status.map((s) => (
                <Badge key={s.connector} tone={STATUS_TONE[s.status] || "neutral"}><span title={s.message}>{s.label}: {s.status === "ok" ? s.count : s.status.replace("_", " ")}</span></Badge>
              ))}
            </div>
            {search.sources_status.filter((s) => s.status === "error").map((s) => <p key={s.connector} className="text-[11px] text-danger-ink">{s.label}: {s.message}</p>)}
            {search.sources_status.filter((s) => s.status === "ok" && s.connector.startsWith("sii_")).map((s) => <p key={s.connector} className="text-[11px] text-ink-3">{s.label}: {s.message}.</p>)}
            {search.sources_status.filter((s) => s.status === "no_configurado" && s.connector === "sii_nomina").map((s) => <p key={s.connector} className="text-[11px] text-danger-ink">{s.message}</p>)}
            {filters.place && <button onClick={() => setFilters({ ...filters, place: "" })} className="rounded-md border border-brand bg-brand-soft px-2 py-0.5 text-[12px] text-brand-ink">Solo un punto del mapa ({shown.length}) · quitar filtro</button>}
            <div className="grid grid-cols-2 gap-1.5">
              <input className="input !h-7 col-span-2 text-[12px]" placeholder="Filtrar por nombre" aria-label="Filtrar por nombre" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
              <select className="input !h-7 text-[12px]" aria-label="Rubro" value={filters.rubro} onChange={(e) => setFilters({ ...filters, rubro: e.target.value })}>
                <option value="">Todos los rubros</option>{Object.entries(RUBROS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <select className="input !h-7 text-[12px]" aria-label="Tamaño" value={filters.size} onChange={(e) => setFilters({ ...filters, size: e.target.value })}>
                <option value="">Todo tamaño</option>{Object.entries(SIZES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <select className="input !h-7 text-[12px]" aria-label="Compatibilidad mínima" value={filters.minScore} onChange={(e) => setFilters({ ...filters, minScore: Number(e.target.value) })}>
                <option value={0}>Cualquier compatibilidad</option><option value={45}>Media o más (≥45)</option><option value={70}>Alta (≥70)</option>
              </select>
              <select className="input !h-7 text-[12px]" aria-label="Ubicación" value={filters.where} onChange={(e) => setFilters({ ...filters, where: e.target.value })}>
                <option value="">Toda ubicación</option><option value="radio">Solo en el radio</option><option value="comuna">Solo comuna (sin punto)</option>
              </select>
              <label className="flex items-center gap-1.5 text-[12px]"><input type="checkbox" checked={filters.contact} onChange={(e) => setFilters({ ...filters, contact: e.target.checked })} /> Con contacto</label>
            </div>
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto">
          {search ? (
            shown.length === 0 ? <div className="p-4"><Empty title="Sin resultados">Prueba otro radio o revisa el estado de las fuentes.</Empty></div> : (
              <ul className="divide-y divide-line">
                {shown.slice(0, visible).map((c) => (
                  <li key={c.id}>
                    <button onClick={() => setSelected(c.id)} className={cx("w-full px-4 py-2.5 text-left hover:bg-surface-2", selected === c.id && "bg-brand-soft/60")}>
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-[13px] font-medium leading-snug">{c.name}</span>
                        {c.best_score != null && <Badge tone={scoreTone(c.best_score)}>{c.best_score.toFixed(0)}%</Badge>}
                      </div>
                      <div className="mt-0.5 text-[11px] text-ink-3">{c.rubro_label} · {c.lat == null ? "ubicación aproximada (comuna)" : fmtKm(c.distance_m)}{c.lat != null && c.location_precision !== "exacta" ? " aprox." : ""}{c.is_new ? " · nueva" : ""}</div>
                    </button>
                  </li>
                ))}
                {shown.length > visible && (
                  <li className="p-3"><Button className="w-full" onClick={() => setVisible(visible + 300)}>Mostrar más ({(shown.length - visible).toLocaleString("es-CL")} restantes)</Button></li>
                )}
              </ul>
            )
          ) : (
            <div className="p-4">
              <h2 className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-wide text-ink-3"><History className="h-3.5 w-3.5" /> Búsquedas recientes</h2>
              {history.length === 0 ? <p className="text-[12px] text-ink-3">Aún no hay búsquedas.</p> : (
                <ul className="space-y-1">
                  {history.map((h) => (
                    <li key={h.id}><button onClick={() => openHistory(h.id)} className="w-full rounded-md px-2 py-1.5 text-left text-[12px] hover:bg-surface-2">
                      <span className="block truncate font-medium">{h.name || h.label}</span>
                      <span className="text-ink-3">{fmtDate(h.created_at)} · {h.radius_m / 1000} km · {h.results_count} empresas</span>
                    </button></li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      </aside>

      {/* Panel central: mapa + ficha */}
      <section className="flex min-h-[70vh] min-w-0 flex-col">
        <div className={cx("relative", selected ? "h-[42%] min-h-[240px]" : "flex-1")}>
          <MapView center={center} radius={form.radius_km * 1000} companies={shown} selectedId={selected} onSelect={setSelected} onSelectPlace={(place) => setFilters((f) => ({ ...f, place }))} onPick={pick} />
          {search && (
            <button onClick={() => { setSearch(null); setResults([]); setSelected(null); }} className="absolute right-3 top-3 z-[500] rounded-md border border-line bg-surface px-2 py-1 text-[12px] shadow">Nueva búsqueda</button>
          )}
        </div>
        {selected && (
          <div className="min-h-0 flex-1 border-t border-line bg-surface">
            <CompanyPanel id={selected} onClose={() => setSelected(null)} onUpdated={refreshResults} />
          </div>
        )}
      </section>

      {/* Panel derecho: informe */}
      <aside className="hidden min-h-0 border-l border-line bg-surface xl:block">
        <ReportPanel companyId={selected} refreshKey={refreshKey} />
      </aside>
    </div>
  );
}
