"use client";

import { Plus, Stethoscope, Trash2 } from "lucide-react";
import { useState } from "react";
import { api, type CompanyDetail, type Finding } from "@/lib/api";
import { AREAS, CLASSIFICATION } from "@/lib/labels";
import { useAuth } from "../auth";
import { Alert, Badge, Button, classificationTone, Empty } from "../ui";

export function Diagnostico({ c, onChange }: { c: CompanyDetail; onChange: () => void }) {
  const { can } = useAuth();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState({ area: "operaciones", title: "", description: "", evidence: "" });
  const [ferr, setFerr] = useState<string | null>(null);

  async function run(useAi = false) {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<{ ai_note: string | null }>(`/companies/${c.id}/diagnosis${useAi ? "?use_ai=true" : ""}`);
      if (r.ai_note) setErr(`IA no disponible: ${r.ai_note}. Se aplicaron solo reglas.`);
      onChange();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function add() {
    if (f.title.trim().length < 3) return setFerr("Describe brevemente la necesidad");
    if (!f.evidence.trim()) return setFerr("Indica cómo se comprobó (reunión, fecha, interlocutor)");
    try {
      await api.post(`/companies/${c.id}/findings`, { ...f, classification: "necesidad_comprobada" });
      setAdding(false);
      setF({ area: "operaciones", title: "", description: "", evidence: "" });
      onChange();
    } catch (e) {
      setFerr((e as Error).message);
    }
  }

  async function remove(id: number) {
    await api.del(`/companies/${c.id}/findings/${id}`);
    onChange();
  }

  const groups = Object.keys(CLASSIFICATION).map((k) => [k, c.findings.filter((x) => x.classification === k)] as const);

  return (
    <div className="space-y-4">
      <Alert tone="info">
        Los hallazgos se basan en información pública. Una <b>oportunidad inferida</b> o <b>pendiente de validación</b> no
        es una declaración de la empresa; solo el diagnóstico directo registra <b>necesidades comprobadas</b>.
      </Alert>
      {can("analysis.run") && (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="primary" loading={busy} onClick={() => run(false)}><Stethoscope className="h-3.5 w-3.5" /> Ejecutar diagnóstico</Button>
          <Button size="sm" loading={busy} onClick={() => run(true)}>Diagnóstico con IA</Button>
          <Button size="sm" onClick={() => setAdding((x) => !x)}><Plus className="h-3.5 w-3.5" /> Registrar diagnóstico directo</Button>
        </div>
      )}
      {err && <Alert tone="warn">{err}</Alert>}
      {adding && (
        <div className="space-y-2 rounded-lg border border-line p-3">
          <div className="grid gap-2 sm:grid-cols-2">
            <label><span className="label">Área</span>
              <select className="input" value={f.area} onChange={(e) => setF({ ...f, area: e.target.value })}>
                {Object.entries(AREAS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
            <label><span className="label">Necesidad</span><input className="input" value={f.title} onChange={(e) => { setF({ ...f, title: e.target.value }); setFerr(null); }} placeholder="Planificación manual de rutas" /></label>
          </div>
          <label className="block"><span className="label">Descripción</span><textarea className="input" rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
          <label className="block"><span className="label">Evidencia</span><input className="input" value={f.evidence} onChange={(e) => { setF({ ...f, evidence: e.target.value }); setFerr(null); }} placeholder="Reunión del 12-03 con jefatura de operaciones" /></label>
          {ferr && <p className="text-[12px] text-danger-ink">{ferr}</p>}
          <div className="flex gap-2"><Button size="sm" variant="primary" onClick={add}>Guardar como necesidad comprobada</Button><Button size="sm" onClick={() => setAdding(false)}>Cancelar</Button></div>
        </div>
      )}
      {c.findings.length === 0 ? (
        <Empty title="Sin diagnóstico">Ejecuta el diagnóstico para identificar oportunidades a partir de la información pública.</Empty>
      ) : groups.map(([k, items]) => items.length > 0 && (
        <div key={k}>
          <h3 className="mb-2 flex items-center gap-2 text-[12px] font-semibold text-ink-2"><Badge tone={classificationTone(k)}>{CLASSIFICATION[k]}</Badge>{items.length}</h3>
          <ul className="space-y-2">
            {items.map((x: Finding) => (
              <li key={x.id} className="rounded-lg border border-line p-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-[11px] font-medium uppercase tracking-wide text-ink-3">{AREAS[x.area] || x.area}</div>
                    <div className="font-medium">{x.title}</div>
                  </div>
                  <div className="flex items-center gap-1">
                    <Badge>{x.source === "diagnostico_directo" ? "Diagnóstico directo" : x.source === "ia" ? "IA" : "Reglas"}</Badge>
                    {x.source === "diagnostico_directo" && can("analysis.run") && (
                      <button aria-label="Eliminar hallazgo" onClick={() => remove(x.id)} className="rounded p-1 text-ink-3 hover:bg-surface-2"><Trash2 className="h-3.5 w-3.5" /></button>
                    )}
                  </div>
                </div>
                {x.description && <p className="mt-1 text-[13px] text-ink-2">{x.description}</p>}
                {x.evidence && <p className="mt-1.5 text-[12px] text-ink-3">Evidencia: {x.evidence}</p>}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
