"use client";

import { CheckCircle2, CircleDashed, KeyRound } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/auth";
import { Alert, Badge, Button, Card, cx, PageHeader, Spinner } from "@/components/ui";
import { api, type User } from "@/lib/api";
import { fmtDate, ROLES } from "@/lib/labels";

type Status = {
  app: string; environment: string; institution: string; database: string;
  connectors: { name: string; label: string; requires_key: boolean; configured: boolean; description: string; docs_url: string; env_var?: string }[];
  llm: { provider: string; model: string; configured: boolean };
  embeddings: { provider: string; dim: number; configured: boolean; note: string };
  webhook: { configured: boolean; events: string[] };
  roles: Record<string, string[]>;
};

function Ok({ on, children }: { on: boolean; children: React.ReactNode }) {
  return <span className={cx("inline-flex items-center gap-1 text-[12px]", on ? "text-brand-ink" : "text-ink-3")}>{on ? <CheckCircle2 className="h-3.5 w-3.5" /> : <CircleDashed className="h-3.5 w-3.5" />}{children}</span>;
}

function Integrations() {
  const [s, setS] = useState<Status | null>(null);
  useEffect(() => { api.get<Status>("/settings/status").then(setS).catch(() => {}); }, []);
  if (!s) return <Spinner />;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Fuentes de información">
        <ul className="space-y-2.5">
          {s.connectors.map((c) => (
            <li key={c.name} className="text-[13px]">
              <div className="flex items-center justify-between gap-2"><b className="font-medium">{c.label}</b><Ok on={c.configured}>{c.configured ? "Disponible" : "Requiere credencial"}</Ok></div>
              <p className="text-[12px] text-ink-2">{c.description}</p>
              {!c.configured && c.env_var && <p className="text-[11px] text-ink-3">Defina <code>{c.env_var}</code> en el archivo .env del backend.</p>}
            </li>
          ))}
        </ul>
      </Card>
      <div className="space-y-4">
        <Card title="Inteligencia artificial">
          <div className="space-y-2 text-[13px]">
            <div className="flex justify-between"><span>IA generativa ({s.llm.provider}, {s.llm.model})</span><Ok on={s.llm.configured}>{s.llm.configured ? "Configurada" : "Sin clave"}</Ok></div>
            {!s.llm.configured && <p className="text-[12px] text-ink-3">Sin ANTHROPIC_API_KEY la aplicación funciona con motores basados en reglas (diagnóstico, extracción curricular y propuestas).</p>}
            <div className="flex justify-between"><span>Embeddings ({s.embeddings.provider}, dim {s.embeddings.dim})</span><Ok on={s.embeddings.configured}>{s.embeddings.configured ? "Activo" : "Sin clave"}</Ok></div>
            <p className="text-[12px] text-ink-3">{s.embeddings.note}</p>
          </div>
        </Card>
        <Card title="Sistema">
          <div className="space-y-1.5 text-[13px]">
            <div className="flex justify-between"><span>Institución</span><span>{s.institution}</span></div>
            <div className="flex justify-between"><span>Entorno</span><span>{s.environment}</span></div>
            <div className="flex justify-between"><span>Base de datos</span><span>{s.database}</span></div>
            <div className="flex justify-between"><span>Webhook de automatizaciones</span><Ok on={s.webhook.configured}>{s.webhook.configured ? "Configurado" : "Opcional"}</Ok></div>
          </div>
        </Card>
      </div>
    </div>
  );
}

function Weights() {
  const { can } = useAuth();
  const [d, setD] = useState<{ weights: Record<string, number>; defaults: Record<string, number>; labels: Record<string, string> } | null>(null);
  const [w, setW] = useState<Record<string, number>>({});
  const [msg, setMsg] = useState<{ tone: "brand" | "danger"; text: string } | null>(null);
  useEffect(() => { api.get<NonNullable<typeof d>>("/settings/weights").then((r) => { setD(r); setW(r.weights); }).catch(() => {}); }, []);
  if (!d) return <Spinner />;
  const total = Object.values(w).reduce((a, b) => a + b, 0);
  async function save() {
    setMsg(null);
    try {
      const r = await api.put<{ note: string }>("/settings/weights", w);
      setMsg({ tone: "brand", text: r.note });
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    }
  }
  return (
    <Card title="Ponderación del motor de compatibilidad">
      <p className="mb-3 text-[12px] text-ink-2">Los pesos se normalizan sobre su suma. El puntaje final (0–100) es la suma ponderada de cada factor, que se muestra desglosado en cada análisis.</p>
      <div className="space-y-3">
        {Object.keys(d.defaults).map((k) => (
          <label key={k} className="block">
            <div className="flex justify-between text-[13px]"><span>{d.labels[k] || k}</span><span className="font-medium">{total > 0 ? Math.round(((w[k] || 0) / total) * 100) : 0}%</span></div>
            <input type="range" min={0} max={1} step={0.05} value={w[k] ?? 0} disabled={!can("settings.manage")} onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} className="w-full accent-[var(--brand)]" />
          </label>
        ))}
      </div>
      {msg && <div className="mt-3"><Alert tone={msg.tone}>{msg.text}</Alert></div>}
      {can("settings.manage") && <div className="mt-3 flex gap-2"><Button variant="primary" onClick={save}>Guardar pesos</Button><Button onClick={() => setW(d.defaults)}>Restablecer</Button></div>}
    </Card>
  );
}

function Users() {
  const [users, setUsers] = useState<User[]>([]);
  const [f, setF] = useState({ email: "", full_name: "", password: "", role: "lector" });
  const [msg, setMsg] = useState<{ tone: "brand" | "danger"; text: string } | null>(null);
  const load = useCallback(() => api.get<User[]>("/users").then(setUsers).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  async function create() {
    setMsg(null);
    try {
      await api.post("/users", f);
      setF({ email: "", full_name: "", password: "", role: "lector" });
      setMsg({ tone: "brand", text: "Usuario creado." });
      load();
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    }
  }
  async function patch(id: number, body: Record<string, unknown>) {
    try { await api.patch(`/users/${id}`, body); load(); } catch (e) { setMsg({ tone: "danger", text: (e as Error).message }); }
  }
  return (
    <Card title="Usuarios y roles">
      <table className="mb-4 w-full text-[13px]">
        <thead className="text-left text-[12px] text-ink-2"><tr><th className="py-1 font-medium">Nombre</th><th className="font-medium">Correo</th><th className="font-medium">Rol</th><th className="font-medium">Activo</th></tr></thead>
        <tbody>
          {users.map((u) => (
            <tr key={u.id} className="border-t border-line">
              <td className="py-1.5">{u.full_name}</td><td>{u.email}</td>
              <td><select aria-label={`Rol de ${u.full_name}`} className="input !h-7 !w-auto text-[12px]" value={u.role} onChange={(e) => patch(u.id, { role: e.target.value })}>{Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
              <td><input type="checkbox" aria-label={`Activo ${u.full_name}`} checked={u.is_active} onChange={(e) => patch(u.id, { is_active: e.target.checked })} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="grid gap-2 sm:grid-cols-5">
        <input className="input" placeholder="Nombre" aria-label="Nombre" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
        <input className="input" placeholder="Correo" aria-label="Correo" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        <input className="input" type="password" placeholder="Contraseña (mín. 8)" aria-label="Contraseña" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        <select className="input" aria-label="Rol" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <Button variant="primary" onClick={create}>Crear usuario</Button>
      </div>
      {msg && <div className="mt-3"><Alert tone={msg.tone}>{msg.text}</Alert></div>}
    </Card>
  );
}

function Demo() {
  const [msg, setMsg] = useState<string | null>(null);
  return (
    <Card title="Datos demostrativos">
      <p className="mb-3 text-[12px] text-ink-2">Carga 3 carreras de ejemplo marcadas como <Badge tone="warn">DEMO</Badge> para probar el motor sin documentos reales. No se crean empresas ficticias. Elimínelas antes de usar la plataforma en producción.</p>
      <div className="flex gap-2">
        <Button onClick={() => api.post<{ carreras_demo: number }>("/settings/demo").then((r) => setMsg(`Carreras DEMO disponibles: ${r.carreras_demo}`)).catch((e) => setMsg(e.message))}>Cargar DEMO</Button>
        <Button variant="danger" onClick={() => api.del<{ carreras_eliminadas: number }>("/settings/demo").then((r) => setMsg(`Carreras DEMO eliminadas: ${r.carreras_eliminadas}`)).catch((e) => setMsg(e.message))}>Eliminar DEMO</Button>
      </div>
      {msg && <p className="mt-2 text-[12px] text-ink-2">{msg}</p>}
    </Card>
  );
}

function Automations() {
  const [token, setToken] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  return (
    <Card title="Automatizaciones (n8n / Make) — opcional">
      <p className="mb-3 text-[12px] text-ink-2">La plataforma funciona sin automatizaciones. Para integrarlas, genere un token de servicio y use la API REST (ver docs/AUTOMATIZACIONES.md). Los eventos salientes se envían a <code>WEBHOOK_URL</code> firmados con HMAC.</p>
      <Button onClick={() => api.post<{ token: string }>("/automations/token?name=n8n").then((r) => setToken(r.token)).catch((e) => setErr(e.message))}><KeyRound className="h-4 w-4" /> Generar token de servicio</Button>
      {token && <div className="mt-3"><Alert tone="warn">Copie este token ahora y guárdelo como credencial en n8n; no se volverá a mostrar.</Alert><textarea readOnly aria-label="Token" className="input mt-2 h-20 font-mono !text-[11px]" value={token} /></div>}
      {err && <Alert tone="danger">{err}</Alert>}
    </Card>
  );
}

function Audit() {
  const [rows, setRows] = useState<{ id: number; user: string | null; action: string; entity: string | null; entity_id: string | null; created_at: string }[] | null>(null);
  useEffect(() => { api.get<NonNullable<typeof rows>>("/settings/audit?limit=200").then(setRows).catch(() => setRows([])); }, []);
  if (!rows) return <Spinner />;
  return (
    <Card title="Registro de auditoría">
      <div className="max-h-[480px] overflow-y-auto">
        <table className="w-full text-[12px]">
          <thead className="sticky top-0 bg-surface text-left text-ink-2"><tr><th className="py-1 font-medium">Fecha</th><th className="font-medium">Usuario</th><th className="font-medium">Acción</th><th className="font-medium">Entidad</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id} className="border-t border-line"><td className="py-1">{fmtDate(r.created_at)} {new Date(r.created_at).toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" })}</td><td>{r.user || "sistema"}</td><td className="font-mono">{r.action}</td><td>{r.entity}{r.entity_id ? ` #${r.entity_id}` : ""}</td></tr>
          ))}</tbody>
        </table>
      </div>
    </Card>
  );
}

export default function Configuracion() {
  const { can } = useAuth();
  const admin = can("users.manage");
  const tabs = [["int", "Integraciones"], ["pesos", "Ponderación"], ...(admin ? [["users", "Usuarios"], ["demo", "Datos y automatizaciones"], ["audit", "Auditoría"]] : [])] as [string, string][];
  const [tab, setTab] = useState("int");
  return (
    <div className="mx-auto max-w-6xl p-6">
      <PageHeader title="Configuración" subtitle="Estado de integraciones, ponderaciones, usuarios y auditoría" />
      <div className="mb-4 flex gap-1 overflow-x-auto border-b border-line" role="tablist">
        {tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cx("whitespace-nowrap border-b-2 px-3 py-2 text-[13px]", tab === k ? "border-brand font-medium" : "border-transparent text-ink-2")}>{l}</button>)}
      </div>
      {tab === "int" && <Integrations />}
      {tab === "pesos" && <Weights />}
      {tab === "users" && <Users />}
      {tab === "demo" && <div className="grid gap-4 lg:grid-cols-2"><Demo /><Automations /></div>}
      {tab === "audit" && <Audit />}
    </div>
  );
}
