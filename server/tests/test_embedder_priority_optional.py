"""``priority`` is offered to embedders, not required of them.

``priority`` selects a lane on the cloud provider's distributed rate
limiter. It exists on UwUchat's OpenRouter embedder and on nothing else,
but pgvector_store passed it unconditionally — so every standard
LangChain embeddings object, ``HuggingFaceEmbeddings`` included, raised
``TypeError: got an unexpected keyword argument 'priority'``. That is
the local/edge embedding path, so the parameter had effectively made
the store cloud-only.
"""

from __future__ import annotations

from airunner_engine.llm.managers.agent import pgvector_store as store


class _PriorityAware:
    """Stands in for the OpenRouter provider."""

    def __init__(self) -> None:
        self.seen: list[str | None] = []

    def embed_documents(
        self, texts: list[str], priority: str = "live"
    ) -> list[list[float]]:
        self.seen.append(priority)
        return [[1.0] for _ in texts]

    def embed_query(
        self, text: str, priority: str = "live"
    ) -> list[float]:
        self.seen.append(priority)
        return [1.0]


class _PlainEmbedder:
    """Stands in for HuggingFaceEmbeddings and friends."""

    def __init__(self) -> None:
        self.calls = 0

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return [[2.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        self.calls += 1
        return [2.0]


class _KwargsEmbedder:
    """Accepts **kwargs, so it can take priority even without naming it."""

    def embed_documents(self, texts: list[str], **kwargs) -> list:
        return [[kwargs.get("priority")] for _ in texts]


class TestAcceptsPriority:
    def test_named_parameter_is_detected(self) -> None:
        assert store._accepts_priority(_PriorityAware().embed_documents)

    def test_absent_parameter_is_detected(self) -> None:
        assert not store._accepts_priority(_PlainEmbedder().embed_documents)

    def test_var_keyword_counts_as_accepting(self) -> None:
        assert store._accepts_priority(_KwargsEmbedder().embed_documents)

    def test_uninspectable_callable_is_treated_as_plain(self) -> None:
        """Builtins have no introspectable signature; assume narrower."""
        assert store._accepts_priority(len) is False


class TestEmbedHelpers:
    """Each helper works against both shapes of embedder."""

    def test_embed_texts_passes_priority_when_supported(self) -> None:
        model = _PriorityAware()
        store.embed_texts(model, ["a"], priority="bulk")
        assert model.seen == ["bulk"]

    def test_embed_texts_omits_priority_when_unsupported(self) -> None:
        model = _PlainEmbedder()
        assert store.embed_texts(model, ["a"]) == [[2.0]]
        assert model.calls == 1

    def test_embed_passages_works_for_both(self) -> None:
        aware = _PriorityAware()
        store.embed_passages(aware, ["a"], priority="bulk")
        assert aware.seen == ["bulk"]
        assert store.embed_passages(_PlainEmbedder(), ["a"]) == [[2.0]]

    def test_embed_query_works_for_both(self) -> None:
        aware = _PriorityAware()
        store.embed_query(aware, "q", priority="bulk")
        assert aware.seen == ["bulk"]
        assert store.embed_query(_PlainEmbedder(), "q") == [2.0]

    def test_prefixes_are_still_applied(self) -> None:
        """The e5 prefixes must survive the indirection."""
        seen: list[str] = []

        class _Recorder:
            def embed_documents(self, texts: list[str]) -> list:
                seen.extend(texts)
                return [[0.0] for _ in texts]

            def embed_query(self, text: str) -> list[float]:
                seen.append(text)
                return [0.0]

        model = _Recorder()
        store.embed_passages(model, ["doc"])
        store.embed_query(model, "ask")
        assert seen == ["passage: doc", "query: ask"]
