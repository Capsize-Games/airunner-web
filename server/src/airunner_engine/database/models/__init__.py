"""Service-owned database model compatibility surface."""

from airunner_engine.database.models.active_grid_settings import (
    ActiveGridSettings,
)
from airunner_engine.database.models.agent_memory import AgentMemory
from airunner_engine.database.models.conversation_turn import ConversationTurn
from airunner_engine.database.models.ai_models import AIModels
from airunner_engine.database.models.fhe_key_material import (
    FheKeyMaterial,
)
from airunner_engine.database.models.agent_config import AgentConfig
from airunner_engine.database.models.airunner_settings import (
    AIRunnerSettings,
)
from airunner_engine.database.models.application_settings import (
    ApplicationSettings,
)
from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.database.models.brush_settings import BrushSettings
from airunner_engine.database.models.canvas_document import CanvasDocument
from airunner_engine.database.models.canvas_layer import CanvasLayer
from airunner_engine.database.models.chatstore import Chatstore
from airunner_engine.database.models.chat_session import ChatSession
from airunner_engine.database.models.chatbot import Chatbot
from airunner_engine.database.models.chatbot_story_event import (
    ChatbotStoryEvent,
)
from airunner_engine.database.models.controlnet_model import ControlnetModel
from airunner_engine.database.models.controlnet_settings import (
    ControlnetSettings,
)
from airunner_engine.database.models.conversation import Conversation
from airunner_engine.database.models.drawingpad_settings import (
    DrawingPadSettings,
)
from airunner_engine.database.models.document import Document
from airunner_engine.database.models.document_chunk import DocumentChunk
from airunner_engine.database.models.espeak_settings import EspeakSettings
from airunner_engine.database.models.font_setting import FontSetting
from airunner_engine.database.models.generator_settings import (
    GeneratorSettings,
)
from airunner_engine.database.models.grid_settings import GridSettings
from airunner_engine.database.models.image_filter import ImageFilter
from airunner_engine.database.models.image_filter_value import (
    ImageFilterValue,
)
from airunner_engine.database.models.image_to_image_settings import (
    ImageToImageSettings,
)
from airunner_engine.database.models.knowledge_fact import (
    KnowledgeFact,
)
from airunner_engine.database.models.knowledge_tag import KnowledgeTag
from airunner_engine.database.models.knowledge_fact_tag import (
    KnowledgeFactTag,
)
from airunner_engine.database.models.knowledge_fact_relation import (
    KnowledgeFactRelation,
)
from airunner_engine.database.models.language_settings import (
    LanguageSettings,
)
from airunner_engine.database.models.llm_generator_settings import (
    LLMGeneratorSettings,
)
from airunner_engine.database.models.memory_settings import MemorySettings
from airunner_engine.database.models.llm_tool import LLMTool
from airunner_engine.database.models.mood_history import MoodHistory
from airunner_engine.database.models.metadata_settings import (
    MetadataSettings,
)
from airunner_engine.database.models.openvoice_settings import (
    OpenVoiceSettings,
)
from airunner_engine.database.models.outpaint_settings import (
    OutpaintSettings,
)
from airunner_engine.database.models.path_settings import PathSettings
from airunner_engine.database.models.pipeline_model import PipelineModel
from airunner_engine.database.models.pipeline_call_content import (
    PipelineCallContent,
)
from airunner_engine.database.models.prompt_template import PromptTemplate
from airunner_engine.database.models.rag_settings import RAGSettings
from airunner_engine.database.models.saved_prompt import SavedPrompt
from airunner_engine.database.models.schedulers import Schedulers
from airunner_engine.database.models.shortcut_keys import ShortcutKeys
from airunner_engine.database.models.sound_settings import SoundSettings
from airunner_engine.database.models.stt_settings import STTSettings
from airunner_engine.database.models.summary import Summary
from airunner_engine.database.models.target_directories import (
    TargetDirectories,
)
from airunner_engine.database.models.target_files import TargetFiles
from airunner_engine.database.models.user import User
from airunner_engine.database.models.voice_settings import VoiceSettings
from airunner_engine.database.models.whisper_settings import (
    WhisperSettings,
)
from airunner_engine.database.models.steam_connection import SteamConnection
from airunner_engine.database.models.zimfile import ZimFile
from airunner_engine.database.models.lora import Lora
from airunner_engine.database.models.embedding import Embedding
from airunner_engine.database.models.fine_tuned_model import FineTunedModel
from airunner_engine.database.models.project_setting import ProjectSetting
from airunner_engine.database.models.curiosity_question import (
    CuriosityQuestion,
)
from airunner_engine.database.models.bot_direct_message_thread import (
    BotDirectMessageThread,
)
from airunner_engine.database.models.conversation_event import (
    ConversationEvent,
)
from airunner_engine.database.models.twitch_connection import (
    TwitchConnection,
)
from airunner_engine.database.models.itch_connection import (
    ItchConnection,
)
from airunner_engine.database.models.email_account import (
    EmailAccount,
)
from airunner_engine.database.models.email_sync_checkpoint import (
    EmailSyncCheckpoint,
)
from airunner_engine.database.models.email_message import (
    EmailMessage,
)
from airunner_engine.database.models.email_body_chunk import (
    EmailBodyChunk,
)
from airunner_engine.database.models.email_contact import (
    EmailContact,
)
from airunner_engine.database.models.email_stats import (
    EmailStats,
)
from airunner_engine.database.models.personal_knowledge_sync_checkpoint import (
    PersonalKnowledgeSyncCheckpoint,
)
from airunner_engine.database.models.entity import (
    Entity,
)
from airunner_engine.database.models.entity_relationship import (
    EntityRelationship,
)

__all__ = [
    "FheKeyMaterial",
    "ActiveGridSettings",
    "AgentMemory",
    "ConversationTurn",
    "AIModels",
    "AgentConfig",
    "AIRunnerSettings",
    "ApplicationSettings",
    "BackgroundJob",
    "BrushSettings",
    "CanvasDocument",
    "CanvasLayer",
    "ChatSession",
    "Chatstore",
    "Chatbot",
    "ChatbotStoryEvent",
    "ControlnetModel",
    "ControlnetSettings",
    "Conversation",
    "DrawingPadSettings",
    "Document",
    "DocumentChunk",
    "Embedding",
    "EspeakSettings",
    "FineTunedModel",
    "FontSetting",
    "GeneratorSettings",
    "GridSettings",
    "ImageFilter",
    "ImageFilterValue",
    "ImageToImageSettings",
    "KnowledgeFact",
    "KnowledgeFactRelation",
    "KnowledgeFactTag",
    "KnowledgeTag",
    "LanguageSettings",
    "LLMTool",
    "LLMGeneratorSettings",
    "MoodHistory",
    "Lora",
    "MemorySettings",
    "MetadataSettings",
    "OpenVoiceSettings",
    "OutpaintSettings",
    "PathSettings",
    "PipelineModel",
    "PipelineCallContent",
    "PromptTemplate",
    "RAGSettings",
    "SavedPrompt",
    "Schedulers",
    "ShortcutKeys",
    "SoundSettings",
    "STTSettings",
    "Summary",
    "TargetDirectories",
    "TargetFiles",
    "User",
    "VoiceSettings",
    "WhisperSettings",
    "ZimFile",
    "ProjectSetting",
    "CuriosityQuestion",
    "SteamConnection",
    "TwitchConnection",
    "ItchConnection",
    "EmailAccount",
    "EmailSyncCheckpoint",
    "EmailMessage",
    "EmailBodyChunk",
    "EmailContact",
    "EmailStats",
    "PersonalKnowledgeSyncCheckpoint",
    "Entity",
    "EntityRelationship",
    "BotDirectMessageThread",
    "ConversationEvent",
]
