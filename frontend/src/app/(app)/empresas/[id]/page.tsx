"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { CompanyPanel } from "@/components/company/CompanyPanel";
import { ReportPanel } from "@/components/ReportPanel";

export default function EmpresaDetalle() {
  const { id } = useParams<{ id: string }>();
  const cid = Number(id);
  const [key, setKey] = useState(0);
  return (
    <div className="grid lg:h-full lg:grid-cols-[1fr_360px]">
      <div className="flex min-h-0 flex-col bg-surface">
        <Link href="/empresas" className="flex items-center gap-1 border-b border-line px-4 py-2 text-[12px] text-ink-2 hover:text-ink"><ArrowLeft className="h-3.5 w-3.5" /> Empresas</Link>
        <div className="min-h-0 flex-1"><CompanyPanel id={cid} standalone onUpdated={() => setKey((k) => k + 1)} /></div>
      </div>
      <aside className="min-h-0 border-l border-line bg-surface"><ReportPanel companyId={cid} refreshKey={key} /></aside>
    </div>
  );
}
