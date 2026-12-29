"use client";

import { Briefcase, Building2, CheckCircle2, FolderKanban, Handshake, Lightbulb, PlayCircle, Sparkles, Trophy } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Alert, Button, Card, Empty, PageHeader, Spinner, Stat } from "@/components/ui";
import { api, qs, type CareerBrief } from "@/lib/api";
import { CATEGORIES, CHALLENGE_STATUS, RUBROS } from "@/lib/labels";

type Dash = {
  kpis: Record<string, number>;
  por_rubro: { key: string; label: string; value: number }[];
  por_tamano: { key: string; label: string; value: number }[];
  por_comuna: { label: string; value: number }[];
  carreras_potencial: { label: string; promedio: number; alta: number; evaluadas: number }[];
  desafios_por_estado: { key: string; value: number }[];
  oportunidades_por_categoria: { key: string; value: number }[];
  empresas_por_mes: { label: string; value: number }[];
  filtros_disponibles: { regiones: string[]; comunas: string[]; semestres: number[] };
};

const KPI = [
  ["empresas_identificadas", "Empresas identificadas", Building2],
  ["empresas_alta_compatibilidad", "Alta compatibilidad (≥70)", Trophy],
  ["oportunidades_detectadas", "Oportunidades detectadas", Lightbulb],
  ["proyectos_aprobados", "Proyectos aprobados", FolderKanban],
  ["practicas_potenciales", "Prácticas potenciales", Briefcase],
  ["empresas_contactadas", "Empresas contactadas", Handshake],
  ["proyectos_en_ejecucion", "Proyectos en ejecución", PlayCircle],
  ["desafios_finalizados", "Desafíos finalizados", CheckCircle2],
] as const;

const PALETTE = ["#1f6f50", "#3f8f6e", "#6aae8f", "#2d6a8f", "#8f6a2d", "#9aa5a0", "#5b7a8c", "#b07d4f"];
const axis = { fontSize: 11, fill: "var(--ink-2)" };
const tip = { contentStyle: { background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 8, fontSize: 12 } };

export default function Dashboard() {
  const [f, setF] = useState({ region: "", comuna: "", career_id: "", semester: "", rubro: "", desde: "", hasta: "" });
  const [d, setD] = useState<Dash | null>(null);
  const [careers, setCareers] = useState<CareerBrief[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api.get<CareerBrief[]>("/curriculum/careers").then(setCareers).catch(() => {});
  }, []);
  useEffect(() => {
    api.get<Dash>(`/dashboard${qs(f)}`).then(setD).catch((e) => setErr(e.message));
  }, [f]);

  if (err) return <div className="p-6"><Alert tone="danger">{err}</Alert></div>;
  if (!d) return <Spinner />;
  const empty = d.kpis.empresas_identificadas === 0;
  const sel = (k: keyof typeof f, label: string, opts: [string, string][]) => (
    <select aria-label={label} className="input !h-8 !w-auto text-[12px]" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}>
      <option value="">{label}</option>{opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  );

  return (
    <div className="mx-auto max-w-7xl p-6">
      <PageHeader title="Dashboard" subtitle="Indicadores de vinculación territorial y curricular" actions={<Link href="/explorador"><Button variant="primary">Explorar territorio</Button></Link>} />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        {sel("region", "Región", d.filtros_disponibles.regiones.map((x) => [x, x]))}
        {sel("comuna", "Comuna", d.filtros_disponibles.comunas.map((x) => [x, x]))}
        {sel("career_id", "Carrera", careers.map((c) => [String(c.id), c.name]))}
        {sel("semester", "Semestre", d.filtros_disponibles.semestres.map((x) => [String(x), `Semestre ${x}`]))}
        {sel("rubro", "Rubro", Object.entries(RUBROS))}
        <label className="flex items-center gap-1 text-[12px] text-ink-2">Desde <input type="date" className="input !h-8 !w-auto text-[12px]" value={f.desde} onChange={(e) => setF({ ...f, desde: e.target.value })} /></label>
        <label className="flex items-center gap-1 text-[12px] text-ink-2">Hasta <input type="date" className="input !h-8 !w-auto text-[12px]" value={f.hasta} onChange={(e) => setF({ ...f, hasta: e.target.value })} /></label>
        {Object.values(f).some(Boolean) && <Button size="sm" variant="ghost" onClick={() => setF({ region: "", comuna: "", career_id: "", semester: "", rubro: "", desde: "", hasta: "" })}>Limpiar</Button>}
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {KPI.map(([k, label, Icon]) => <Stat key={k} label={label} value={d.kpis[k] ?? 0} icon={<Icon className="h-4 w-4" />} />)}
      </div>
      {d.kpis.con_necesidad_comprobada > 0 && <p className="mt-2 flex items-center gap-1 text-[12px] text-ink-2"><Sparkles className="h-3 w-3" /> {d.kpis.con_necesidad_comprobada} empresas con necesidad comprobada por diagnóstico directo.</p>}

      {empty ? (
        <div className="mt-6"><Empty title="Aún no hay empresas registradas" action={<Link href="/explorador"><Button variant="primary">Realizar primera búsqueda</Button></Link>}>
          Las empresas provienen de fuentes reales (OpenStreetMap, Google Places si se configura, nómina SII o registro manual). No se cargan empresas ficticias.
        </Empty></div>
      ) : (
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          <Card title="Empresas por rubro">
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={d.por_rubro} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid horizontal={false} stroke="var(--line)" />
                <XAxis type="number" tick={axis} allowDecimals={false} />
                <YAxis type="category" dataKey="label" width={150} tick={axis} />
                <Tooltip {...tip} cursor={{ fill: "var(--surface-2)" }} />
                <Bar dataKey="value" name="Empresas" fill="#1f6f50" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Card>
          <Card title="Carreras con mayor potencial">
            {d.carreras_potencial.length === 0 ? <Empty title="Sin análisis">Ejecuta el análisis de compatibilidad sobre empresas.</Empty> : (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={d.carreras_potencial} margin={{ right: 10 }}>
                  <CartesianGrid vertical={false} stroke="var(--line)" />
                  <XAxis dataKey="label" tick={axis} interval={0} tickFormatter={(v: string) => (v.length > 22 ? v.slice(0, 21) + "…" : v)} />
                  <YAxis tick={axis} domain={[0, 100]} />
                  <Tooltip {...tip} cursor={{ fill: "var(--surface-2)" }} />
                  <Bar dataKey="promedio" name="Compatibilidad promedio (%)" fill="#2d6a8f" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </Card>
          <Card title="Tamaño de empresas">
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie data={d.por_tamano.filter((x) => x.value > 0)} dataKey="value" nameKey="label" innerRadius={55} outerRadius={90} paddingAngle={2} label={({ name, value }) => `${name}: ${value}`} labelLine={false} fontSize={11}>
                  {d.por_tamano.filter((x) => x.value > 0).map((x, i) => <Cell key={x.key} fill={x.key === "desconocido" ? "#9aa5a0" : PALETTE[i % PALETTE.length]} />)}
                </Pie>
                <Tooltip {...tip} />
              </PieChart>
            </ResponsiveContainer>
            <p className="text-[11px] text-ink-3">El tamaño solo se asigna con fuente oficial (p. ej., nómina SII). El resto figura como «Tamaño desconocido».</p>
          </Card>
          <Card title="Oportunidades por categoría">
            {d.oportunidades_por_categoria.length === 0 ? <Empty title="Sin oportunidades aún" /> : (
              <ul className="space-y-2">
                {d.oportunidades_por_categoria.map((x) => {
                  const max = d.oportunidades_por_categoria[0].value || 1;
                  return (
                    <li key={x.key} className="text-[12px]">
                      <div className="mb-0.5 flex justify-between"><span>{CATEGORIES[x.key] || x.key}</span><b className="font-medium">{x.value}</b></div>
                      <div className="h-1.5 rounded-full bg-surface-2"><div className="h-full rounded-full bg-brand" style={{ width: `${(x.value / max) * 100}%` }} /></div>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
          <Card title="Empresas por comuna">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={d.por_comuna}>
                <CartesianGrid vertical={false} stroke="var(--line)" />
                <XAxis dataKey="label" tick={axis} />
                <YAxis tick={axis} allowDecimals={false} />
                <Tooltip {...tip} cursor={{ fill: "var(--surface-2)" }} />
                <Bar dataKey="value" name="Empresas" fill="#3f8f6e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Card>
          <Card title="Banco de desafíos por estado">
            {d.desafios_por_estado.length === 0 ? <Empty title="Sin desafíos" /> : (
              <div className="grid grid-cols-2 gap-2">
                {d.desafios_por_estado.map((x) => (
                  <div key={x.key} className="rounded-lg bg-surface-2 px-3 py-2"><div className="text-[11px] text-ink-2">{CHALLENGE_STATUS[x.key] || x.key}</div><div className="text-[18px] font-semibold">{x.value}</div></div>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
