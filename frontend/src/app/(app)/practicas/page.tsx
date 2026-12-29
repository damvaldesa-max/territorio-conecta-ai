"use client";

import { useEffect, useState } from "react";
import { OpportunityCard } from "@/components/company/Propuestas";
import { Alert, Empty, PageHeader, Spinner } from "@/components/ui";
import { api, qs, type CareerBrief, type Opportunity } from "@/lib/api";

export default function Practicas() {
  const [careers, setCareers] = useState<CareerBrief[]>([]);
  const [careerId, setCareerId] = useState("");
  const [items, setItems] = useState<Opportunity[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [key, setKey] = useState(0);

  useEffect(() => { api.get<CareerBrief[]>("/curriculum/careers").then(setCareers).catch(() => {}); }, []);
  useEffect(() => {
    api.get<Opportunity[]>(`/opportunities${qs({ stage: "practica", career_id: careerId })}`).then(setItems).catch((e) => setErr(e.message));
  }, [careerId, key]);

  return (
    <div className="mx-auto max-w-5xl p-6">
      <PageHeader title="Prácticas profesionales" subtitle="Oportunidades de práctica sugeridas según compatibilidad curricular" />
      <div className="mb-4 flex gap-2">
        <select aria-label="Carrera" className="input !h-8 !w-auto text-[12px]" value={careerId} onChange={(e) => setCareerId(e.target.value)}>
          <option value="">Todas las carreras</option>{careers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </div>
      <Alert tone="info">Son oportunidades potenciales: la disponibilidad real de cupos debe confirmarse con cada empresa.</Alert>
      {err && <Alert tone="danger">{err}</Alert>}
      <div className="mt-4 space-y-2">
        {!items ? <Spinner /> : items.length === 0 ? <Empty title="Sin prácticas sugeridas">Genera propuestas desde la ficha de una empresa con compatibilidad suficiente.</Empty>
          : items.map((o) => <OpportunityCard key={o.id} o={o} onChanged={() => setKey((k) => k + 1)} />)}
      </div>
    </div>
  );
}
