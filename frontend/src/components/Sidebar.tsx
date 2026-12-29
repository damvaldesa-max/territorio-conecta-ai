"use client";

import {
  BarChart3, Briefcase, Building2, FileText, FolderKanban, GraduationCap, LayoutDashboard, Lightbulb, LogOut,
  Map, MapPin, Moon, Settings, Sun,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ROLES } from "@/lib/labels";
import { useAuth } from "./auth";
import { cx } from "./ui";

const NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/explorador", label: "Explorador territorial", icon: Map },
  { href: "/empresas", label: "Empresas", icon: Building2 },
  { href: "/compatibilidad", label: "Análisis de compatibilidad", icon: BarChart3 },
  { href: "/desafios", label: "Banco de desafíos", icon: Lightbulb },
  { href: "/curricular", label: "Gestión curricular", icon: GraduationCap },
  { href: "/proyectos", label: "Proyectos de vinculación", icon: FolderKanban },
  { href: "/practicas", label: "Prácticas profesionales", icon: Briefcase },
  { href: "/informes", label: "Informes", icon: FileText },
  { href: "/configuracion", label: "Configuración", icon: Settings },
];

export function ThemeToggle() {
  const [theme, setTheme] = useState<string>("light");
  useEffect(() => setTheme(document.documentElement.dataset.theme || "light"), []);
  const toggle = () => {
    const t = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = t;
    try { localStorage.setItem("tca_theme", t); } catch { /* sin almacenamiento */ }
    setTheme(t);
  };
  return (
    <button onClick={toggle} aria-label={theme === "dark" ? "Activar modo claro" : "Activar modo oscuro"}
      className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] text-nav-ink hover:bg-white/5">
      {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
      <span>{theme === "dark" ? "Modo claro" : "Modo oscuro"}</span>
    </button>
  );
}

export function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const path = usePathname();
  const { user, logout } = useAuth();
  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={onClose} aria-hidden />}
      <aside className={cx("fixed inset-y-0 left-0 z-40 flex w-60 flex-col bg-nav px-3 py-4 transition-transform lg:static lg:translate-x-0",
        open ? "translate-x-0" : "-translate-x-full")}>
        <Link href="/" className="mb-6 flex items-center gap-2.5 px-2" onClick={onClose}>
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-[#1f6f50] text-white"><MapPin className="h-4 w-4" /></span>
          <span className="leading-tight">
            <span className="block text-[14px] font-semibold text-white">Territorio Conecta</span>
            <span className="block text-[11px] text-nav-ink">Vinculación con el medio</span>
          </span>
        </Link>
        <nav className="flex-1 space-y-0.5" aria-label="Navegación principal">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link key={href} href={href} onClick={onClose} aria-current={active ? "page" : undefined}
                className={cx("flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors",
                  active ? "bg-[#1f6f50] font-medium text-white" : "text-nav-ink hover:bg-white/5 hover:text-white")}>
                <Icon className="h-4 w-4 shrink-0" aria-hidden />{label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-4 space-y-1 border-t border-white/10 pt-3">
          <ThemeToggle />
          <div className="px-2.5 py-1.5">
            <div className="truncate text-[13px] font-medium text-white">{user.full_name}</div>
            <div className="text-[11px] text-nav-ink">{ROLES[user.role] || user.role}</div>
          </div>
          <button onClick={logout} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] text-nav-ink hover:bg-white/5">
            <LogOut className="h-4 w-4" /> Cerrar sesión
          </button>
        </div>
      </aside>
    </>
  );
}
