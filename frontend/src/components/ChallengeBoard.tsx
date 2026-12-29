"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, qs, type CareerBrief, type Challenge } from "@/lib/api";
import { CATEGORIES, CHALLENGE_STATUS, fmtDate } from "@/lib/labels";
import { useAuth } from "./auth";
import { Alert, Badge, Button, Empty, Spinner } from "./ui";

const PRIORITY_TONE = { alta: "danger", media: "warn", baja: "neutral" } as const;

function ChallengeRow({ ch, onSaved }: { ch: Challenge; onSaved: () => void }) {
  const { can, user } = useAuth();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ status: ch.status, priority: ch.priority, observations: ch.observations || "", semester: ch.semester ?? "" });
  const [err, setErr] = useState<string | null>(null);
  const write = can("challenges.write");
  const restricted = user.role === "docente" ? ["aprobado", "en_negociacion", "descartado"] : [];

  async function save() {
    setErr(null);
    try {
      await api.patch(`/challenges/${ch.id}`, { ...f, semester: f.semester === "" ? null : Number(f.semester) });
      setOpen(false);
      onSaved();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  return (
    <li className="rounded-lg border border-line bg-surface">
      <button className="w-full p-3 text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone="info">{CHALLENGE_STATUS[ch.status]}</Badge>
          <Badge tone={PRIORITY_TONE[ch.priority as keyof typeof PRIORITY_TONE] || "neutral"}>Prioridad {ch.priority}</Badge>
          <Badge>{CATEGORIES[ch.linkage_type] || ch.linkage_type}</Badge>
          <span className="ml-auto text-[11px] text-ink-3">Actualizado {fmtDate(ch.updated_at)}</span>
        </div>
        <div className="mt-1.5 font-medium">{ch.problem}</div>
        <div className="text-[12px] text-ink-2">{ch.company_name} · {ch.career_name || "Sin carrera"}{ch.semester ? ` · sem. ${ch.semester}` : ""}</div>
      </button>
      {open && (
        <div className="space-y-3 border-t border-line p-3 text-[13px]">
          {ch.description && <p className="whitespace-pre-line text-ink-2">{ch.description}</p>}
          <div className="grid gap-2 text-[12px] sm:grid-cols-2">
            {ch.subject && <p><b className="font-medium">Asignaturas:</b> {ch.subject}</p>}
            {ch.competencies && <p><b className="font-medium">Competencias:</b> {ch.competencies}</p>}
            <p><b className="font-medium">Identificado:</b> {fmtDate(ch.identified_at)}</p>
            <p><Link className="text-brand hover:underline" href={`/empresas/${ch.company_id}`}>Ver empresa</Link></p>
          </div>
          {write && (
            <div className="grid gap-2 sm:grid-cols-3">
              <label><span className="label">Estado</span>
                <select className="input" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
                  {Object.entries(CHALLENGE_STATUS).map(([k, v]) => <option key={k} value={k} disabled={restricted.includes(k) && k !== ch.status}>{v}</option>)}
                </select></label>
              <label><span className="label">Prioridad</span>
                <select className="input" value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })}>
                  <option value="alta">Alta</option><option value="media">Media</option><option value="baja">Baja</option>
                </select></label>
              <label><span className="label">Semestre</span><input type="number" min={1} max={16} className="input" value={f.semester} onChange={(e) => setF({ ...f, semester: e.target.value })} /></label>
              <label className="sm:col-span-3"><span className="label">Observaciones</span><textarea rows={2} className="input" value={f.observations} onChange={(e) => setF({ ...f, observations: e.target.value })} /></label>
            </div>
          )}
          {!write && ch.observations && <p className="text-[12px] text-ink-2">Observaciones: {ch.observations}</p>}
          {err && <Alert tone="danger">{err}</Alert>}
          {write && <Button size="sm" variant="primary" onClick={save}>Guardar cambios</Button>}
        </div>
      )}
    </li>
  );
}

export function ChallengeBoard({ statuses, linkageTypes, emptyText }: { statuses?: string[]; linkageTypes?: string[]; emptyText: string }) {
  const [careers, setCareers] = useState<CareerBrief[]>([]);
  const [f, setF] = useState({ status: "", career_id: "", priority: "", q: "", semester: "" });
  const [items, setItems] = useState<Challenge[] | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { api.get<CareerBrief[]>("/curriculum/careers").then(setCareers).catch(() => {}); }, []);
  const load = useCallback(() => {
    const status = f.status || (statuses ? statuses.join(",") : "");
    api.get<Challenge[]>(`/challenges${qs({ ...f, status })}`)
      .then((r) => setItems(linkageTypes ? r.filter((c) => linkageTypes.includes(c.linkage_type)) : r))
      .catch((e) => setErr(e.message));
  }, [f, statuses, linkageTypes]);
  useEffect(load, [load]);

  const statusOpts = statuses || Object.keys(CHALLENGE_STATUS);
  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-2">
        <input className="input !h-8 !w-56 text-[12px]" placeholder="Buscar problema" aria-label="Buscar" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
        <select aria-label="Estado" className="input !h-8 !w-auto text-[12px]" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
          <option value="">Todos los estados</option>{statusOpts.map((k) => <option key={k} value={k}>{CHALLENGE_STATUS[k]}</option>)}
        </select>
        <select aria-label="Carrera" className="input !h-8 !w-auto text-[12px]" value={f.career_id} onChange={(e) => setF({ ...f, career_id: e.target.value })}>
          <option value="">Todas las carreras</option>{careers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select aria-label="Prioridad" className="input !h-8 !w-auto text-[12px]" value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })}>
          <option value="">Toda prioridad</option><option value="alta">Alta</option><option value="media">Media</option><option value="baja">Baja</option>
        </select>
        <input type="number" min={1} max={16} className="input !h-8 !w-28 text-[12px]" placeholder="Semestre" aria-label="Semestre" value={f.semester} onChange={(e) => setF({ ...f, semester: e.target.value })} />
      </div>
      {err && <Alert tone="danger">{err}</Alert>}
      {!items ? <Spinner /> : items.length === 0 ? <Empty title="Sin registros">{emptyText}</Empty> : (
        <ul className="space-y-2">{items.map((ch) => <ChallengeRow key={ch.id} ch={ch} onSaved={load} />)}</ul>
      )}
    </div>
  );
}
