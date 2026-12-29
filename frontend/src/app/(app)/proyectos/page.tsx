"use client";

import { ChallengeBoard } from "@/components/ChallengeBoard";
import { PageHeader } from "@/components/ui";

const STATES = ["aprobado", "en_contacto", "en_negociacion", "en_ejecucion", "finalizado"];

export default function Proyectos() {
  return (
    <div className="mx-auto max-w-6xl p-6">
      <PageHeader title="Proyectos de vinculación" subtitle="Desafíos aprobados y en curso con empresas del territorio" />
      <ChallengeBoard statuses={STATES} emptyText="Cuando un desafío del banco sea aprobado aparecerá aquí para su seguimiento." />
    </div>
  );
}
