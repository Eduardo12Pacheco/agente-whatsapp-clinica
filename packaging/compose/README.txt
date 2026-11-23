Clínica Dental Ceibo — paquete Docker Compose
=============================================

Clínica ficticia con datos sintéticos — demostración de portafolio.

Requisitos
----------
- Docker Engine 24+ con el plugin Compose v2.
- Opcional: GPU NVIDIA y NVIDIA Container Toolkit para Ollama (sin GPU funciona
  en CPU, más lento).
- El archivo `app/clinic_whatsapp_agent-*.whl` ya está incluido en este paquete;
  no necesita Python ni uv en el equipo anfitrión.

Puesta en marcha
----------------
1. Genere el archivo `.env` con secretos aleatorios (se imprimen una vez):

       ./compose-init.sh

   También puede copiar `.env.example` a `.env` y editar los dos secretos a mano.

2. Levante la aplicación y Ollama:

       docker compose up -d

   La primera ejecución descarga las imágenes y el servicio `ollama-pull`
   descarga `qwen2.5:7b-instruct` y `bge-m3` (varios GB).

3. Abra http://127.0.0.1:21000 e ingrese como `admin` con la contraseña de
   `CLINIC_ADMIN_PASSWORD`.

4. Detenga los contenedores (los datos quedan en el volumen `app-data`):

       docker compose down

5. Para borrar también los datos y el modelo descargado:

       docker compose down -v

Canal WhatsApp no oficial (opcional)
------------------------------------
El canal `webjs` usa whatsapp-web.js y está deshabilitado por defecto. Implica
riesgo de bloqueo de la cuenta; lea `docs/CHANNELS.md` antes de usarlo.

       docker compose --profile whatsapp up -d --build

Puertos (todos en 127.0.0.1)
----------------------------
- 21000 app (API + consola)
- 21001 Ollama
- 21010 sidecar de WhatsApp (solo con el perfil `whatsapp`)

Puede cambiarlos con `APP_PORT`, `OLLAMA_PORT` y `SIDECAR_PORT` en `.env`.

Solución de problemas
---------------------
- `docker compose logs app` muestra el registro JSON de la aplicación.
- Si la app no arranca sin TTY, `CLINIC_ADMIN_PASSWORD` debe estar definida en
  `.env`; es obligatoria para crear el primer usuario `admin`.
- `docker compose config -q` valida la configuración sin levantar nada.

Licencia MIT. Modelos: qwen2.5:7b-instruct (Apache-2.0), bge-m3 (MIT).
