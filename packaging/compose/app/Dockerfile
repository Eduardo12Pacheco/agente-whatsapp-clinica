# Application image for the Docker Compose bundle (D30/S79).
#
# The wheel is copied next to this Dockerfile by `scripts/compose-init.sh`
# (source checkout) or by `scripts/build_compose_bundle.py` (release bundle).
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CLINIC_HOME=/data

RUN groupadd --gid 10001 clinic \
    && useradd --uid 10001 --gid clinic --create-home --shell /usr/sbin/nologin clinic

COPY clinic_whatsapp_agent-*.whl /wheel/
RUN pip install --no-cache-dir /wheel/clinic_whatsapp_agent-*.whl \
    && rm -rf /wheel

RUN mkdir -p /data && chown -R clinic:clinic /data
USER clinic

EXPOSE 21000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=18 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:21000/api/v1/health').status==200 else 1)"

ENTRYPOINT ["clinic-wa"]
CMD ["serve", "--host", "0.0.0.0", "--port", "21000"]
