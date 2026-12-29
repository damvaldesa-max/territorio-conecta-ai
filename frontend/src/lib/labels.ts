export const RUBROS: Record<string, string> = {
  comercio: "Comercio", alimentacion: "Alimentación y gastronomía", manufactura: "Industria y manufactura",
  construccion: "Construcción e inmobiliaria", transporte_logistica: "Transporte y logística", salud: "Salud",
  educacion: "Educación", servicios_profesionales: "Servicios profesionales", tecnologia: "Tecnología (TIC)",
  turismo: "Turismo y hotelería", finanzas: "Finanzas y seguros", automotriz: "Automotriz",
  agro: "Agro y agroindustria", energia_mineria: "Energía y minería", servicios_personales: "Servicios personales",
  otros: "Otros / sin clasificar",
};

export const SIZES: Record<string, string> = {
  micro: "Microempresa", pequena: "Pequeña", mediana: "Mediana", grande: "Grande", desconocido: "Tamaño desconocido",
};

export const LINKAGE: Record<string, string> = {
  identificada: "Identificada", contactada: "Contactada", en_conversacion: "En conversación", vinculada: "Vinculada",
  descartada: "Descartada",
};

export const VERIFICATION: Record<string, string> = {
  no_verificado: "No verificada", parcialmente_verificado: "Parcialmente verificada", verificado: "Verificada",
};

export const CLASSIFICATION: Record<string, string> = {
  necesidad_comprobada: "Necesidad comprobada", oportunidad_inferida: "Oportunidad inferida",
  pendiente_validacion: "Pendiente de validación",
};

export const AREAS: Record<string, string> = {
  administracion: "Administración", finanzas: "Finanzas", recursos_humanos: "Recursos humanos", marketing: "Marketing",
  ventas: "Ventas", logistica: "Logística", operaciones: "Operaciones", tecnologia: "Tecnología",
  ciberseguridad: "Ciberseguridad", automatizacion: "Automatización", produccion: "Producción",
  gestion_datos: "Gestión de datos", innovacion: "Innovación", sustentabilidad: "Sustentabilidad",
};

export const CATEGORIES: Record<string, string> = {
  proyecto_academico: "Proyecto académico", asesoria_tecnica: "Asesoría técnica", innovacion: "Proyecto de innovación",
  desarrollo_tecnologico: "Desarrollo tecnológico", automatizacion: "Automatización de procesos",
  transformacion_digital: "Transformación digital", investigacion_aplicada: "Investigación aplicada",
  practica_profesional: "Práctica profesional", proyecto_titulo: "Proyecto de título",
  desafio_interdisciplinario: "Desafío interdisciplinario", transferencia_tecnologica: "Transferencia tecnológica",
};

export const STAGES: Record<string, string> = {
  inicial: "Semestres iniciales", intermedio: "Semestres intermedios", avanzado: "Semestres avanzados", practica: "Práctica profesional",
};

export const CHALLENGE_STATUS: Record<string, string> = {
  detectado: "Detectado", pendiente_revision: "Pendiente de revisión", aprobado: "Aprobado",
  en_contacto: "En contacto con empresa", en_negociacion: "En negociación", en_ejecucion: "En ejecución",
  finalizado: "Finalizado", descartado: "Descartado",
};

export const SOURCES: Record<string, string> = {
  osm: "OpenStreetMap", google_places: "Google Places", sitio_web: "Sitio web oficial", sii_nomina: "SII – Nómina",
  registro_manual: "Registro manual", nominatim: "Nominatim",
};

export const ROLES: Record<string, string> = {
  administrador: "Administrador", coordinador: "Coordinador", docente: "Docente", lector: "Lector",
};

export const FIELD_LABELS: Record<string, string> = {
  name: "Nombre", legal_name: "Razón social", trade_name: "Nombre comercial", rut: "RUT", address: "Dirección",
  comuna: "Comuna", region: "Región", phone: "Teléfono", email: "Correo", website: "Sitio web", rubro: "Rubro",
  activity: "Actividad económica", products_services: "Productos y servicios", description: "Descripción",
  opening_hours: "Horario", size: "Tamaño", workers: "Trabajadores", activity_code: "Código de actividad",
};

export function fmtKm(m: number | null | undefined) {
  if (m == null) return "";
  return m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1).replace(".", ",")} km`;
}

export function fmtDate(s: string | null | undefined) {
  if (!s) return "—";
  return new Date(s).toLocaleDateString("es-CL", { day: "2-digit", month: "2-digit", year: "numeric" });
}
