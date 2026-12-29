"use client";

import { Menu } from "lucide-react";
import { useState } from "react";
import { AuthProvider } from "@/components/auth";
import { Sidebar } from "@/components/Sidebar";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <AuthProvider>
      <div className="flex h-screen overflow-hidden">
        <Sidebar open={open} onClose={() => setOpen(false)} />
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-12 items-center gap-3 border-b border-line bg-surface px-4 lg:hidden">
            <button onClick={() => setOpen(true)} aria-label="Abrir menú" className="rounded-md p-1.5 hover:bg-surface-2"><Menu className="h-5 w-5" /></button>
            <span className="font-semibold">Territorio Conecta AI</span>
          </header>
          <main className="scroll-thin min-h-0 flex-1 overflow-y-auto">{children}</main>
        </div>
      </div>
    </AuthProvider>
  );
}
