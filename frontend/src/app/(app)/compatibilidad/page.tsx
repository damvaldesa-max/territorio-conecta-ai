"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Alert, Badge, Card, Empty, PageHeader, Spinner, scoreTone } from "@/components/ui";
import { api, qs, type CareerBrief } from "@/lib/api";
import { RUBROS } from "@/lib/labels";

type Row = {
  company_id: number; company_name: string; rubro: string; comuna: string | null; career_id: number; career_name: string;
  career_is_demo: boolean; score: number; level: string; need_verified: boolean; semesters: number[]; factors: Record<string, number>;
};

export default function Compatibilidad() {
  const [careers, setCareers] = useState<CareerBrief[]>([]);
  const [careerId, setCareerId] = useState("");
  const [min, setMin] = useState(0);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [view, setView] = useState<"matriz" | "lista">("matriz");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { api.get<CareerBrief[]>("/curriculum/careers").then(setCareers).catch(() => {}); }, []);
  useEffect(() => {
    api.get<Row[]>(`/compatibility${qs({ career_id: careerId, min_score: min })}`).then(setRows).catch((e) => setErr(e.message));
  }, [careerId, min]);

  const matrix = useMemo(() => {
    if (!rows) return null;
    const cols = Array.from(new Map(rows.map((r) => [r.career_id, r.career_name])).entries());
    const comp = new Map<number, { name: string; rubro: string; cells: Record<number, Row> }>();
    rows.forEach((r) => {
      const e = comp.get(r.company_id) || { name: r.company_name, rubro: r.rubro, cells: {} };
      e.cells[r.career_id] = r;
      comp.set(r.company_id, e);
    });
    const list = Array.from(comp.entries()).sort((a, b) => Math.max(...Object.values(b[1].cells).map((x) => x.score)) - Math.max(...Object.values(a[1].cells).map((x) => x.score)));
    return { cols, list };
  }, [rows]);

  return (
    <div className="mx-auto max-w-7xl p-6">
      <PageHeader title="Análisis de compatibilidad" subtitle="Empresa × carrera: puntuación ponderada y transparente (no equivale a una necesidad declarada)" />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <select aria-label="Carrera" className="input !h-8 !w-auto text-[12px]" value={careerId} onChange={(e) => setCareerId(e.target.value)}>
          <option value="">Todas las carreras</option>{careers.filter((c) => c.approved).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select aria-label="Puntaje mínimo" className="input !h-8 !w-auto text-[12px]" value={min} onChange={(e) => setMin(Number(e.target.value))}>
          <option value={0}>Todos los niveles</option><option value={45}>Media o más (≥45)</option><option value={70}>Alta (≥70)</option>
        </select>
        <div className="ml-auto flex rounded-lg border border-line p-0.5 text-[12px]">
          {(["matriz", "lista"] as const).map((v) => <button key={v} onClick={() => setView(v)} className={`rounded-md px-2.5 py-1 capitalize ${view === v ? "bg-brand-soft text-brand-ink" : "text-ink-2"}`}>{v}</button>)}
        </div>
      </div>
      {err && <Alert tone="danger">{err}</Alert>}
      {!rows || !matrix ? <Spinner /> : rows.length === 0 ? (
        <Empty title="Sin análisis de compatibilidad">Abre una empresa en el explorador y ejecuta «Analizar empresa». Se necesita al menos una carrera aprobada en la gestión curricular.</Empty>
      ) : view === "matriz" ? (
        <Card className="overflow-x-auto">
          <table className="text-[12px]">
            <thead><tr><th className="sticky left-0 bg-surface px-2 py-1 text-left font-medium">Empresa</th>
              {matrix.cols.map(([id, n]) => <th key={id} className="max-w-[120px] px-2 py-1 text-left align-bottom font-medium">{n}</th>)}</tr></thead>
            <tbody>
              {matrix.list.map(([cid, e]) => (
                <tr key={cid} className="border-t border-line">
                  <td className="sticky left-0 bg-surface px-2 py-1.5"><Link href={`/empresas/${cid}`} className="hover:text-brand">{e.name}</Link><div className="text-[11px] text-ink-3">{RUBROS[e.rubro]}</div></td>
                  {matrix.cols.map(([id]) => {
                    const c = e.cells[id];
                    return <td key={id} className="px-2 text-center">{c ? <Badge tone={scoreTone(c.score)}>{c.score.toFixed(0)}{c.need_verified ? " ✓" : ""}</Badge> : <span className="text-ink-3">—</span>}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-[11px] text-ink-3">✓ = existe al menos una necesidad comprobada por diagnóstico directo. Verde ≥70 (alta) · ámbar ≥45 (media).</p>
        </Card>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-[12px]">
            <thead className="bg-surface-2 text-left text-ink-2"><tr><th className="px-3 py-2 font-medium">Empresa</th><th className="px-3 font-medium">Carrera</th><th className="px-3 font-medium">Semestres</th><th className="px-3 font-medium">Rubro-carrera</th><th className="px-3 font-medium">Competencias</th><th className="px-3 font-medium">RA-proyectos</th><th className="px-3 font-medium">Preparación</th><th className="px-3 font-medium">Viabilidad</th><th className="px-3 text-right font-medium">Puntaje</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.company_id}-${r.career_id}`} className="border-t border-line">
                  <td className="px-3 py-1.5"><Link href={`/empresas/${r.company_id}`} className="hover:text-brand">{r.company_name}</Link></td>
                  <td className="px-3">{r.career_name}{r.career_is_demo && <Badge tone="warn" className="ml-1">DEMO</Badge>}</td>
                  <td className="px-3">{r.semesters.join(", ") || "—"}</td>
                  {["rubro_carrera", "competencias_necesidades", "resultados_proyectos", "preparacion_curricular", "viabilidad"].map((k) => <td key={k} className="px-3">{(r.factors[k] ?? 0).toFixed(2)}</td>)}
                  <td className="px-3 text-right"><Badge tone={scoreTone(r.score)}>{r.score.toFixed(1)}%</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
