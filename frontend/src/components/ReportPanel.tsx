"use client";

import { Download, Eye, FileText } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Analysis } from "@/lib/api";
import { useAuth } from "./auth";
import { Alert, Badge, Button, Empty, ScoreBar, scoreTone } from "./ui";

export async function downloadBlob(path: string, filename: string) {
  const blob = await api.blob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function ReportPanel({ companyId, refreshKey = 0 }: { companyId: number | null; refreshKey?: number }) {
  const { can } = useAuth();
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  useEffect(() => {
    setAnalyses([]);
    if (companyId) api.get<Analysis[]>(`/companies/${companyId}/analysis`).then(setAnalyses).catch(() => setAnalyses([]));
  }, [companyId, refreshKey]);
  const [preview, setPreview] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "danger" | "brand"; text: string } | null>(null);

  useEffect(() => {
    setPreview((p) => {
      if (p) URL.revokeObjectURL(p);
      return null;
    });
    setMsg(null);
  }, [companyId]);

  if (!companyId) return <div className="p-4"><Empty title="Informe">Selecciona una empresa para ver el resumen y generar su informe PDF.</Empty></div>;

  async function showPreview() {
    setBusy("preview");
    setMsg(null);
    try {
      const blob = await api.blob(`/reports/preview/${companyId}`);
      setPreview(URL.createObjectURL(blob));
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  async function generate() {
    setBusy("gen");
    setMsg(null);
    try {
      const r = await api.post<{ id: number; code: string }>(`/reports/${companyId}`);
      await downloadBlob(`/reports/${r.id}/file`, `${r.code}.pdf`);
      setMsg({ tone: "brand", text: `Informe ${r.code} generado y registrado.` });
    } catch (e) {
      setMsg({ tone: "danger", text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-3 overflow-y-auto p-4">
      <h2 className="text-[13px] font-semibold">Resumen de compatibilidad</h2>
      {analyses.length === 0 ? (
        <p className="text-[12px] text-ink-3">Aún sin análisis. Usa «Analizar empresa» en el panel central.</p>
      ) : (
        <ul className="space-y-2">
          {analyses.slice(0, 6).map((a) => (
            <li key={a.id} className="text-[12px]">
              <div className="mb-1 flex items-center justify-between gap-2">
                <span className="truncate">{a.career_name}</span>
                <Badge tone={scoreTone(a.score)}>{a.score.toFixed(0)}%</Badge>
              </div>
              <ScoreBar value={a.score} />
            </li>
          ))}
        </ul>
      )}
      <p className="text-[11px] text-ink-3">El porcentaje expresa compatibilidad curricular ponderada, no una necesidad declarada por la empresa.</p>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" loading={busy === "preview"} onClick={showPreview}><Eye className="h-3.5 w-3.5" /> Vista previa</Button>
        {can("reports.generate") && <Button size="sm" variant="primary" loading={busy === "gen"} onClick={generate}><Download className="h-3.5 w-3.5" /> Generar PDF</Button>}
      </div>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      {preview ? (
        <iframe title="Vista previa del informe" src={preview} className="min-h-[420px] w-full flex-1 rounded-lg border border-line bg-white" />
      ) : (
        <div className="grid flex-1 place-items-center rounded-lg border border-dashed border-line-strong p-6 text-center text-[12px] text-ink-3">
          <div><FileText className="mx-auto mb-2 h-6 w-6" />Portada + 9 secciones: datos, fuentes, diagnóstico, compatibilidad, propuestas, prácticas, limitaciones y próximos pasos.</div>
        </div>
      )}
    </div>
  );
}
