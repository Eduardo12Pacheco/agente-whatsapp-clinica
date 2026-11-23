"""Tests for the package version."""

import re

import clinic_whatsapp_agent


def test_version_is_semver_dev() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+(?:\.dev\d+)?", clinic_whatsapp_agent.__version__)


def test_version_matches_pyproject() -> None:
    assert clinic_whatsapp_agent.__version__ == "0.1.0.dev0"
