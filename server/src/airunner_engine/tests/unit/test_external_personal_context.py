from types import SimpleNamespace

from airunner_engine.llm.managers.mixins.node_prompt_context_mixin import (
    NodePromptContextMixin,
)
from airunner_engine.llm.managers.mixins.streaming_mixin_context import (
    StreamingMixinContext,
)


class _Owner(StreamingMixinContext):
    def __init__(self, omnipotent=True):
        self.chatbot = SimpleNamespace(
            id=7,
            is_system_bot=omnipotent,
            omnipotent_knowledge=omnipotent,
        )
        self.user = SimpleNamespace(id=11)
        self.logger = SimpleNamespace(
            debug=lambda *_args, **_kwargs: None,
            info=lambda *_args, **_kwargs: None,
        )

    def _search_knowledge_for_prompt(self, _text, subject="user"):
        return ""


def test_pre_search_stores_extension_context_for_prompt(monkeypatch):
    seen = {}

    def provide(query, user_id, chatbot_id, omnipotent):
        seen.update(
            query=query,
            user_id=user_id,
            chatbot_id=chatbot_id,
            omnipotent=omnipotent,
        )
        return "## Approved personal knowledge\n- local-first"

    monkeypatch.setattr(
        "airunner_engine.extensions.pipeline_contributions.personal_knowledge_context",
        provide,
    )
    owner = _Owner()
    owner._pre_search_knowledge("What tools do I prefer?")

    assert owner._pre_prompt_external_personal_knowledge.endswith(
        "- local-first"
    )
    assert seen == {
        "query": "What tools do I prefer?",
        "user_id": 11,
        "chatbot_id": 7,
        "omnipotent": True,
    }


def test_pre_search_does_not_call_external_context_for_regular_chatbot(
    monkeypatch,
):
    monkeypatch.setattr(
        "airunner_engine.extensions.pipeline_contributions.personal_knowledge_context",
        lambda *_args: (_ for _ in ()).throw(
            AssertionError("regular chatbots must not call the bridge")
        ),
    )
    owner = _Owner(omnipotent=False)
    owner._pre_search_knowledge("What tools do I prefer?")
    assert owner._pre_prompt_external_personal_knowledge == ""


def test_prompt_context_includes_read_through_records(monkeypatch):
    monkeypatch.setattr(
        "airunner_engine.knowledge.get_knowledge_base",
        lambda: SimpleNamespace(),
    )
    owner = SimpleNamespace(
        chatbot=SimpleNamespace(
            id=7, is_system_bot=True, omnipotent_knowledge=True
        ),
        _pre_prompt_knowledge="",
        _pre_prompt_self_knowledge="",
        _pre_prompt_external_personal_knowledge=(
            "## Approved personal knowledge\n- local-first"
        ),
        logger=SimpleNamespace(debug=lambda *_args, **_kwargs: None),
    )
    context = NodePromptContextMixin()
    context._owner = owner

    assert "Approved personal knowledge" in context._gather_knowledge_context([])
    assert "local-first" in context._gather_knowledge_context([])
