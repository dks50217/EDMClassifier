"""Tests for the /classify-url guard rails. Run: pytest inference/

Deliberately does not enter the app's lifespan, so the CLAP checkpoint is never
loaded: every case here is rejected before the classifier is touched.
"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
import app as app_mod  # noqa: E402

client = TestClient(app_mod.app)


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("ENABLE_URL_CLASSIFY", "1")


def post(url):
    return client.post("/classify-url", data={"url": url})


# --- the feature flag ---------------------------------------------------------

def test_flag_defaults_to_off(monkeypatch):
    monkeypatch.delenv("ENABLE_URL_CLASSIFY", raising=False)
    r = post("https://youtube.com/watch?v=abc")
    assert r.status_code == 404


def test_flag_off_hides_even_a_valid_url(monkeypatch):
    monkeypatch.setenv("ENABLE_URL_CLASSIFY", "0")
    assert post("https://soundcloud.com/x/y").status_code == 404


def test_flag_on_lets_an_allowed_host_through_the_guards(enabled, monkeypatch):
    # Stop at the download so the test stays offline; reaching it means every
    # guard passed.
    def boom(url):
        raise app_mod.BadAudio("download not attempted in tests")

    monkeypatch.setattr(app_mod, "_download_audio", boom)
    r = post("https://www.youtube.com/watch?v=abc")
    assert r.status_code == 400
    assert r.json()["error"] == "download not attempted in tests"


# --- scheme -------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "file:///etc/passwd",
    "ftp://youtube.com/x",
    "gopher://youtube.com/x",
    "//youtube.com/x",
    "youtube.com/watch?v=abc",
])
def test_scheme_rejected(enabled, url):
    r = post(url)
    assert r.status_code == 400
    assert "http(s)" in r.json()["error"]


# --- host allowlist -----------------------------------------------------------

@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8000/health",
    "http://localhost/admin",
    "http://169.254.169.254/latest/meta-data/",          # cloud metadata
    "http://[::1]/",
    "http://10.0.0.5/",
    "http://inference:8000/classify",                     # sibling compose service
    "https://evil-youtube.com/watch?v=abc",               # not a subdomain
    "https://youtube.com.attacker.test/watch?v=abc",      # suffix, wrong way round
])
def test_host_rejected(enabled, url):
    r = post(url)
    assert r.status_code == 400, url
    err = r.json()["error"]
    assert "not allowed" in err or "port" in err, err


@pytest.mark.parametrize("url", [
    "https://youtube.com/watch?v=a",
    "https://www.youtube.com/watch?v=a",
    "https://music.youtube.com/watch?v=a",
    "https://youtu.be/a",
    "https://artist.bandcamp.com/track/a",
    "https://soundcloud.com/a/b",
])
def test_host_allowed(url):
    assert app_mod.check_url(url) is None, url


def test_allowlist_is_configurable(monkeypatch):
    monkeypatch.setenv("URL_CLASSIFY_ALLOWED_HOSTS", "example.test")
    assert app_mod.check_url("https://example.test/a") is None
    assert app_mod.check_url("https://cdn.example.test/a") is None
    assert "not allowed" in app_mod.check_url("https://youtube.com/a")


def test_empty_allowlist_rejects_everything(monkeypatch):
    monkeypatch.setenv("URL_CLASSIFY_ALLOWED_HOSTS", "  ,  ")
    assert "not allowed" in app_mod.check_url("https://youtube.com/a")


# --- the rest of the pre-flight -----------------------------------------------

def test_credentials_rejected():
    assert "credentials" in app_mod.check_url("https://user:pw@youtube.com/a")


def test_non_default_port_rejected():
    assert "port" in app_mod.check_url("https://youtube.com:8000/a")
    assert app_mod.check_url("https://youtube.com:443/a") is None


def test_trailing_dot_does_not_bypass_the_allowlist():
    assert app_mod.check_url("https://youtube.com./a") is None
    assert "not allowed" in app_mod.check_url("https://127.0.0.1./a")


def test_size_cap_is_configurable(monkeypatch):
    monkeypatch.setenv("URL_CLASSIFY_MAX_MB", "5")
    assert app_mod.max_download_bytes() == 5 * 1024 * 1024
    monkeypatch.setenv("URL_CLASSIFY_MAX_MB", "not-a-number")
    assert app_mod.max_download_bytes() == app_mod.DEFAULT_MAX_MB * 1024 * 1024
