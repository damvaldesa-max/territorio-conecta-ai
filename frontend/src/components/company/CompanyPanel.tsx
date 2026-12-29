"use client";

import { ExternalLink, MapPin, Workflow, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, type Analysis, type CompanyDetail, type Opportunity } from "@/lib/api";
import { fmtKm } from "@/lib/labels";
import { useAuth } from "../auth";
import { Alert, Button, cx, Spinner } from "../ui";
import { Compatibilidad } from "./Compatibilidad";
import { Crm } from "./Crm";
import { Diagnostico } from "./Diagnostico";
import { Ficha } from "./Ficha";
import { Propuestas } from "./Propuestas";

const TABS = [
  ["ficha", "Ficha"], ["diagnostico", "Diagnóstico"], ["compatibilidad", "Compatibilidad"], ["propuestas", "Propuestas"], ["crm", "CRM"],
] as const;
type Tab = (typeof TABS)[number][0];

export type CompanyBundle = { company: CompanyDetail; analyses: Analysis[]; opps: Opportunity[] };

export function useCompany(id: number | null) {
  const [data, setData] = useState<CompanyBundle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    if (!id) return setData(null);
    setError(null);
    try {
      const [company, analyses, opps] = await Promise.all([
        api.get<CompanyDetail>(`/companies/${id}`),
        api.get<Analysis[]>(`/companies/${id}/analysis`),
        api.get<Opportunity[]>(`/companies/${id}/opportunities`),
      ]);
      setData({ company, analyses, opps });
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);
  useEffect(() => {
    setData(null);
    reload();
  }, [reload]);
  return { data, setData, error, reload };
}

export function CompanyPanel({ id, onClose, onUpdated, standalone = false }: { id: number; onClose?: () => void; onUpdated?: () => void; standalone?: boolean }) {
  const { can } = useAuth();
  const { data, setData, error, reload } = useCompany(id);
  const [tab, setTab] = useState<Tab>("ficha");
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "danger" | "brand" | "warn"; text: string } | null>(null);

  useEffect(() => setMsg(null), [id]);

  const refresh = useCallback(async () => {
    await reload();
    onUpdated?.();
  }, [reload, onUpdated]);

  async function run(kind: "pipeline" | "analyze" | "opps") {
    setBusy(kind);
    setMsg(null);
    try {
      if (kind === "pipeline") {
        const r = await api.post<{ steps: { paso: string; estado: string; mensaje?: string; nota_ia?: string | null }[] }>(`/companies/${id}/pipeline`);
        const errs = r.steps.filter((s) => s.estado === "error");
        setMsg(errs.length ? { tone: "warn", text: errs.map((s) => `${s.paso}: ${s.mensaje}`).join(" · ") } : { tone: "brand", text: "Análisis completo: diagnóstico, compatibilidad y propuestas actualizados." });
        setTab("compatibilidad");
      } else if (kind === "analyze") await api.post(`/companies/${id}/analyze`);
      else await api.post(`/companies/${id}/opportunities/generate`);
      await refresh();
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  if (error) return <div className="p-4"><Alert tone="danger">{error}</Alert></div>;
  if (!data) return <Spinner label="Cargando empresa…" />;
  const c = data.company;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="border-b border-line p-4">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-[16px] font-semibold leading-tight">{c.name}</h2>
            <p className="mt-0.5 flex items-center gap-1 text-[12px] text-ink-2"><MapPin className="h-3 w-3 shrink-0" />{[c.address, c.comuna].filter(Boolean).join(", ") || "Dirección no disponible"}{c.distance_m != null && ` · ${fmtKm(c.distance_m)}`}</p>
          </div>
          <div className="flex shrink-0 gap-1">
            {!standalone && <Link href={`/empresas/${c.id}`} className="rounded-md p-1.5 text-ink-3 hover:bg-surface-2" aria-label="Abrir ficha completa"><ExternalLink className="h-4 w-4" /></Link>}
            {onClose && <button onClick={onClose} className="rounded-md p-1.5 text-ink-3 hover:bg-surface-2" aria-label="Cerrar panel"><X className="h-4 w-4" /></button>}
          </div>
        </div>
        {can("analysis.run") && (
          <Button size="sm" variant="primary" className="mt-3" loading={busy === "pipeline"} onClick={() => run("pipeline")}>
            <Workflow className="h-3.5 w-3.5" /> Analizar empresa (diagnóstico → compatibilidad → propuestas)
          </Button>
        )}
        {msg && <div className="mt-2"><Alert tone={msg.tone}>{msg.text}</Alert></div>}
      </header>
      <nav className="flex gap-1 overflow-x-auto border-b border-line px-3" role="tablist">
        {TABS.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={cx("whitespace-nowrap border-b-2 px-2.5 py-2 text-[13px] transition-colors", tab === k ? "border-brand font-medium text-ink" : "border-transparent text-ink-2 hover:text-ink")}>
            {label}
            {k === "compatibilidad" && data.analyses.length > 0 && <span className="ml-1 text-[11px] text-ink-3">{data.analyses.length}</span>}
            {k === "propuestas" && data.opps.length > 0 && <span className="ml-1 text-[11px] text-ink-3">{data.opps.length}</span>}
          </button>
        ))}
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {tab === "ficha" && <Ficha c={c} onChange={(nc) => { setData({ ...data, company: nc }); onUpdated?.(); }} />}
        {tab === "diagnostico" && <Diagnostico c={c} onChange={refresh} />}
        {tab === "compatibilidad" && <Compatibilidad analyses={data.analyses} busy={busy === "analyze"} onRun={() => run("analyze")} />}
        {tab === "propuestas" && <Propuestas opps={data.opps} busy={busy === "opps"} onGenerate={() => run("opps")} onChanged={refresh} />}
        {tab === "crm" && <Crm companyId={c.id} />}
      </div>
    </div>
  );
}
