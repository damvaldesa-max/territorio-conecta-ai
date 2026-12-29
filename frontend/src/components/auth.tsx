"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, getToken, setToken, type User } from "@/lib/api";
import { Spinner } from "./ui";

type Ctx = { user: User; can: (perm: string) => boolean; logout: () => void };
const AuthCtx = createContext<Ctx | null>(null);

export function useAuth() {
  const c = useContext(AuthCtx);
  if (!c) throw new Error("useAuth fuera de AuthProvider");
  return c;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    api.get<User>("/auth/me").then(setUser).catch(() => router.replace("/login"));
  }, [router]);

  const logout = useCallback(() => {
    setToken(null);
    router.replace("/login");
  }, [router]);

  if (!user) return <div className="grid min-h-screen place-items-center"><Spinner label="Verificando sesión…" /></div>;
  const can = (p: string) => !!user.permissions?.includes(p);
  return <AuthCtx.Provider value={{ user, can, logout }}>{children}</AuthCtx.Provider>;
}
