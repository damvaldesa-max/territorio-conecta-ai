"use client";

import { Eye, EyeOff, MapPin } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Alert, Button } from "@/components/ui";
import { api, setToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email || !password) return setError("Ingresa tu correo y contraseña");
    setLoading(true);
    try {
      const body = new URLSearchParams({ username: email, password });
      const r = await api.post<{ access_token: string }>("/auth/login", body);
      setToken(r.access_token);
      router.replace("/");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="hidden flex-col justify-between bg-nav p-10 text-white lg:flex">
        <div className="flex items-center gap-2.5">
          <span className="grid h-9 w-9 place-items-center rounded-lg bg-[#1f6f50]"><MapPin className="h-4 w-4" /></span>
          <span className="text-[15px] font-semibold">Territorio Conecta AI</span>
        </div>
        <div className="max-w-md">
          <h1 className="text-[30px] font-semibold leading-tight tracking-tight">Inteligencia territorial aplicada a la educación superior</h1>
          <p className="mt-3 text-[14px] leading-relaxed text-nav-ink">
            Identifica organizaciones de tu territorio, cruza su realidad con los programas curriculares y transforma
            esa información en proyectos, asesorías y prácticas profesionales concretas.
          </p>
        </div>
        <p className="text-[12px] text-nav-ink">Toda inferencia se distingue de la información verificada.</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4" noValidate>
          <div>
            <h2 className="text-[20px] font-semibold">Ingresar</h2>
            <p className="text-[13px] text-ink-2">Usa tu cuenta institucional.</p>
          </div>
          <label className="block"><span className="label">Correo</span>
            <input className="input" type="email" autoComplete="username" value={email} onChange={(e) => { setEmail(e.target.value); setError(null); }} placeholder="nombre@institucion.cl" />
          </label>
          <label className="block"><span className="label">Contraseña</span>
            <span className="relative block">
              <input className="input pr-10" type={visible ? "text" : "password"} autoComplete="current-password" value={password} onChange={(e) => { setPassword(e.target.value); setError(null); }} />
              <button type="button" onClick={() => setVisible(!visible)} aria-label={visible ? "Ocultar contraseña" : "Mostrar contraseña"} className="absolute inset-y-0 right-0 grid w-10 place-items-center text-ink-2">
                {visible ? <EyeOff className="h-4 w-4" aria-hidden /> : <Eye className="h-4 w-4" aria-hidden />}
              </button>
            </span>
          </label>
          {error && <Alert tone="danger">{error}</Alert>}
          <Button variant="primary" className="w-full" loading={loading} type="submit">Ingresar</Button>
          <p className="text-[12.5px] text-ink-2">
            ¿No tienes tus datos de acceso? Si la app está instalada en tu computador, haz doble clic en <b>Ver-acceso.command</b>,
            en la carpeta del proyecto: muestra el correo y copia la contraseña. Si no, pídelos a quien administra la app.
          </p>
        </form>
      </div>
    </div>
  );
}
