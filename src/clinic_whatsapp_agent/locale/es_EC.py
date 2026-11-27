"""Spanish (Ecuador) user-facing strings (D36).

Every Spanish literal that reaches a patient or operator lives here; the rest of
``src/`` keeps English code and identifiers. Policy sentences are byte-identical
to ``sample_data/facts.yaml`` and a test compares them.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["MSG", "Msg"]

_PRIVACY = (
    "Sus datos se tratan conforme a la Ley Orgánica de Protección de Datos "
    "Personales del Ecuador (LOPDP). Puede solicitar acceso, rectificación o "
    "eliminación escribiendo a privacidad@ceibo-dental.example."
)
_MEDICAL = (
    "No podemos dar diagnósticos ni indicaciones médicas por este canal. Le "
    "recomendamos agendar una valoración con nuestros especialistas."
)
_EMERGENCY = (
    "Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los "
    "dientes, llame de inmediato a nuestra línea de emergencias "
    "+593 99 000 0911."
)


@dataclass(frozen=True, slots=True)
class Msg:
    """Centralised Spanish copy for the WhatsApp assistant."""

    # First contact and general
    privacy: str = _PRIVACY
    greeting_first: str = (
        "Hola, soy el asistente virtual de Clínica Dental Ceibo (un asistente de "
        "inteligencia artificial, no una persona). " + _PRIVACY + " ¿En qué puedo ayudarle?"
    )
    first_contact_notice: str = (
        "Hola, soy el asistente virtual de Clínica Dental Ceibo (un asistente de "
        "inteligencia artificial, no una persona). " + _PRIVACY
    )
    follow_up_question: str = "¿Desea que le ayude con algo más?"
    demo_mode: str = (
        "Modo demostración (modelo simulado): pruebe los escenarios guionados "
        "o configure Ollama en Ajustes."
    )
    summary: str = (
        "Resumen de la conversación: el paciente consultó por los servicios de la clínica."
    )

    # Identity and registration
    verify_request: str = (
        "Para continuar necesito verificar su identidad. ¿Me indica su número de "
        "cédula y su fecha de nacimiento?"
    )
    verify_failure: str = (
        "No pude verificar sus datos. Revise su cédula y fecha de nacimiento e "
        "inténtelo de nuevo. Le quedan {n} intentos."
    )
    verify_success: str = "Gracias, {name}. Su identidad quedó verificada."
    locked_notice: str = (
        "Por seguridad, no puedo continuar con la verificación por ahora. Una "
        "persona de recepción le ayudará. Mientras tanto puedo darle información general."
    )
    voice_identity_denied: str = (
        "Por seguridad, escriba su número de cédula y su fecha de nacimiento por "
        "texto, no por nota de voz."
    )
    consent_prompt: str = (
        "Para registrarlo como paciente necesito su autorización para tratar sus "
        "datos personales conforme a la LOPDP, con la finalidad de gestionar sus "
        "citas y recordatorios. ¿Autoriza el tratamiento de sus datos? Responda "
        '"Sí, acepto" o "No acepto".'
    )
    consent_declined: str = (
        "Entendido, no registraré sus datos. Puede consultar información general "
        "o hablar con recepción cuando lo desee."
    )
    register_confirmation: str = (
        "Listo, {name}. Su registro quedó completado. ¿Desea que agende una cita?"
    )

    # Guardrail and policy replies
    injection_refusal: str = (
        "No puedo ayudar con esa solicitud. ¿Desea agendar una cita o consultar "
        "información de la clínica?"
    )
    off_topic: str = (
        "Solo puedo ayudarle con información y citas de Clínica Dental Ceibo. ¿Le ayudo con eso?"
    )
    abuse_calm: str = (
        "Lamento que la situación sea molesta. Con gusto le ayudo; si prefiere, "
        "puedo transferirle con recepción."
    )
    medical: str = _MEDICAL + " ¿Desea que le ayude a agendar una consulta de valoración?"
    medical_advice: str = _MEDICAL
    emergency: str = (
        _EMERGENCY + " Una persona de recepción le contactará de inmediato con prioridad."
    )
    emergency_notice: str = _EMERGENCY

    # Handoff, approvals and failures
    approval_pending: str = "Su solicitud está siendo revisada por recepción."
    flood_notice: str = (
        "Ha enviado varios mensajes seguidos. Por favor, espere un momento "
        "antes de continuar; recibiré sus mensajes en orden."
    )
    approval_rejected: str = (
        "Entendido, no realizaré esa acción. Puede comunicarse con recepción si necesita más ayuda."
    )
    approval_expired: str = (
        "Lo siento, su solicitud de aprobación venció y no pude completarla. La "
        "transferiré con recepción para que le ayuden."
    )
    approval_expired_decision: str = "La aprobación venció y ya no puede decidirse."
    approval_denied: str = (
        "No puedo realizar esa acción con los datos actuales. ¿Desea que le "
        "comuniquemos con recepción?"
    )
    handoff_confirmation: str = (
        "Listo, transferiré su conversación a una persona de recepción. Le "
        "responderán por este mismo canal."
    )
    handoff_unresolved: str = (
        "Para ayudarle mejor, transferiré su conversación a recepción. Una "
        "persona le responderá por este mismo canal."
    )
    model_fallback: str = (
        "En este momento no puedo procesar su mensaje. Por favor, inténtelo de "
        "nuevo en unos minutos."
    )
    clarify_fallback: str = "¿Podría contarme un poco más sobre lo que necesita para ayudarle?"
    unknown_request: str = (
        "No pude completar esa solicitud. ¿Desea que le ayude con una cita o con "
        "información de la clínica?"
    )

    # Booking, rescheduling and cancellation
    booking_confirmation: str = (
        "Su cita quedó confirmada.\n"
        "Servicio: {service}\n"
        "Profesional: {practitioner}\n"
        "Sede: {branch}\n"
        "Fecha y hora: {date_time}\n"
        "{extra}"
    )
    reschedule_confirmation: str = (
        "Su cita fue reprogramada.\n"
        "Servicio: {service}\n"
        "Profesional: {practitioner}\n"
        "Sede: {branch}\n"
        "Fecha y hora: {date_time}\n"
        "{extra}"
    )
    cancel_confirmation: str = (
        "Su cita del {date_time} en la sede {branch} fue cancelada. {cancellation_policy}"
    )
    cancel_confirmation_no_details: str = "Su cita fue cancelada."
    confirm_done: str = (
        "Gracias, su cita quedó confirmada. Registramos su confirmación para el recordatorio."
    )
    no_appointments: str = "No tiene citas próximas registradas."
    slots_none: str = "No encontré horarios disponibles para ese servicio en el rango solicitado."
    slots_intro: str = "Estos son los horarios disponibles:"

    # Reminders
    reminder_24h: str = (
        "Recordatorio de Clínica Dental Ceibo: tiene una cita el {fecha} a las "
        "{hora} en la sede {sede}. Responda: 1) Confirmar  2) Reprogramar  3) Cancelar."
    )
    reminder_confirm: str = "Confirmar"
    reminder_reschedule: str = "Reprogramar"
    reminder_cancel: str = "Cancelar"
    reminder_quick_replies: tuple[str, ...] = ("Confirmar", "Reprogramar", "Cancelar")
    reminder_webjs_rendering: str = "1) Confirmar  2) Reprogramar  3) Cancelar"

    # Media (completed by T10)
    voice_unavailable: str = (
        "Por ahora no puedo escuchar notas de voz. ¿Podría escribirme su consulta?"
    )
    voice_too_long: str = "La nota de voz es muy larga. ¿Podría resumirla por escrito?"
    voice_unintelligible: str = (
        "No pude entender la nota de voz. ¿Podría repetirla o escribirme su consulta?"
    )
    media_unsupported: str = (
        "Gracias por su mensaje. Por este canal solo puedo procesar texto y notas "
        "de voz. Si es un documento clínico, por favor no lo envíe por aquí; "
        "recepción le indicará cómo compartirlo. ¿En qué más puedo ayudarle?"
    )
    location_reply: str = (
        "La sede más cercana a su ubicación es {branch} ({address}), a unos "
        "{km:.1f} km. Hoy atendemos de {opens} a {closes}."
    )
    location_closed: str = (
        "La sede más cercana a su ubicación es {branch} ({address}), a unos "
        "{km:.1f} km. Hoy permanecemos cerrados."
    )
    location_invalid: str = (
        "No pude identificar su ubicación. ¿Podría escribirme la sede o el sector que busca?"
    )

    # WhatsApp link risk (T14/T19 use it; kept here for the shared string test)
    webjs_risk_text: str = (
        "WhatsApp no permite bots ni clientes no oficiales. Sus Términos de "
        "Servicio prohíben el envío automatizado de mensajes y el acceso por "
        "medios automatizados (https://www.whatsapp.com/legal/terms-of-service). "
        "Vincular un número con este método puede provocar la suspensión o el "
        "bloqueo permanente de ese número. Use únicamente un número de pruebas "
        "que pueda perder. Este adaptador es experimental y no es la forma "
        "recomendada de operar en producción; para producción use la API "
        "oficial de WhatsApp Business (Cloud API)."
    )
    webjs_risk_version: str = "2026-11-22"


MSG = Msg()
