"use client";

import { ExternalLink, Globe, Pencil, RefreshCw } from "lucide-react";
import { useState } from "react";
import { api, type CompanyDetail } from "@/lib/api";
import { FIELD_LABELS, fmtDate, LINKAGE, RUBROS, SIZES, SOURCES, VERIFICATION } from "@/lib/labels";
import { useAuth } from "../auth";
import { Alert, Badge, Button } from "../ui";

const SHOWN = ["legal_name", "rut", "address", "comuna", "region", "phone", "email", "website", "activity",
  "products_services", "description", "opening_hours"] as const;

export function Ficha({ c, onChange }: { c: CompanyDetail; onChange: (c: CompanyDetail) => void }) {
  const { can } = useAuth();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "danger" | "brand"; text: string } | null>(null);

  const startEdit = () => {
    const f: Record<string, string> = { name: c.name, rubro: c.rubro, size: c.size, size_source: c.size_source || "" };
    SHOWN.forEach((k) => (f[k] = (c[k] as string | null) || ""));
    setForm(f);
    setEditing(true);
  };

  async function save() {
    setBusy("save");
    setMsg(null);
    const body: Record<string, unknown> = {};
    Object.entries(form).forEach(([k, v]) => {
      const orig = (c as unknown as Record<string, unknown>)[k] ?? "";
      if (v !== orig) body[k] = v === "" ? null : v;
    });
    if (body.size && body.size !== "desconocido" && !form.size_source) {
      setBusy(null);
      return setMsg({ tone: "danger", text: "Indica la fuente que respalda el tamaño (p. ej., nómina SII o entrevista)." });
    }
    try {
      onChange(await api.patch<CompanyDetail>(`/companies/${c.id}`, body));
      setEditing(false);
      setMsg({ tone: "brand", text: "Cambios guardados como registro manual." });
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  async function action(kind: "web" | "verify" | "status", value?: string) {
    setBusy(kind);
    setMsg(null);
    try {
      if (kind === "web") onChange((await api.post<{ company: CompanyDetail }>(`/companies/${c.id}/enrich-website`)).company);
      if (kind === "verify") onChange(await api.patch<CompanyDetail>(`/companies/${c.id}`, { verification_status: "verificado" }));
      if (kind === "status") onChange(await api.patch<CompanyDetail>(`/companies/${c.id}`, { linkage_status: value }));
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  if (editing) {
    return (
      <div className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label><span className="label">Nombre</span><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label><span className="label">Rubro</span>
            <select className="input" value={form.rubro} onChange={(e) => setForm({ ...form, rubro: e.target.value })}>
              {Object.entries(RUBROS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
          {SHOWN.map((k) => (
            <label key={k} className={k === "description" || k === "products_services" ? "sm:col-span-2" : ""}>
              <span className="label">{FIELD_LABELS[k]}</span>
              {k === "description" || k === "products_services"
                ? <textarea className="input" rows={2} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
                : <input className="input" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />}
            </label>
          ))}
          <label><span className="label">Tamaño</span>
            <select className="input" value={form.size} onChange={(e) => setForm({ ...form, size: e.target.value })}>
              {Object.entries(SIZES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
          <label><span className="label">Fuente del tamaño</span><input className="input" value={form.size_source} placeholder="Nómina SII 2025, tramo 5" onChange={(e) => setForm({ ...form, size_source: e.target.value })} /></label>
        </div>
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <div className="flex gap-2"><Button variant="primary" loading={busy === "save"} onClick={save}>Guardar</Button><Button onClick={() => setEditing(false)}>Cancelar</Button></div>
      </div>
    );
  }

  const prov = c.field_provenance || {};
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge>{RUBROS[c.rubro] || c.rubro}</Badge>
        <Badge tone={c.size === "desconocido" ? "neutral" : "info"}>{SIZES[c.size]}</Badge>
        <Badge tone={c.verification_status === "verificado" ? "brand" : c.verification_status === "parcialmente_verificado" ? "info" : "warn"}>{VERIFICATION[c.verification_status]}</Badge>
        <Badge>Confianza {c.confidence.toFixed(2)}</Badge>
      </div>
      {can("companies.write") && (
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={startEdit}><Pencil className="h-3.5 w-3.5" /> Complementar</Button>
          {c.website && <Button size="sm" loading={busy === "web"} onClick={() => action("web")}><Globe className="h-3.5 w-3.5" /> Consultar sitio web</Button>}
          {c.verification_status !== "verificado" && <Button size="sm" loading={busy === "verify"} onClick={() => action("verify")}>Marcar como verificada</Button>}
          <select aria-label="Estado de vinculación" className="input !h-7 !w-auto text-[12px]" value={c.linkage_status} onChange={(e) => action("status", e.target.value)}>
            {Object.entries(LINKAGE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      )}
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <dl className="divide-y divide-line rounded-lg border border-line">
        {SHOWN.map((k) => {
          const v = c[k] as string | null;
          const p = prov[k];
          return (
            <div key={k} className="grid grid-cols-[130px_1fr] gap-3 px-3 py-2 text-[13px]">
              <dt className="text-ink-2">{FIELD_LABELS[k]}</dt>
              <dd className="min-w-0">
                {v ? <span className="break-words">{k === "website" ? <a className="text-brand hover:underline" href={v.startsWith("http") ? v : `http://${v}`} target="_blank" rel="noopener noreferrer">{v}</a> : v}</span>
                  : <span className="text-ink-3">No disponible</span>}
                {v && p && <span className="ml-1.5 text-[11px] text-ink-3">· {SOURCES[p.source] || p.source}, {fmtDate(p.retrieved_at)}</span>}
              </dd>
            </div>
          );
        })}
        <div className="grid grid-cols-[130px_1fr] gap-3 px-3 py-2 text-[13px]">
          <dt className="text-ink-2">Ubicación en el mapa</dt>
          <dd>{{ exacta: "Punto exacto según la fuente", numeracion: "Estimada por la numeración de la calle", calle: "Centro de la calle (aproximada)",
            comuna: "Aproximada: solo se conoce la comuna" }[c.location_precision]}</dd>
        </div>
        <div className="grid grid-cols-[130px_1fr] gap-3 px-3 py-2 text-[13px]">
          <dt className="text-ink-2">Tamaño</dt>
          <dd>{SIZES[c.size]} <span className="text-[11px] text-ink-3">{c.size_source ? `· ${c.size_source}` : "· sin antecedentes oficiales"}</span></dd>
        </div>
      </dl>
      <div>
        <h3 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Fuentes de información</h3>
        <ul className="space-y-1.5">
          {c.sources_detail.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-surface-2 px-3 py-2 text-[12px]">
              <span className="font-medium">{SOURCES[s.source] || s.source}</span>
              <span className="text-ink-2">consulta {fmtDate(s.retrieved_at)}{s.source_updated_at ? ` · actualizado en fuente ${fmtDate(s.source_updated_at)}` : ""} · confianza {s.confidence.toFixed(2)}</span>
              {s.source_url && <a href={s.source_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-brand hover:underline">Ver origen <ExternalLink className="h-3 w-3" /></a>}
            </li>
          ))}
        </ul>
      </div>
      {c.website_data && (
        <p className="flex items-center gap-1.5 text-[11px] text-ink-3"><RefreshCw className="h-3 w-3" /> Sitio web consultado el {fmtDate(String(c.website_data.retrieved_at))}</p>
      )}
    </div>
  );
}
