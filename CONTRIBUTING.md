# Contribuir

Gracias por su interés en este proyecto de portafolio. Es un repositorio de demostración con una
clínica ficticia y datos sintéticos; no use datos personales reales en ningún caso.

## Entorno de desarrollo

Requisitos: Python 3.12, [uv](https://docs.astral.sh/uv/) y Docker (opcional, para Ollama).

```bash
uv sync --group dev --extra openai
uv run pytest -q
```

Los modelos locales son opcionales para el desarrollo: las pruebas y la integración continua usan el
modelo simulado determinista. Para trabajar con Ollama:

```bash
scripts/ollama-dev.sh up
scripts/ollama-dev.sh pull
```

El contenedor `ollama-agentes` es compartido y nunca se detiene automáticamente.

## Flujo de trabajo

1. Abra un issue o describa el cambio antes de una modificación grande.
2. Escriba primero la prueba que falla (RED), implemente (GREEN) y refactorice.
3. Ejecute los controles de calidad antes de cada commit:

```bash
make check
```

4. Use [Conventional Commits](https://www.conventionalcommits.org/) en inglés, por ejemplo
   `feat(domain): add cédula validation`. No agregue atribuciones de IA ni `Co-Authored-By`.
5. Mantenga cada commit acotado (≈ 400 líneas) y con una intención revisable.
6. No debilite, omita ni elimine pruebas para obtener un build verde.

## Golden files y snapshots

Los archivos de referencia solo se actualizan de forma explícita:

```bash
UPDATE_GOLDEN=1 uv run pytest tests/golden -q
UPDATE_SNAPSHOTS=1 uv run pytest -q
```

Revise el diff antes de confirmarlo: un cambio de golden debe ser intencional y explicado.

## Arquitectura

El proyecto es hexagonal: `domain/` es puro, `application/` depende solo del dominio y de LangGraph, y
`adapters/` contiene la infraestructura. Los contratos de `import-linter` son obligatorios y forman
parte de la suite. Las decisiones de arquitectura se documentan en `docs/adr/`.

## Idioma

Código, identificadores, comentarios, mensajes de commit, ayuda de CLI y logs en inglés. La interfaz y
las conversaciones del agente en español de Ecuador, centralizadas en los archivos de locale. La
documentación (`README.md`, `docs/`) en español; `README.en.md` en inglés.
