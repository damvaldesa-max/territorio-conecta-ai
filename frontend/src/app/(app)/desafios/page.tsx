"use client";

import { ChallengeBoard } from "@/components/ChallengeBoard";
import { PageHeader } from "@/components/ui";

export default function Desafios() {
  return (
    <div className="mx-auto max-w-6xl p-6">
      <PageHeader title="Banco de desafíos" subtitle="Problemáticas empresariales vinculables a carreras, semestres y asignaturas" />
      <ChallengeBoard emptyText="Agrega desafíos desde la pestaña «Propuestas» de una empresa." />
    </div>
  );
}
