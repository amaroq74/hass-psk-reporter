"""Shared fixtures and helpers."""

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Let Home Assistant load this integration in every test."""


def fixture_text(name: str) -> str:
    """Return a recorded PSK Reporter response."""
    return (FIXTURES / name).read_text()
