"""Consumer contract test for the web typed engine client.

Pins the web client to engine contract v1 (engine
``docs/api/openapi-contract-v1.md``): path constants,
capability parsing, and the fail-closed fallbacks that keep
the legacy path byte-identical while the engine is absent.
No test here touches the network or engine internals; any
route addition must update both this file and the engine
``test_openapi_contract_v1.py`` in the same change.
"""

from __future__ import annotations

from pathlib import Path

from projects.uwuchat.server import engine_client as package
from projects.uwuchat.server.engine_client import art
from projects.uwuchat.server.engine_client import capabilities as caps
from projects.uwuchat.server.engine_client import client as mod
from projects.uwuchat.server.engine_client import dialogue as dlg
from projects.uwuchat.server.engine_client import embeddings as emb
from projects.uwuchat.server.engine_client import models
from projects.uwuchat.server.engine_client import shapes
from projects.uwuchat.server.engine_client import stt
from projects.uwuchat.server.engine_client import tts

ENGINE_SOURCES = (
    "art.py",
    "capabilities.py",
    "client.py",
    "dialogue.py",
    "embeddings.py",
    "models.py",
    "shapes.py",
    "stt.py",
    "tts.py",
)


def test_paths_match_contract_v1() -> None:
    """Client paths equal the engine v1 route table entries."""
    assert mod.PATH_HEALTH == "/api/v1/health"
    assert mod.PATH_CHAT == "/api/v1/llm/chat"
    assert mod.PATH_COMPLETION == "/api/v1/llm/completion"
    assert mod.PATH_EMBED == "/api/embed"
    assert mod.PATH_EMBEDDINGS == "/api/embeddings"
    assert mod.PATH_STT == "/api/v1/stt/transcribe"
    assert mod.PATH_STT_MODELS == "/api/v1/stt/models"
    assert mod.PATH_TTS == "/api/v1/tts/synthesize"
    assert mod.PATH_TTS_MODELS == "/api/v1/tts/models"
    assert mod.PATH_TTS_VOICES == "/api/v1/tts/voices"
    assert mod.PATH_ART_GENERATE == "/api/v1/art/generate"
    assert mod.PATH_ART_STATUS == "/api/v1/art/status/{job_id}"
    assert mod.PATH_ART_RESULT == "/api/v1/art/result/{job_id}"
    assert mod.PATH_ART_CANCEL == "/api/v1/art/cancel/{job_id}"
    assert mod.PATH_ART_MODELS == "/api/v1/art/models"
    assert mod.PATH_LLM_MODELS == "/api/v1/llm/models"
    assert mod.PATH_LLM_LOAD == "/api/v1/llm/load"
    assert mod.PATH_LLM_UNLOAD == "/api/v1/llm/unload"
    assert mod.CONTRACT_VERSION == "v1"


def test_contract_major_gate() -> None:
    """Same major agrees; bump or blank refuses (fail closed)."""
    assert caps.is_compatible_contract("v1")
    assert caps.is_compatible_contract("1.4")
    assert not caps.is_compatible_contract("v2")
    assert not caps.is_compatible_contract("")


def test_health_parses_full_capabilities() -> None:
    """A full /health payload enables dialogue + embeddings."""
    parsed = caps.from_health(
        {
            "contract_version": "v1",
            "capabilities": {
                "llm": True,
                "embeddings_local": True,
                "stt": True,
                "tts": False,
                "art": True,
                "models": False,
            },
        }
    )
    assert caps.supports_dialogue(parsed)
    assert caps.supports_local_embeddings(parsed)
    assert parsed.stt and parsed.art
    assert not parsed.tts and not parsed.model_management


def test_health_defaults_without_capability_map() -> None:
    """Missing capability map keeps v1 LLM/embeddings defaults."""
    parsed = caps.from_health({"contract_version": "v1"})
    assert caps.supports_dialogue(parsed)
    assert caps.supports_local_embeddings(parsed)
    assert not caps.supports_stt(parsed)
    assert not caps.supports_tts(parsed)
    assert not caps.supports_art(parsed)
    assert not caps.supports_model_management(parsed)


def test_slice2_gates_open_when_advertised() -> None:
    """STT/TTS/art/model flags gate their slices when enabled."""
    parsed = caps.from_health(
        {
            "contract_version": "v1",
            "capabilities": {
                "llm": True,
                "embeddings_local": True,
                "stt": True,
                "tts": True,
                "art": True,
                "models": True,
            },
        }
    )
    assert caps.supports_stt(parsed)
    assert caps.supports_tts(parsed)
    assert caps.supports_art(parsed)
    assert caps.supports_model_management(parsed)


def test_slice2_wrappers_stay_opt_in() -> None:
    """Empty environ disables every slice-2 wrapper (no network)."""
    assert stt.try_engine_transcription("eA==", {}) is None
    assert stt.list_engine_stt_models({}) is None
    assert tts.try_engine_synthesis("hi", environ={}) is None
    assert tts.list_engine_tts_voices(environ={}) is None
    assert art.start_engine_art_job("a peak", environ={}) is None
    assert art.engine_art_status("job-1", environ={}) is None
    assert models.list_engine_llm_models({}) is None


def test_health_refuses_incompatible_major() -> None:
    """A v2 engine refuses at connection time (no mid-chat fail)."""
    parsed = caps.from_health(
        {"contract_version": "v2", "capabilities": {"llm": True}}
    )
    assert not caps.supports_dialogue(parsed)
    assert not caps.supports_local_embeddings(parsed)
    assert caps.from_health(None) == caps.EngineCapabilities()


def test_engine_path_opt_in_only() -> None:
    """Empty base URL (default) disables the engine path."""
    assert not dlg.engine_dialogue_enabled({})
    assert dlg.engine_dialogue_enabled({"UWUCHAT_ENGINE_BASE_URL": "x"})
    assert dlg.make_client({}) is None
    assert dlg.try_engine_completion([], environ={}) is None


def test_embeddings_keep_default_when_disabled() -> None:
    """Disabled engine or cloud opt-in keeps the current default."""
    assert emb.resolve_embedding_provider({}) is None
    env = {"UWUCHAT_ENGINE_EMBEDDINGS": "openrouter"}
    assert emb.resolve_embedding_provider(env) is None


def test_embeddings_empty_input_needs_no_network() -> None:
    """Empty batches short-circuit before any HTTP happens."""
    provider = emb.EngineEmbeddingProvider(mod.EngineClient("x"))
    assert provider.embed_documents([]) == []


def test_completion_text_prefers_v1_content() -> None:
    """v1 ``content`` wins; compat shapes still parse."""
    assert shapes.completion_text({"content": "hi"}) == "hi"
    assert shapes.completion_text({"text": "t"}) == "t"
    compat = {"choices": [{"message": {"content": "m"}}]}
    assert shapes.completion_text(compat) == "m"
    assert shapes.completion_text({}) == ""


def test_vectors_parse_engine_shapes() -> None:
    """v1 ``embeddings``/``embedding`` shapes parse."""
    multi = {"model": "e5", "embeddings": [[1, 2], [3]]}
    assert shapes.vectors(multi) == [[1.0, 2.0], [3.0]]
    assert shapes.vectors({"embedding": [4]}) == [[4.0]]
    openai = {"data": [{"embedding": [5]}]}
    assert shapes.vectors(openai) == [[5.0]]
    assert shapes.vectors({}) == []


def test_client_imports_no_engine_internals() -> None:
    """The typed client never imports the forked engine tree."""
    root = Path(package.__file__).parent
    for name in ENGINE_SOURCES:
        text = (root / name).read_text()
        assert "airunner_engine" not in text, name
        assert "airunner_services" not in text, name


__all__ = [
    "test_client_imports_no_engine_internals",
    "test_completion_text_prefers_v1_content",
    "test_contract_major_gate",
    "test_slice2_gates_open_when_advertised",
    "test_slice2_wrappers_stay_opt_in",
    "test_vectors_parse_engine_shapes",
    "test_embeddings_empty_input_needs_no_network",
    "test_embeddings_keep_default_when_disabled",
    "test_engine_path_opt_in_only",
    "test_health_defaults_without_capability_map",
    "test_health_parses_full_capabilities",
    "test_health_refuses_incompatible_major",
    "test_paths_match_contract_v1",
]
