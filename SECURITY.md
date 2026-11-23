# Política de seguridad

## Alcance

Este repositorio implementa un asistente para una clínica **ficticia** con datos **sintéticos**. No
debe desplegarse con datos de pacientes reales ni con números de WhatsApp reales en la variante no
oficial del canal.

## Cómo reportar una vulnerabilidad

No abra un issue público para vulnerabilidades. Use el reporte privado de seguridad de GitHub
("Security" → "Report a vulnerability") o contacte al mantenedor del repositorio. Incluya:

- versión afectada (salida de `clinic-wa version`);
- pasos mínimos para reproducir el problema;
- impacto esperado (por ejemplo, fuga de datos clasificados P1–P4, omisión del control de políticas,
  ejecución de herramientas sin autorización);
- cualquier prueba de concepto sin datos reales.

No incluya secretos, claves de API ni datos personales en el reporte.

## Controles relevantes

- Clasificación de datos P0–P4 aplicada en el esquema y en los resultados de herramientas.
- Verificación de identidad con bloqueo por intentos fallidos.
- Puerta de políticas que autoriza cada herramienta; el modelo no puede ejecutar herramientas
  directamente.
- Filtro de salida y redacción de PII en logs, trazas y errores.
- Auditoría encadenada por hash.
- Canales enlazados solo a `127.0.0.1` por defecto y firmados con HMAC cuando corresponde.

## Versiones soportadas

Solo la última versión publicada recibe correcciones de seguridad. Al ser un proyecto de portafolio,
no se garantiza soporte a largo plazo.
