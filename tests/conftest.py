"""Aucun test n'écrit dans une vraie base : les adresses du .env sont retirées.
Un test qui a besoin d'une base la donne lui-même (TEST_DATABASE_URL, ASTRA_TEST_DATABASE_URL)."""
import pytest


@pytest.fixture(autouse=True)
def sans_vraie_base(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("ASTRA_DATABASE_URL", raising=False)
