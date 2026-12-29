"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { downloadBlob } from "@/components/ReportPanel";
import { Alert, Button, Empty, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/labels";

type Rep = { id: number; code: string; company_id: number; company_name: string; created_at: string };

export default function Informes() {
  const [items, setItems] = useState<Rep[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.get<Rep[]>("/reports").then(setItems).catch((e) => setErr(e.message)); }, []);
  return (
    <div className="mx-auto max-w-5xl p-6">
      <PageHeader title="Informes" subtitle="Informes PDF generados por empresa (portada + 9 secciones)" />
      {err && <Alert tone="danger">{err}</Alert>}
      {!items ? <Spinner /> : items.length === 0 ? (
        <Empty title="Sin informes" action={<Link href="/empresas"><Button variant="primary">Ir a empresas</Button></Link>}>Genera un informe desde la ficha de una empresa o desde el explorador.</Empty>
      ) : (
        <div className="overflow-hidden rounded-xl border border-line bg-surface">
          <table className="w-full text-[13px]">
            <thead className="bg-surface-2 text-left text-[12px] text-ink-2"><tr><th className="px-3 py-2 font-medium">Código</th><th className="px-3 font-medium">Empresa</th><th className="px-3 font-medium">Fecha</th><th className="px-3" /></tr></thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="px-3 py-2 font-mono text-[12px]">{r.code}</td>
                  <td className="px-3"><Link href={`/empresas/${r.company_id}`} className="hover:text-brand">{r.company_name}</Link></td>
                  <td className="px-3">{fmtDate(r.created_at)}</td>
                  <td className="px-3 text-right"><Button size="sm" onClick={() => downloadBlob(`/reports/${r.id}/file`, `${r.code}.pdf`).catch((e) => setErr(e.message))}><Download className="h-3.5 w-3.5" /> PDF</Button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
