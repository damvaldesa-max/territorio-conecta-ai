"use client";

import { ChevronDown, Lightbulb, Sparkles, Star } from "lucide-react";
import { useState } from "react";
import { api, type Opportunity } from "@/lib/api";
import { CATEGORIES, STAGES } from "@/lib/labels";
import { useAuth } from "../auth";
import { Alert, Badge, Button, cx, Empty } from "../ui";

function List({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <div>
      <h5 className="text-[12px] font-semibold text-ink-2">{title}</h5>
      <ul className="mt-0.5 list-disc pl-4 text-[12px]">{items.map((x) => <li key={x}>{x}</li>)}</ul>
    </div>
  );
}

export function OpportunityCard({ o, onChanged }: { o: Opportunity; onChanged?: () => void }) {
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "danger" | "brand" | "warn"; text: string } | null>(null);
  const d = o.details || {};

  async function act(kind: "ai" | "challenge") {
    setBusy(kind);
    setMsg(null);
    try {
      if (kind === "ai") await api.post(`/opportunities/${o.id}/enrich-ai`);
      else await api.post(`/opportunities/${o.id}/to-challenge`);
      setMsg({ tone: "brand", text: kind === "ai" ? "Propuesta enriquecida con IA (revísela antes de usarla)." : "Agregada al banco de desafíos." });
      onChanged?.();
    } catch (e) {
      setMsg({ tone: "warn", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="rounded-lg border border-line">
      <button className="flex w-full items-start gap-2 p-3 text-left" onClick={() => setOpen((x) => !x)} aria-expanded={open}>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap gap-1.5">
            <Badge tone="info">{CATEGORIES[o.category] || o.category}</Badge>
            <Badge>{STAGES[o.stage] || o.stage}{o.semester ? ` · sem. ${o.semester}` : ""}</Badge>
            {o.generated_by === "ia" && <Badge tone="warn"><Sparkles className="h-3 w-3" /> IA</Badge>}
          </div>
          <div className="mt-1.5 font-medium">{o.title}</div>
          {o.company_name && <div className="text-[12px] text-ink-3">{o.company_name}</div>}
        </div>
        <ChevronDown className={cx("mt-1 h-4 w-4 shrink-0 text-ink-3 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="space-y-3 border-t border-line p-3 text-[13px]">
          <div><h5 className="text-[12px] font-semibold text-ink-2">Problema u oportunidad</h5><p>{o.problem}</p>
            {d.clasificacion_problematica && <p className="mt-0.5 text-[11px] text-ink-3">Clasificación: {d.clasificacion_problematica}</p>}</div>
          <p className="text-ink-2">{o.description}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            {d.carrera && <div><h5 className="text-[12px] font-semibold text-ink-2">Carrera</h5><p className="text-[12px]">{d.carrera}</p></div>}
            <div><h5 className="text-[12px] font-semibold text-ink-2">Complejidad / duración</h5><p className="text-[12px]">{o.complexity}{d.duracion ? ` · ${d.duracion}` : ""}</p></div>
            {d.asignaturas?.length ? <div><h5 className="text-[12px] font-semibold text-ink-2">Asignaturas</h5><p className="text-[12px]">{d.asignaturas.map((a) => `${a.nombre}${a.semestre ? ` (sem. ${a.semestre})` : ""}`).join(", ")}</p></div> : null}
            <List title="Competencias" items={d.competencias} />
          </div>
          {d.objetivo_general && <div><h5 className="text-[12px] font-semibold text-ink-2">Objetivo general</h5><p className="text-[12px]">{d.objetivo_general}</p></div>}
          <div className="grid gap-3 sm:grid-cols-2">
            <List title="Objetivos específicos" items={d.objetivos_especificos} />
            <List title="Actividades" items={d.actividades} />
            <List title="Entregables" items={d.entregables} />
            <List title="Recursos" items={d.recursos} />
            <List title="Indicadores de logro" items={d.indicadores} />
            <List title="Cargos posibles" items={d.cargos_posibles} />
            <List title="Áreas de desempeño" items={d.areas_desempeno} />
            <List title="Funciones" items={d.funciones} />
          </div>
          {d.perfil_estudiante && <p className="text-[12px]"><b className="font-medium">Perfil del estudiante:</b> {d.perfil_estudiante}</p>}
          {(d.beneficio_empresa || d.beneficio_estudiante) && (
            <div className="grid gap-3 sm:grid-cols-2 text-[12px]">
              {d.beneficio_empresa && <p><b className="font-medium">Beneficio empresa:</b> {d.beneficio_empresa}</p>}
              {d.beneficio_estudiante && <p><b className="font-medium">Beneficio estudiante:</b> {d.beneficio_estudiante}</p>}
            </div>
          )}
          {d.pendiente_validar?.length ? (
            <div className="rounded-lg bg-warn-soft p-2.5 text-warn-ink"><List title="Debe validarse con la empresa" items={d.pendiente_validar} /></div>
          ) : null}
          {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
          <div className="flex flex-wrap gap-2">
            {can("challenges.write") && <Button size="sm" variant="primary" loading={busy === "challenge"} onClick={() => act("challenge")}><Star className="h-3.5 w-3.5" /> Agregar al banco de desafíos</Button>}
            {can("analysis.run") && <Button size="sm" loading={busy === "ai"} onClick={() => act("ai")}><Sparkles className="h-3.5 w-3.5" /> Enriquecer con IA</Button>}
          </div>
        </div>
      )}
    </div>
  );
}

export function Propuestas({ opps, onGenerate, busy, onChanged }: { opps: Opportunity[]; onGenerate: () => void; busy: boolean; onChanged: () => void }) {
  const { can } = useAuth();
  const [stage, setStage] = useState("");
  const shown = stage ? opps.filter((o) => o.stage === stage) : opps;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {can("analysis.run") && <Button size="sm" variant="primary" loading={busy} onClick={onGenerate}><Lightbulb className="h-3.5 w-3.5" /> {opps.length ? "Regenerar propuestas" : "Generar propuestas"}</Button>}
        <select aria-label="Filtrar por etapa" className="input !h-7 !w-auto text-[12px]" value={stage} onChange={(e) => setStage(e.target.value)}>
          <option value="">Todas las etapas</option>
          {Object.entries(STAGES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>
      <Alert tone="info">Las propuestas son sugerencias basadas en compatibilidad curricular. Requieren validación con la empresa antes de comprometerse.</Alert>
      {shown.length === 0
        ? <Empty title="Sin propuestas">Calcula la compatibilidad y genera propuestas por semestre y práctica.</Empty>
        : shown.map((o) => <OpportunityCard key={o.id} o={o} onChanged={onChanged} />)}
    </div>
  );
}
