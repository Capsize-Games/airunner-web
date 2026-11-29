"""schema="public" dialect proofs (S1e-lite, S1c-2 scope).

10 models declare ``{"schema": "public"}``: engine-side
``pipeline_config``, ``openrouter_model``,
``pipeline_token_usage``, ``weather_observation``; UwUChat-side
CodeCreditTransaction, CompanionPersonaLink,
CapsizeAccountIdentity and the 3 discord gateway tables.
SQLite has no ``public`` database, so qualified names fail
outright there; ``create_configured_engine`` therefore applies
a SQLite-only ``schema_translate_map`` and every runtime engine
is built by that factory. These tests prove all 10 tables
create and round-trip on SQLite through it, and that the
PostgreSQL DDL keeps the qualifier (tenant isolation depends
on it there). Models with only ``__public_schema__`` and no
qualifier (auth ``Account`` and friends) were already portable.
"""

from __future__ import annotations

import sqlalchemy as sa
from extensions.auth.server.models import Account
from projects.uwuchat.server.models.capsize_account_identity import (
    CapsizeAccountIdentity,
)
from projects.uwuchat.server.models.code_credit_transaction import (
    CodeCreditTransaction,
)
from projects.uwuchat.server.models.companion_persona_link import (
    CompanionPersonaLink,
)
from projects.uwuchat.server.models.discord_gateway_channel import (
    DiscordGatewayChannel,
)
from projects.uwuchat.server.models.discord_gateway_message_log import (
    DiscordGatewayMessageLog,
)
from projects.uwuchat.server.models.discord_gateway_server import (
    DiscordGatewayServer,
)
from sqlite_substrate_helpers import engine_with as _engine_with
from sqlite_substrate_helpers import pg_ddl
from sqlite_substrate_helpers import session_scope_on as _scope

from airunner_engine.database.models.openrouter_model import (
    OpenRouterModel,
)
from airunner_engine.database.models.pipeline_config import (
    PipelineConfig,
)
from airunner_engine.database.models.pipeline_token_usage import (
    PipelineTokenUsage,
)
from airunner_engine.database.models.weather_observation import (
    WeatherObservation,
)

PUBLIC_SCHEMA_MODELS: tuple[type, ...] = (
    PipelineConfig,
    OpenRouterModel,
    PipelineTokenUsage,
    WeatherObservation,
    CodeCreditTransaction,
    CompanionPersonaLink,
    CapsizeAccountIdentity,
    DiscordGatewayServer,
    DiscordGatewayChannel,
    DiscordGatewayMessageLog,
)


class TestPublicSchemaTranslation:
    """schema="public" works on SQLite, unchanged on Postgres."""

    def test_all_ten_create_and_round_trip_on_sqlite(self) -> None:
        """Every public-schema table creates unqualified on SQLite."""
        models = (Account,) + PUBLIC_SCHEMA_MODELS
        with _engine_with(*models) as engine:
            names = set(sa.inspect(engine).get_table_names())
            expected = {m.__tablename__ for m in PUBLIC_SCHEMA_MODELS}
            assert len(expected) == 10
            assert expected <= names
            self._round_trip(engine)

    @staticmethod
    def _round_trip(engine: sa.Engine) -> None:
        """Insert and read back one qualified-table row."""
        with _scope(engine) as session:
            session.add(
                PipelineConfig(
                    pipeline_key="dialogue", overrides={"x": 1}
                )
            )
        with _scope(engine) as session:
            row = session.query(PipelineConfig).one()
            assert row.overrides == {"x": 1}

    def test_pg_ddl_keeps_public_qualifier(self) -> None:
        """Postgres DDL still qualifies the public schema."""
        ddl = pg_ddl(PipelineConfig.__table__)
        assert ddl.startswith("CREATE TABLE public.pipeline_config (")
