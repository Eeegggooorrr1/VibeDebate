import time
from unittest.mock import AsyncMock

import httpx
from dishka import Provider, Scope, make_async_container, provide
from dishka.integrations.fastapi import FastapiProvider
from sqlalchemy import select

from tests.support.identity import PUBLIC, SETTINGS
from vibedebate.ai.analysis.interfaces import MessageAnalyzer
from vibedebate.ai.providers.interfaces import AIProvider
from vibedebate.cli.bootstrap.seed_service import SeedService
from vibedebate.core.config import SeedSettings, UserSettings
from vibedebate.core.config.analysis_worker import AnalysisWorkerSettings
from vibedebate.core.db import transaction
from vibedebate.core.di.config import ConfigProvider
from vibedebate.core.di.container import (
    ApplicationProvider,
    AuthenticationProvider,
    DebateProvider,
    InfrastructureProvider,
)
from vibedebate.models.catalog import Topic
from vibedebate.models.debate import Debate, DebateChat
from vibedebate.models.user import User
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.services.user.tokens import TokenVerifier


def build_debate_test_container(analyze=None, *, extra_providers=()):
    provider = AsyncMock(spec=AIProvider)
    analyzer = AsyncMock(spec=MessageAnalyzer)
    analyzer.evaluate_message.side_effect = analyze

    class Override(Provider):
        @provide(scope=Scope.APP, override=True)
        def identity_settings(self) -> UserSettings:
            return SETTINGS

        @provide(scope=Scope.APP, override=True)
        def verifier(self, client: httpx.AsyncClient) -> TokenVerifier:
            verifier = TokenVerifier(SETTINGS, client)
            verifier.keys, verifier.expires_at = [PUBLIC], time.monotonic() + 300
            return verifier

        @provide(scope=Scope.APP, override=True)
        def provider(self) -> AIProvider:
            return provider

        @provide(scope=Scope.APP, override=True)
        def analyzer(self) -> MessageAnalyzer:
            return analyzer

        @provide(scope=Scope.APP, override=True)
        def worker_settings(self) -> AnalysisWorkerSettings:
            return AnalysisWorkerSettings(
                scan_seconds=0.02,
                lease_seconds=0.5,
                renew_seconds=0.1,
                pending_grace_seconds=0,
                stream_duration_seconds=1,
            )

    return (
        make_async_container(
            ConfigProvider(),
            InfrastructureProvider(),
            ApplicationProvider(),
            DebateProvider(),
            *extra_providers,
            AuthenticationProvider(),
            FastapiProvider(),
            Override(),
        ),
        provider,
    )


async def setup_chat(factory, subject, *, mode="advanced"):
    async with transaction(factory) as session:
        await SeedService(session, SeedSettings()).load_data()
        user = User(keycloak_sub=subject)
        session.add(user)
        await session.flush()
        repo = DebateRepository(session)
        persona = await repo.get_available_opponent(None, 1)
        topic_id = await session.scalar(select(Topic.id).limit(1)) if mode == "basic" else None
        debate = await repo.insert_entity(
            Debate(
                user_id=user.id,
                mode=mode,
                topic_id=topic_id,
                custom_topic=None if topic_id else "Topic",
                topic_title="Topic",
                user_position="Yes",
                opponent_position="No",
            )
        )
        chat = await repo.insert_entity(
            DebateChat(
                debate_id=debate.id,
                user_id=user.id,
                side="attack",
                title="Argument",
                description="",
                seed_claim="Claim",
                user_role="attacker",
                opponent_persona_id=persona.id,
                difficulty=1,
            )
        )
        return user.id, chat.id
