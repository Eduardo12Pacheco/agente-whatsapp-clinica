/**
 * Every user-visible string of the console lives here (Spanish, Ecuador).
 * Components reference keys; the no-inline-strings test forbids literals elsewhere.
 */
export const esEC = {
  "app.name": "Ceibo Dental",
  "app.product": "Recepción WhatsApp",
  "app.demo": "Demo",
  "app.footer": "Clínica ficticia con datos sintéticos — demostración de portafolio.",
  "app.unknownUser": "Operador",
  "app.logoAlt": "Logotipo de Clínica Dental Ceibo",

  "common.loading": "Cargando…",
  "common.retry": "Reintentar",
  "common.cancel": "Cancelar",
  "common.confirm": "Confirmar",
  "common.save": "Guardar",
  "common.close": "Cerrar",
  "common.search": "Buscar…",
  "common.all": "Todas",
  "common.actions": "Acciones",
  "common.error": "Ocurrió un error. Intente nuevamente.",
  "common.empty": "No hay datos para mostrar.",
  "common.soon": "Próximamente",
  "common.copy": "Copiar",
  "common.copied": "Copiado",
  "common.open": "Abrir",
  "common.dismiss": "Descartar",

  "nav.label": "Navegación principal",
  "nav.bandeja": "Bandeja",
  "nav.simulador": "Simulador",
  "nav.aprobaciones": "Aprobaciones",
  "nav.pacientes": "Pacientes",
  "nav.agenda": "Agenda",
  "nav.auditoria": "Auditoría",
  "nav.trazas": "Trazas",
  "nav.evaluacion": "Evaluación",
  "nav.ajustes": "Ajustes",
  "nav.expand": "Expandir navegación",
  "nav.collapse": "Contraer navegación",

  "topbar.search": "Buscar… Ctrl K",
  "topbar.searchLabel": "Abrir la paleta de comandos",
  "topbar.theme": "Cambiar tema",
  "topbar.userMenu": "Menú del usuario",
  "topbar.logout": "Cerrar sesión",
  "topbar.modelUnavailable": "Modelo no disponible",
  "topbar.modelUnavailableHint": "Revise la configuración del modelo en Ajustes.",
  "topbar.modelLabel": "{provider} · {model}",
  "topbar.demoClock": "Reloj de demostración: {time}",
  "topbar.role.recepcion": "Recepción",
  "topbar.role.clinician": "Clínico",
  "topbar.role.admin": "Administrador",

  "theme.light": "Claro",
  "theme.dark": "Oscuro",
  "theme.switchToLight": "Usar tema claro",
  "theme.switchToDark": "Usar tema oscuro",

  "login.title": "Ingresar a la consola",
  "login.username": "Usuario",
  "login.password": "Contraseña",
  "login.submit": "Ingresar",
  "login.submitting": "Ingresando…",
  "login.demoHint": "Usuarios de demo: ver `clinic-wa seed --demo-users`",
  "login.error": "Usuario o contraseña incorrectos.",
  "login.rateLimited": "Demasiados intentos. Espere un momento antes de reintentar.",
  "login.networkError": "No se pudo conectar con el servidor local.",

  "command.title": "Paleta de comandos",
  "command.placeholder": "Buscar pantallas y acciones…",
  "command.navigation": "Navegación",
  "command.actions": "Acciones",
  "command.toggleTheme": "Cambiar tema",
  "command.logout": "Cerrar sesión",
  "command.empty": "Sin resultados.",

  "badge.status.bot": "Agente",
  "badge.status.human": "Humano",
  "badge.status.pending_approval": "Aprobación",
  "badge.status.locked": "Bloqueado",
  "badge.status.closed": "Cerrado",
  "badge.risk.low": "Riesgo bajo",
  "badge.risk.medium": "Riesgo medio",
  "badge.risk.high": "Riesgo alto",
  "badge.classification.P0": "P0 Público",
  "badge.classification.P1": "P1 Contacto",
  "badge.classification.P2": "P2 Citas",
  "badge.classification.P3": "P3 Clínico",
  "badge.classification.P4": "P4 Interno",
  "badge.verified": "Verificado",
  "badge.unverified": "Sin verificar",
  "badge.locked": "Bloqueado",

  "table.empty": "No hay resultados.",

  "chat.agent": "Agente",
  "chat.operator": "Recepción",
  "chat.patient": "Paciente",
  "chat.system": "Evento del sistema",
  "chat.details": "Ver detalles",
  "chat.hideDetails": "Ocultar detalles",
  "chat.voice": "Nota de voz",

  "composer.placeholder": "Escriba un mensaje…",
  "composer.send": "Enviar mensaje",
  "composer.attach": "Adjuntar",
  "composer.quickReplies": "Respuestas rápidas",

  "error.title": "No se pudo cargar la información.",
  "error.offlineTitle": "Modelo no disponible",
  "error.offlineBody":
    "El modelo de lenguaje no responde. La consola funciona, pero el agente no puede generar respuestas.",
  "error.offlineLink": "Ir a Ajustes",
  "error.notFoundTitle": "Página no encontrada",
  "error.notFoundBody": "La ruta solicitada no existe.",
  "error.backHome": "Volver a la bandeja",

  "skeleton.loading": "Cargando contenido",

  "pages.bandeja.title": "Bandeja",
  "pages.simulador.title": "Simulador de WhatsApp",
  "pages.aprobaciones.title": "Aprobaciones",
  "pages.pacientes.title": "Pacientes",
  "pages.agenda.title": "Agenda",
  "pages.auditoria.title": "Auditoría",
  "pages.trazas.title": "Trazas",
  "pages.evaluacion.title": "Evaluación",
  "pages.ajustes.title": "Ajustes",
  "pages.placeholder": "Esta pantalla se implementa en una tarea posterior.",

  "drawer.close": "Cerrar panel",
  "dialog.close": "Cerrar diálogo",

  "trace.duration": "{ms} ms",
  "trace.json": "JSON",

  "clock.label": "Reloj",
  "clock.mode.system": "Sistema",
  "clock.mode.demo": "Demo",
  "clock.mode.frozen": "Congelado",
} as const;

export type I18nKey = keyof typeof esEC;

export type I18nVars = Record<string, string | number>;

/** Translate a key and interpolate `{name}` placeholders. */
export function t(key: I18nKey, vars: I18nVars = {}): string {
  let text: string = esEC[key];
  for (const [name, value] of Object.entries(vars)) {
    text = text.replaceAll(`{${name}}`, String(value));
  }
  return text;
}

export const MONTHS_SHORT = [
  "ene",
  "feb",
  "mar",
  "abr",
  "may",
  "jun",
  "jul",
  "ago",
  "sep",
  "oct",
  "nov",
  "dic",
] as const;

export const DAYS_SHORT = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"] as const;

export const DAYS_LONG = [
  "lunes",
  "martes",
  "miércoles",
  "jueves",
  "viernes",
  "sábado",
  "domingo",
] as const;

export const ROLES = {
  recepcion: "topbar.role.recepcion",
  clinician: "topbar.role.clinician",
  admin: "topbar.role.admin",
} as const;
