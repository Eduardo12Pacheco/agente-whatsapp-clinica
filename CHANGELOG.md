# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-11-23

> Note: `0.1.0` is **not published** yet — there is no tag or GitHub Release (CI is billing-blocked).
> This section describes the working tree that will become the release.

### Added

- LangGraph patient assistant with persistent SQLite checkpoints, typed state,
  tool calling, risk-based `interrupt()` approvals and resumable conversations.
- Deterministic policy-as-code: P0–P4 data classification, identity verification
  with lockout, sealed `AuthorizedCall`, input guardrails and an output filter
  that blocks cross-patient and clinical data before it reaches any channel.
- Repo-local hybrid RAG over the public knowledge base (FTS5 + sqlite-vec + RRF)
  with a physically isolated operator index and idempotent ingestion.
- WhatsApp simulator channel plus the optional unofficial `whatsapp-web.js` Node
  sidecar with HMAC-signed localhost HTTP, dedupe, ordering and outbox retries.
- Voice-note transcription, media/location handling and 24-hour appointment
  reminders with deterministic quick replies.
- FastAPI REST + SSE API, local argon2 accounts, hash-chained audit log, traces
  and a Spanish React operator console with approvals, patients and evaluation.
- Deterministic evaluation suite with 60 scenarios (19 adversarial), leak and
  policy-violation gates, committed fake and Ollama reports.
- SDK facade, Typer CLI, PyInstaller onedir bundles, installers, Docker Compose
  bundle, CI/CD workflows and a Spanish-first documentation set.
- Spanish README and English mirror with a generated hero, screenshots and GIF,
  generated third-party notices and an S1–S84 traceability table.
