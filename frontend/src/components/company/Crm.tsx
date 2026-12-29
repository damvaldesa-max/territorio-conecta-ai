"use client";

import { CalendarClock, Paperclip, Trash2, UserPlus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, getToken, type Contact } from "@/lib/api";
import { fmtDate } from "@/lib/labels";
import { useAuth } from "../auth";
import { Alert, Badge, Button, Empty, Spinner } from "../ui";

type CrmData = {
  contacts: Contact[];
  interactions: { id: number; kind: string; occurred_at: string; summary: string; agreements: string | null }[];
  followups: { id: number; due_date: string; description: string; done: boolean }[];
  attachments: { id: number; filename: string; size_bytes: number; created_at: string }[];
};

const KINDS: Record<string, string> = { reunion: "Reunión", llamada: "Llamada", correo: "Correo", nota: "Nota", acuerdo: "Acuerdo" };

export function Crm({ companyId }: { companyId: number }) {
  const { can } = useAuth();
  const [data, setData] = useState<CrmData | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [contact, setContact] = useState({ name: "", position: "", email: "", phone: "" });
  const [inter, setInter] = useState({ kind: "reunion", summary: "", agreements: "" });
  const [fu, setFu] = useState({ due_date: "", description: "" });
  const write = can("crm.write");

  const load = useCallback(() => {
    api.get<CrmData>(`/companies/${companyId}/crm`).then(setData).catch((e) => setErr(e.message));
  }, [companyId]);
  useEffect(load, [load]);

  async function run(fn: () => Promise<unknown>) {
    setErr(null);
    try {
      await fn();
      load();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  async function download(id: number, name: string) {
    const res = await fetch(`/api/companies/${companyId}/attachments/${id}`, { headers: { Authorization: `Bearer ${getToken()}` } });
    if (!res.ok) return setErr("No se pudo descargar el adjunto");
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  }

  if (!can("crm.read")) return <Alert tone="warn">Su rol no tiene acceso al CRM.</Alert>;
  if (!data) return err ? <Alert tone="danger">{err}</Alert> : <Spinner />;

  const clean = (o: Record<string, string>) => Object.fromEntries(Object.entries(o).filter(([, v]) => v.trim() !== ""));

  return (
    <div className="space-y-5">
      {err && <Alert tone="danger">{err}</Alert>}
      <section>
        <h3 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Contactos</h3>
        {data.contacts.length === 0 ? <p className="text-[13px] text-ink-3">Sin contactos registrados.</p> : (
          <ul className="space-y-1.5">{data.contacts.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-2 rounded-lg bg-surface-2 px-3 py-2 text-[13px]">
              <span><b className="font-medium">{c.name}</b>{c.position && ` · ${c.position}`}<span className="block text-[12px] text-ink-2">{[c.email, c.phone].filter(Boolean).join(" · ")}</span></span>
              {write && <button aria-label={`Eliminar contacto ${c.name}`} className="rounded p-1 text-ink-3 hover:bg-surface" onClick={() => run(() => api.del(`/companies/${companyId}/contacts/${c.id}`))}><Trash2 className="h-3.5 w-3.5" /></button>}
            </li>))}</ul>
        )}
        {write && (
          <div className="mt-2 grid gap-2 sm:grid-cols-4">
            <input className="input" placeholder="Nombre" aria-label="Nombre del contacto" value={contact.name} onChange={(e) => setContact({ ...contact, name: e.target.value })} />
            <input className="input" placeholder="Cargo" aria-label="Cargo" value={contact.position} onChange={(e) => setContact({ ...contact, position: e.target.value })} />
            <input className="input" placeholder="Correo" aria-label="Correo" value={contact.email} onChange={(e) => setContact({ ...contact, email: e.target.value })} />
            <input className="input" placeholder="Teléfono" aria-label="Teléfono" value={contact.phone} onChange={(e) => setContact({ ...contact, phone: e.target.value })} />
            <Button size="sm" className="sm:col-span-4 sm:justify-self-start" disabled={contact.name.trim().length < 2}
              onClick={() => run(async () => { await api.post(`/companies/${companyId}/contacts`, clean(contact)); setContact({ name: "", position: "", email: "", phone: "" }); })}>
              <UserPlus className="h-3.5 w-3.5" /> Agregar contacto
            </Button>
          </div>
        )}
      </section>

      <section>
        <h3 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Historial de interacciones</h3>
        {write && (
          <div className="mb-2 space-y-2 rounded-lg border border-line p-3">
            <div className="flex gap-2">
              <select className="input !w-36" aria-label="Tipo de interacción" value={inter.kind} onChange={(e) => setInter({ ...inter, kind: e.target.value })}>
                {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <input className="input" placeholder="Resumen" aria-label="Resumen" value={inter.summary} onChange={(e) => setInter({ ...inter, summary: e.target.value })} />
            </div>
            <input className="input" placeholder="Acuerdos (opcional)" aria-label="Acuerdos" value={inter.agreements} onChange={(e) => setInter({ ...inter, agreements: e.target.value })} />
            <Button size="sm" disabled={inter.summary.trim().length < 2}
              onClick={() => run(async () => { await api.post(`/companies/${companyId}/interactions`, clean(inter)); setInter({ kind: "reunion", summary: "", agreements: "" }); })}>Registrar</Button>
          </div>
        )}
        {data.interactions.length === 0 ? <p className="text-[13px] text-ink-3">Sin interacciones.</p> : (
          <ol className="space-y-2 border-l border-line pl-3">{data.interactions.map((i) => (
            <li key={i.id} className="text-[13px]">
              <div className="flex items-center gap-2"><Badge>{KINDS[i.kind] || i.kind}</Badge><span className="text-[11px] text-ink-3">{fmtDate(i.occurred_at)}</span></div>
              <p className="mt-0.5">{i.summary}</p>
              {i.agreements && <p className="text-[12px] text-ink-2">Acuerdos: {i.agreements}</p>}
            </li>))}</ol>
        )}
      </section>

      <section>
        <h3 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Seguimientos</h3>
        {data.followups.length === 0 ? <p className="text-[13px] text-ink-3">Sin seguimientos programados.</p> : (
          <ul className="space-y-1.5">{data.followups.map((f) => (
            <li key={f.id} className="flex items-center gap-2 text-[13px]">
              <input type="checkbox" aria-label={`Completar: ${f.description}`} checked={f.done} disabled={!write}
                onChange={(e) => run(() => api.patch(`/companies/${companyId}/followups/${f.id}`, { done: e.target.checked }))} />
              <span className={f.done ? "text-ink-3 line-through" : ""}>{f.description}</span>
              <span className="ml-auto text-[11px] text-ink-3"><CalendarClock className="mr-1 inline h-3 w-3" />{fmtDate(f.due_date)}</span>
            </li>))}</ul>
        )}
        {write && (
          <div className="mt-2 flex gap-2">
            <input type="date" className="input !w-40" aria-label="Fecha de seguimiento" value={fu.due_date} onChange={(e) => setFu({ ...fu, due_date: e.target.value })} />
            <input className="input" placeholder="Próxima acción" aria-label="Próxima acción" value={fu.description} onChange={(e) => setFu({ ...fu, description: e.target.value })} />
            <Button size="sm" disabled={!fu.due_date || fu.description.trim().length < 2}
              onClick={() => run(async () => { await api.post(`/companies/${companyId}/followups`, fu); setFu({ due_date: "", description: "" }); })}>Programar</Button>
          </div>
        )}
      </section>

      <section>
        <h3 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Documentos adjuntos</h3>
        {data.attachments.length === 0 ? <p className="text-[13px] text-ink-3">Sin adjuntos.</p> : (
          <ul className="space-y-1">{data.attachments.map((a) => (
            <li key={a.id}><button className="inline-flex items-center gap-1.5 text-[13px] text-brand hover:underline" onClick={() => download(a.id, a.filename)}><Paperclip className="h-3.5 w-3.5" />{a.filename}</button> <span className="text-[11px] text-ink-3">{(a.size_bytes / 1024).toFixed(0)} KB · {fmtDate(a.created_at)}</span></li>))}</ul>
        )}
        {write && (
          <label className="mt-2 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-line-strong px-2.5 py-1 text-[12px] hover:bg-surface-2">
            <Paperclip className="h-3.5 w-3.5" /> Adjuntar archivo
            <input type="file" className="sr-only" onChange={(e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              const fd = new FormData();
              fd.append("file", f);
              run(() => api.post(`/companies/${companyId}/attachments`, fd));
              e.target.value = "";
            }} />
          </label>
        )}
      </section>
      {data.contacts.length + data.interactions.length === 0 && !write && <Empty title="Sin registros de CRM" />}
    </div>
  );
}
