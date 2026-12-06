"""Keys and tokens are blanked before text leaves the server (logs, chat, Sentry)."""
from core.redact import MASK, redact, redact_obj


def test_the_servers_own_secrets_are_blanked_whatever_their_format(monkeypatch):
    monkeypatch.setenv("SOME_PROVIDER_API_KEY", "an-odd-format-key-with-no-known-shape")
    monkeypatch.setenv("LABFORGE_LOG_DB_URL", "postgres://u:pw@db.example/x")
    text = redact("call failed with an-odd-format-key-with-no-known-shape at postgres://u:pw@db.example/x")
    assert "an-odd-format-key" not in text and "pw@db" not in text and MASK in text


def test_known_key_shapes_are_blanked():
    samples = [
        "AIza" + "B" * 35,                         # Gemini
        "sk-or-v1-" + "a" * 40,                    # OpenRouter
        "gsk_" + "a" * 40,                         # Groq
        "csk-" + "a" * 40,                         # Cerebras
        "nvapi-" + "a" * 40,                       # NVIDIA
        "hf_" + "a" * 30,                          # Hugging Face
        "github_pat_" + "a" * 40,                  # GitHub
        "rzp_live_" + "a" * 14,                    # Razorpay
        "xkeysib-" + "a" * 30,                     # Brevo
        "123456789:AA" + "a" * 33,                 # Telegram
        "Bearer abcdefghijklmnopqrstuvwxyz",
    ]
    for key in samples:
        assert key not in redact(f"error: {key} rejected"), key


def test_ordinary_text_is_left_alone():
    line = "[ai] groq returned 429 for model llama-3.3-70b after 2.1 s"
    assert redact(line) == line


def test_nested_events_are_redacted():
    event = {"exception": {"values": [{"value": "bad key AIza" + "C" * 35}]}, "tags": ("hf_" + "x" * 30,)}
    clean = redact_obj(event)
    assert "AIza" not in str(clean) and "hf_x" not in str(clean)
