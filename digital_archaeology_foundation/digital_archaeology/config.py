"""
Settings and secrets for DIGITAL ARCHAEOLOGY.

Two separate credential sets, on purpose:
  * Frontend (Streamlit app):  SUPABASE_URL + SUPABASE_ANON_KEY       -> can only READ (see 0002_rls.sql)
  * Worker (GitHub Actions):   SUPABASE_URL + SUPABASE_SERVICE_KEY    -> can write; keep it a GitHub
    Actions secret and never put it in the Streamlit app's secrets.

Values are read from environment variables first, then from Streamlit secrets
(.streamlit/secrets.toml locally, the Secrets box on Streamlit Community Cloud).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_USER_AGENT = "DigitalArchaeologyMN/0.1 (research project; replace with a contact address)"


def _secret(name: str) -> str | None:
    value = os.environ.get(name)
    if value:
        return value
    try:
        import streamlit as st
        return st.secrets.get(name)  # type: ignore[no-any-return]
    except Exception:   # Streamlit not installed, or no secrets file
        return None


@dataclass(frozen=True)
class FrontendSettings:
    supabase_url: str | None
    supabase_anon_key: str | None
    user_agent: str

    @property
    def database_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_anon_key)


def load_frontend_settings() -> FrontendSettings:
    """What the Streamlit app may know. It never reads the service role key."""
    return FrontendSettings(_secret("SUPABASE_URL"), _secret("SUPABASE_ANON_KEY"),
                            _secret("DA_USER_AGENT") or DEFAULT_USER_AGENT)


@dataclass(frozen=True)
class WorkerSettings:
    supabase_url: str
    supabase_service_key: str
    user_agent: str


def load_worker_settings() -> WorkerSettings:
    """Used by collector scripts only. Fails loudly if a credential is missing."""
    url, key = _secret("SUPABASE_URL"), _secret("SUPABASE_SERVICE_KEY")
    if not url or not key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set for the collection worker.")
    return WorkerSettings(url, key, _secret("DA_USER_AGENT") or DEFAULT_USER_AGENT)
