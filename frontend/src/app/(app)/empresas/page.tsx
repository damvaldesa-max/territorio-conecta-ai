"use client";

import { Plus, Upload } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/auth";
import { Alert, Badge, Button, Card, Empty, PageHeader, scoreTone, Spinner } from "@/components/ui";
import { api, qs, type CompanyDetail, type CompanySummary } from "@/lib/api";
import { LINKAGE, RUBROS, SIZES, VERIFICATION } from "@/lib/labels";

function NewCompany({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ name: "", rut: "", address: "", comuna: "", region: "", phone: "", email: "", website: "", rubro: "otros", source_note: "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    setErr(null);
    try {
      let geo: { lat?: number; lon?: number } = {};
      if (f.address && f.comuna) {
        try {
          const g = await api.get<{ lat: number; lon: number }[]>(`/territory/geocode${qs({ q: `${f.address}, ${f.comuna}` })}`);
          if (g.length) geo = { lat: g[0].lat, lon: g[0].lon };
        } catch { /* geocodificación opcional */ }
      }
      const body = Object.fromEntries(Object.entries({ ...f, ...geo }).filter(([, v]) => v !== ""));
      await api.post<CompanyDetail>("/companies", body);
      onDone();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const inp = (k: keyof typeof f, label: string, ph = "") => (
    <label><span className="label">{label}</span><input className="input" placeholder={ph} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>
  );
  return (
    <Card title="Registrar empresa manualmente" className="mb-4">
      <div className="grid gap-3 sm:grid-cols-3">
        {inp("name", "Nombre *")}{inp("rut", "RUT", "76.123.456-7")}
        <label><span className="label">Rubro</span><select className="input" value={f.rubro} onChange={(e) => setF({ ...f, rubro: e.target.value })}>{Object.entries(RUBROS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {inp("address", "Dirección")}{inp("comuna", "Comuna")}{inp("region", "Región")}
        {inp("phone", "Teléfono")}{inp("email", "Correo")}{inp("website", "Sitio web")}
        <label className="sm:col-span-3"><span className="label">Fuente / respaldo de la información *</span><input className="input" placeholder="Reunión con gerencia 10-03-2026; tarjeta de presentación" value={f.source_note} onChange={(e) => setF({ ...f, source_note: e.target.value })} /></label>
      </div>
      {err && <div className="mt-3"><Alert tone="danger">{err}</Alert></div>}
      <div className="mt-3"><Button variant="primary" loading={busy} disabled={f.name.trim().length < 2 || !f.source_note.trim()} onClick={save}>Guardar</Button></div>
    </Card>
  );
}

function ImportSii({ onDone }: { onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [comunas, setComunas] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<{ tone: "brand" | "danger"; text: string } | null>(null);
  async function go() {
    if (!file) return;
    setBusy(true);
    setRes(null);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await api.post<{ filas_leidas: number; coincidencias_exactas: number; coincidencias_aproximadas: number; actualizadas: unknown[] }>(`/companies/import-sii${qs({ comunas })}`, fd);
      setRes({ tone: "brand", text: `Filas leídas: ${r.filas_leidas} · coincidencias exactas: ${r.coincidencias_exactas} · aproximadas: ${r.coincidencias_aproximadas} · empresas actualizadas: ${r.actualizadas.length}` });
      onDone();
    } catch (e) {
      setRes({ tone: "danger", text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card title="Importar nómina de personas jurídicas (SII)" className="mb-4">
      <p className="mb-3 text-[12px] text-ink-2">Descarga la nómina oficial desde sii.cl (archivo .txt) y súbela aquí. Es opcional: el explorador ya trae estas empresas desde el mapa local. Sirve para completar empresas existentes (RUT, razón social, actividad y tramo de ventas → tamaño) con un archivo más reciente.</p>
      <div className="flex flex-wrap items-end gap-2">
        <input type="file" accept=".txt,.csv" aria-label="Archivo de nómina" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-[12px]" />
        <label><span className="label">Comunas (opcional, separadas por coma)</span><input className="input !w-64" value={comunas} onChange={(e) => setComunas(e.target.value)} /></label>
        <Button variant="primary" loading={busy} disabled={!file} onClick={go}>Importar</Button>
      </div>
      {res && <div className="mt-3"><Alert tone={res.tone}>{res.text}</Alert></div>}
    </Card>
  );
}

export default function Empresas() {
  const { can } = useAuth();
  const [f, setF] = useState({ q: "", rubro: "", size: "", linkage_status: "", verification_status: "", comuna: "", has_contact: "", min_score: "" });
  const [data, setData] = useState<{ total: number; items: CompanySummary[] } | null>(null);
  const [panel, setPanel] = useState<"" | "new" | "sii">("");
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(() => {
    api.get<{ total: number; items: CompanySummary[] }>(`/companies${qs({ ...f, limit: 500 })}`).then(setData).catch((e) => setErr(e.message));
  }, [f]);
  useEffect(() => {
    const t = setTimeout(load, 250);
    return () => clearTimeout(t);
  }, [load]);

  const sel = (k: keyof typeof f, label: string, opts: Record<string, string>) => (
    <select aria-label={label} className="input !h-8 !w-auto text-[12px]" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}>
      <option value="">{label}</option>{Object.entries(opts).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  );

  return (
    <div className="mx-auto max-w-7xl p-6">
      <PageHeader title="Empresas" subtitle="CRM básico: base consolidada de empresas, sin duplicados" actions={can("companies.write") && (<>
        <Button onClick={() => setPanel(panel === "sii" ? "" : "sii")}><Upload className="h-4 w-4" /> Nómina SII</Button>
        <Button variant="primary" onClick={() => setPanel(panel === "new" ? "" : "new")}><Plus className="h-4 w-4" /> Registrar empresa</Button>
      </>)} />
      {panel === "new" && <NewCompany onDone={() => { setPanel(""); load(); }} />}
      {panel === "sii" && <ImportSii onDone={load} />}
      <div className="mb-4 flex flex-wrap gap-2">
        <input className="input !h-8 !w-56 text-[12px]" placeholder="Buscar nombre, RUT o actividad" aria-label="Buscar" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
        <input className="input !h-8 !w-36 text-[12px]" placeholder="Comuna" aria-label="Comuna" value={f.comuna} onChange={(e) => setF({ ...f, comuna: e.target.value })} />
        {sel("rubro", "Rubro", RUBROS)}{sel("size", "Tamaño", SIZES)}{sel("linkage_status", "Estado de vinculación", LINKAGE)}
        {sel("verification_status", "Verificación", VERIFICATION)}{sel("has_contact", "Contacto", { true: "Con contacto", false: "Sin contacto" })}
        {sel("min_score", "Compatibilidad", { "45": "Media o más (≥45)", "70": "Alta (≥70)" })}
      </div>
      {err && <Alert tone="danger">{err}</Alert>}
      {!data ? <Spinner /> : data.items.length === 0 ? (
        <Empty title="Sin empresas" action={<Link href="/explorador"><Button variant="primary">Ir al explorador</Button></Link>}>Realiza una búsqueda territorial o registra una empresa con su fuente.</Empty>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-[13px]">
            <thead className="bg-surface-2 text-left text-[12px] text-ink-2">
              <tr><th className="px-3 py-2 font-medium">Empresa</th><th className="px-3 font-medium">Rubro</th><th className="px-3 font-medium">Comuna</th><th className="px-3 font-medium">Tamaño</th><th className="px-3 font-medium">Verificación</th><th className="px-3 font-medium">Vinculación</th><th className="px-3 text-right font-medium">Compat.</th></tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id} className="border-t border-line hover:bg-surface-2">
                  <td className="px-3 py-2"><Link href={`/empresas/${c.id}`} className="font-medium hover:text-brand">{c.name}</Link><div className="text-[11px] text-ink-3">{c.sources.join(", ")}</div></td>
                  <td className="px-3">{c.rubro_label}</td>
                  <td className="px-3">{c.comuna || "—"}</td>
                  <td className="px-3">{c.size_label}</td>
                  <td className="px-3"><Badge tone={c.verification_status === "verificado" ? "brand" : "neutral"}>{VERIFICATION[c.verification_status]}</Badge></td>
                  <td className="px-3">{LINKAGE[c.linkage_status]}</td>
                  <td className="px-3 text-right">{c.best_score != null ? <Badge tone={scoreTone(c.best_score)}>{c.best_score.toFixed(0)}%</Badge> : <span className="text-ink-3">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="border-t border-line px-3 py-2 text-[12px] text-ink-3">{data.total > data.items.length ? `Se muestran ${data.items.length} de ${data.total.toLocaleString("es-CL")} empresas: usa los filtros para acotar` : `${data.total} empresas`}</div>
        </div>
      )}
    </div>
  );
}
