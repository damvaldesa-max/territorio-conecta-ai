"use client";

import { CheckCircle2, FileUp, RefreshCw, Search, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/auth";
import { Alert, Badge, Button, Card, cx, Empty, PageHeader, Spinner } from "@/components/ui";
import { api, type CareerBrief } from "@/lib/api";
import { fmtDate } from "@/lib/labels";

type Doc = {
  id: number; filename: string; size_bytes: number; doc_type: string | null; status: string; pages: number | null;
  extraction_method: string | null; error: string | null; is_demo: boolean; created_at: string;
  extraction?: { doc_type: string; school: string | null; warnings: string[]; careers: { name: string; total_semesters: number | null; competencies: unknown[]; subjects: { name: string; semester: number | null; outcomes: string[] }[] }[] } | null;
  text_preview?: string;
};
type Tree = { id: number | null; name: string; is_demo: boolean; schools: { id: number | null; name: string; careers: CareerBrief[] }[] }[];
type CareerDetail = CareerBrief & {
  graduate_profile: string | null; practice_requirements: string | null;
  competencies: { id: number; code: string | null; text: string; kind: string }[];
  semesters: { semester: number | null; subjects: { id: number; name: string; code: string | null; units: { id: number; name: string }[]; outcomes: { id: number; text: string; bloom_level: number | null }[]; competency_codes: string[] }[] }[];
};
type Hit = { text: string; page?: number | null; filename?: string | null; subject?: string | null; career?: string | null; similarity: number; type?: string };

const STATUS: Record<string, [string, "brand" | "warn" | "danger" | "neutral" | "info"]> = {
  procesando: ["Procesando", "info"], en_revision: ["En revisión", "warn"], aprobado: ["Aprobado", "brand"],
  rechazado: ["Rechazado", "neutral"], error: ["Error", "danger"], pendiente: ["Pendiente", "neutral"],
};

function Documents() {
  const { can } = useAuth();
  const manage = can("curriculum.manage");
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [sel, setSel] = useState<Doc | null>(null);
  const [json, setJson] = useState("");
  const [method, setMethod] = useState("auto");
  const [msg, setMsg] = useState<{ tone: "brand" | "danger" | "warn"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => api.get<Doc[]>("/curriculum/documents").then(setDocs).catch((e) => setMsg({ tone: "danger", text: e.message })), []);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!docs?.some((d) => d.status === "procesando")) return;
    const t = setInterval(load, 2500);
    return () => clearInterval(t);
  }, [docs, load]);

  async function open(id: number) {
    const d = await api.get<Doc>(`/curriculum/documents/${id}`);
    setSel(d);
    setJson(d.extraction ? JSON.stringify(d.extraction, null, 2) : "");
    setMsg(null);
  }

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setBusy("upload");
    setMsg(null);
    try {
      for (const f of Array.from(files)) {
        const fd = new FormData();
        fd.append("file", f);
        fd.append("method", method);
        await api.post("/curriculum/documents", fd);
      }
      setMsg({ tone: "brand", text: "Documento(s) recibido(s). Se procesan en segundo plano y quedan en revisión." });
      load();
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  async function act(kind: "save" | "approve" | "reject" | "process") {
    if (!sel) return;
    setBusy(kind);
    setMsg(null);
    try {
      if (kind === "save" || kind === "approve") {
        let parsed: unknown;
        try { parsed = JSON.parse(json); } catch { throw new Error("El JSON de la extracción no es válido"); }
        await api.put(`/curriculum/documents/${sel.id}/extraction`, { extraction: parsed });
      }
      if (kind === "approve") {
        const r = await api.post<{ summary: Record<string, unknown> }>(`/curriculum/documents/${sel.id}/approve`);
        setMsg({ tone: "brand", text: `Aprobado. ${Object.entries(r.summary).map(([k, v]) => `${k.replace(/_/g, " ")}: ${Array.isArray(v) ? v.join(", ") : String(v)}`).join(" · ")}` });
      } else if (kind === "reject") await api.post(`/curriculum/documents/${sel.id}/reject`);
      else if (kind === "process") await api.post(`/curriculum/documents/${sel.id}/process?method=${method}`);
      else setMsg({ tone: "brand", text: "Cambios guardados." });
      await open(sel.id);
      load();
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  const ex = sel?.extraction;
  return (
    <div className="grid gap-4 lg:grid-cols-[360px_1fr]">
      <div className="space-y-3">
        {manage && (
          <Card title="Cargar documentos">
            <label className="flex cursor-pointer flex-col items-center gap-1 rounded-lg border border-dashed border-line-strong p-5 text-center text-[12px] text-ink-2 hover:bg-surface-2">
              <FileUp className="h-5 w-5" /> {busy === "upload" ? "Subiendo…" : "PDF, DOCX, XLSX o CSV"}
              <input type="file" multiple accept=".pdf,.docx,.xlsx,.csv" className="sr-only" onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
            </label>
            <label className="mt-2 block"><span className="label">Método de extracción</span>
              <select className="input" value={method} onChange={(e) => setMethod(e.target.value)}>
                <option value="auto">Automático (IA si está configurada, si no reglas)</option><option value="reglas">Solo reglas</option><option value="ia">IA (requiere ANTHROPIC_API_KEY)</option>
              </select></label>
          </Card>
        )}
        <Card title="Documentos">
          {!docs ? <Spinner /> : docs.length === 0 ? <p className="text-[12px] text-ink-3">Sin documentos cargados.</p> : (
            <ul className="-mx-2 space-y-0.5">
              {docs.map((d) => (
                <li key={d.id}><button onClick={() => open(d.id)} className={cx("w-full rounded-md px-2 py-1.5 text-left hover:bg-surface-2", sel?.id === d.id && "bg-brand-soft/60")}>
                  <div className="flex items-center justify-between gap-2"><span className="truncate text-[13px]">{d.filename}</span><Badge tone={STATUS[d.status]?.[1] || "neutral"}>{STATUS[d.status]?.[0] || d.status}</Badge></div>
                  <div className="text-[11px] text-ink-3">{fmtDate(d.created_at)}{d.pages ? ` · ${d.pages} pág.` : ""}{d.extraction_method ? ` · ${d.extraction_method}` : ""}{d.is_demo ? " · DEMO" : ""}</div>
                </button></li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <div>
        {msg && <div className="mb-3"><Alert tone={msg.tone}>{msg.text}</Alert></div>}
        {!sel ? <Empty title="Revisión de documentos">Selecciona un documento para revisar su extracción antes de aprobarla. Solo la información aprobada se usa en los análisis.</Empty> : (
          <Card title={sel.filename} actions={<Badge tone={STATUS[sel.status]?.[1] || "neutral"}>{STATUS[sel.status]?.[0] || sel.status}</Badge>}>
            {sel.error && <Alert tone="danger">{sel.error}</Alert>}
            {ex && (
              <div className="mb-3 space-y-2 text-[13px]">
                <p className="text-ink-2">Tipo: <b className="font-medium text-ink">{ex.doc_type}</b>{ex.school ? ` · Escuela: ${ex.school}` : ""}</p>
                {ex.careers.map((c) => (
                  <div key={c.name} className="rounded-lg bg-surface-2 p-2.5">
                    <b className="font-medium">{c.name}</b> <span className="text-[12px] text-ink-2">· {c.total_semesters ?? "?"} semestres · {c.competencies.length} competencias · {c.subjects.length} asignaturas · {c.subjects.reduce((n, s) => n + s.outcomes.length, 0)} resultados de aprendizaje</span>
                  </div>
                ))}
                {ex.warnings.length > 0 && <Alert tone="warn"><ul className="list-disc pl-4">{ex.warnings.map((w) => <li key={w}>{w}</li>)}</ul></Alert>}
              </div>
            )}
            <div className="grid gap-3 xl:grid-cols-2">
              <div>
                <span className="label">Texto extraído (vista previa)</span>
                <pre className="scroll-thin h-80 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-surface-2 p-2 text-[11px]">{sel.text_preview || "—"}</pre>
              </div>
              <div>
                <span className="label">Extracción estructurada (editable)</span>
                <textarea aria-label="Extracción JSON" className="input h-80 font-mono !text-[11px]" value={json} readOnly={!manage || sel.status === "aprobado"} onChange={(e) => setJson(e.target.value)} />
              </div>
            </div>
            {manage && (
              <div className="mt-3 flex flex-wrap gap-2">
                {sel.status !== "aprobado" && ex && <>
                  <Button variant="primary" loading={busy === "approve"} onClick={() => act("approve")}><CheckCircle2 className="h-4 w-4" /> Aprobar e indexar</Button>
                  <Button loading={busy === "save"} onClick={() => act("save")}>Guardar correcciones</Button>
                </>}
                <Button loading={busy === "process"} onClick={() => act("process")}><RefreshCw className="h-4 w-4" /> Reprocesar</Button>
                {sel.status !== "aprobado" && <Button variant="danger" loading={busy === "reject"} onClick={() => act("reject")}><XCircle className="h-4 w-4" /> Rechazar</Button>}
              </div>
            )}
          </Card>
        )}
      </div>
    </div>
  );
}

function Structure() {
  const [tree, setTree] = useState<Tree | null>(null);
  const [career, setCareer] = useState<CareerDetail | null>(null);
  useEffect(() => { api.get<Tree>("/curriculum/tree").then(setTree).catch(() => setTree([])); }, []);
  if (!tree) return <Spinner />;
  if (tree.length === 0) return <Empty title="Sin estructura curricular">Carga y aprueba documentos curriculares, o carga la base DEMO desde Configuración.</Empty>;
  return (
    <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
      <Card title="Institución → Escuela → Carrera">
        {tree.map((i) => (
          <div key={i.id ?? "x"} className="mb-3">
            <div className="text-[13px] font-semibold">{i.name} {i.is_demo && <Badge tone="warn">DEMO</Badge>}</div>
            {i.schools.map((s) => (
              <div key={s.id ?? "y"} className="ml-3 mt-1">
                <div className="text-[12px] text-ink-2">{s.name}</div>
                {s.careers.map((c) => (
                  <button key={c.id} onClick={() => api.get<CareerDetail>(`/curriculum/careers/${c.id}`).then(setCareer)} className={cx("ml-3 block w-[calc(100%-12px)] rounded-md px-2 py-1 text-left text-[13px] hover:bg-surface-2", career?.id === c.id && "bg-brand-soft/60")}>
                    {c.name} <span className="text-[11px] text-ink-3">· {c.subjects} asig.{c.approved ? "" : " · no aprobada"}</span>
                  </button>
                ))}
              </div>
            ))}
          </div>
        ))}
      </Card>
      {!career ? <Empty title="Selecciona una carrera" /> : (
        <Card title={<>{career.name} {career.is_demo && <Badge tone="warn">DEMO</Badge>}</>}>
          {career.graduate_profile && <p className="mb-3 text-[13px] text-ink-2"><b className="font-medium text-ink">Perfil de egreso:</b> {career.graduate_profile}</p>}
          <h3 className="mb-1 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Competencias</h3>
          <ul className="mb-4 space-y-1 text-[12px]">{career.competencies.map((k) => <li key={k.id}><b className="font-medium">{k.code}</b> {k.text} <span className="text-ink-3">({k.kind})</span></li>)}</ul>
          <h3 className="mb-1 text-[12px] font-semibold uppercase tracking-wide text-ink-3">Semestre → Asignatura → Unidad → Resultado de aprendizaje</h3>
          <div className="space-y-3">
            {career.semesters.map((s) => (
              <div key={s.semester ?? 0}>
                <div className="text-[13px] font-medium">{s.semester ? `Semestre ${s.semester}` : "Sin semestre"}</div>
                <ul className="ml-3 mt-1 space-y-1.5">
                  {s.subjects.map((sub) => (
                    <li key={sub.id} className="text-[12px]">
                      <details>
                        <summary className="cursor-pointer">{sub.name}{sub.code ? ` (${sub.code})` : ""} <span className="text-ink-3">· {sub.outcomes.length} RA{sub.competency_codes.length ? ` · ${sub.competency_codes.join(", ")}` : ""}</span></summary>
                        {sub.units.length > 0 && <p className="ml-4 mt-1 text-ink-2">Unidades: {sub.units.map((u) => u.name).join(" · ")}</p>}
                        <ul className="ml-8 mt-1 list-disc">{sub.outcomes.map((o) => <li key={o.id}>{o.text}{o.bloom_level ? <span className="text-ink-3"> (Bloom {o.bloom_level})</span> : null}</li>)}</ul>
                      </details>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

function SemanticSearch() {
  const [q, setQ] = useState("");
  const [careers, setCareers] = useState<CareerBrief[]>([]);
  const [careerId, setCareerId] = useState("");
  const [res, setRes] = useState<{ answer: string | null; mode: string; note?: string; citations?: string[]; context: Hit[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.get<CareerBrief[]>("/curriculum/careers").then(setCareers).catch(() => {}); }, []);
  async function go() {
    if (q.trim().length < 3) return;
    setBusy(true);
    setErr(null);
    try {
      setRes(await api.post("/curriculum/ask", { query: q, career_id: careerId ? Number(careerId) : null, limit: 8 }));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <input className="input !w-auto flex-1" placeholder="¿Qué asignaturas abordan gestión de inventarios?" aria-label="Consulta" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && go()} />
        <select aria-label="Carrera" className="input !w-auto" value={careerId} onChange={(e) => setCareerId(e.target.value)}>
          <option value="">Todas las carreras</option>{careers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <Button variant="primary" loading={busy} onClick={go}><Search className="h-4 w-4" /> Buscar</Button>
      </div>
      {err && <Alert tone="danger">{err}</Alert>}
      {res && (
        <>
          {res.answer ? <Card title="Respuesta (IA, basada solo en los fragmentos citados)"><p className="whitespace-pre-line text-[13px]">{res.answer}</p></Card>
            : res.note && <Alert tone="info">{res.note}</Alert>}
          {res.context.length === 0 ? <Empty title="Sin coincidencias" /> : (
            <ul className="space-y-2">
              {res.context.map((h, i) => (
                <li key={i} className="rounded-lg border border-line bg-surface p-3 text-[13px]">
                  <div className="mb-1 flex flex-wrap items-center gap-1.5 text-[11px] text-ink-3">
                    <Badge>[{i + 1}]</Badge>{h.type === "resultado_aprendizaje" ? "Resultado de aprendizaje" : "Fragmento"}
                    {h.filename && ` · ${h.filename}`}{h.page ? ` · p. ${h.page}` : ""}{h.subject && ` · ${h.subject}`}{h.career && ` · ${h.career}`}
                    <span className="ml-auto">similitud {h.similarity.toFixed(2)}</span>
                  </div>
                  <p className="line-clamp-4">{h.text}</p>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

export default function Curricular() {
  const [tab, setTab] = useState<"docs" | "tree" | "search">("docs");
  return (
    <div className="mx-auto max-w-7xl p-6">
      <PageHeader title="Gestión curricular" subtitle="Documentos, estructura curricular y búsqueda semántica con referencias a la fuente" />
      <div className="mb-4 flex gap-1 border-b border-line" role="tablist">
        {([["docs", "Documentos y revisión"], ["tree", "Estructura curricular"], ["search", "Búsqueda semántica"]] as const).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cx("border-b-2 px-3 py-2 text-[13px]", tab === k ? "border-brand font-medium" : "border-transparent text-ink-2")}>{l}</button>
        ))}
      </div>
      {tab === "docs" && <Documents />}
      {tab === "tree" && <Structure />}
      {tab === "search" && <SemanticSearch />}
    </div>
  );
}
