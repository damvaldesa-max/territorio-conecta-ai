"use client";

import { AlertTriangle, CheckCircle2, ChevronDown, Sparkles } from "lucide-react";
import { useState } from "react";
import type { Analysis } from "@/lib/api";
import { useAuth } from "../auth";
import { Badge, Button, cx, Empty, ScoreBar, scoreTone } from "../ui";

export function AnalysisCard({ a, defaultOpen = false }: { a: Analysis; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="rounded-lg border border-line">
      <button className="flex w-full items-center gap-3 p-3 text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-medium">{a.career_name}</span>
            {a.career_is_demo && <Badge tone="warn">DEMO</Badge>}
            {a.need_verified
              ? <Badge tone="brand"><CheckCircle2 className="h-3 w-3" /> Necesidad comprobada</Badge>
              : <Badge>Compatibilidad curricular</Badge>}
          </div>
          <div className="mt-2 flex items-center gap-2"><ScoreBar value={a.score} /></div>
        </div>
        <Badge tone={scoreTone(a.score)} className="!text-[13px]">{a.score.toFixed(1)}%</Badge>
        <ChevronDown className={cx("h-4 w-4 text-ink-3 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="space-y-4 border-t border-line p-3 text-[13px]">
          <p className="text-ink-2">{a.justification}</p>
          <div>
            <h4 className="mb-1.5 text-[12px] font-semibold text-ink-2">Factores de la puntuación ponderada</h4>
            <table className="w-full text-[12px]">
              <thead><tr className="text-left text-ink-3"><th className="py-1 font-medium">Factor</th><th className="font-medium">Valor</th><th className="font-medium">Peso</th><th className="text-right font-medium">Aporte</th></tr></thead>
              <tbody>
                {a.factors.map((f) => (
                  <tr key={f.key} className="border-t border-line align-top">
                    <td className="py-1.5 pr-2">{f.label}<div className="text-[11px] text-ink-3">{f.detail.join(" · ")}</div></td>
                    <td>{f.value.toFixed(2)}</td><td>{f.weight.toFixed(2)}</td>
                    <td className="text-right font-medium">{f.contribution} pts</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <h4 className="mb-1 text-[12px] font-semibold text-ink-2">Competencias relacionadas</h4>
              <ul className="space-y-1">{a.related.competencies.slice(0, 4).map((k) => <li key={k.id} className="text-[12px]">{k.code && <b className="font-medium">{k.code} </b>}{k.text}</li>)}</ul>
            </div>
            <div>
              <h4 className="mb-1 text-[12px] font-semibold text-ink-2">Asignaturas relacionadas</h4>
              <ul className="space-y-1">{a.related.subjects.slice(0, 6).map((s) => <li key={s.id} className="text-[12px]">{s.name} <span className="text-ink-3">· sem. {s.semester ?? "s/i"}</span></li>)}</ul>
              {a.related.semesters.length > 0 && <p className="mt-1.5 text-[12px]">Semestres recomendados: <b className="font-medium">{a.related.semesters.join(", ")}</b></p>}
            </div>
          </div>
          {a.related.outcomes.length > 0 && (
            <div>
              <h4 className="mb-1 text-[12px] font-semibold text-ink-2">Resultados de aprendizaje relacionados</h4>
              <ul className="list-disc space-y-0.5 pl-4 text-[12px]">{a.related.outcomes.slice(0, 4).map((o) => <li key={o.id}>{o.text} <span className="text-ink-3">— {o.subject}</span></li>)}</ul>
            </div>
          )}
          {a.evidence.length > 0 && <div><h4 className="mb-1 text-[12px] font-semibold text-ink-2">Evidencias utilizadas</h4><ul className="list-disc pl-4 text-[12px]">{a.evidence.map((e) => <li key={e}>{e}</li>)}</ul></div>}
          <div className="rounded-lg bg-warn-soft p-2.5 text-warn-ink">
            <div className="mb-1 flex items-center gap-1.5 text-[12px] font-semibold"><AlertTriangle className="h-3.5 w-3.5" /> Limitaciones de información</div>
            <ul className="list-disc pl-4 text-[12px]">{a.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
          </div>
        </div>
      )}
    </div>
  );
}

export function Compatibilidad({ analyses, onRun, busy }: { analyses: Analysis[]; onRun: () => void; busy: boolean }) {
  const { can } = useAuth();
  return (
    <div className="space-y-3">
      {can("analysis.run") && (
        <Button size="sm" variant="primary" loading={busy} onClick={onRun}><Sparkles className="h-3.5 w-3.5" /> {analyses.length ? "Recalcular compatibilidad" : "Calcular compatibilidad"}</Button>
      )}
      {analyses.length === 0
        ? <Empty title="Sin análisis de compatibilidad">Se compara la empresa con todas las carreras aprobadas en la base curricular.</Empty>
        : analyses.map((a, i) => <AnalysisCard key={a.id} a={a} defaultOpen={i === 0} />)}
    </div>
  );
}
