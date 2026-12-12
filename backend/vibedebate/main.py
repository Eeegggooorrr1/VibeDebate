import asyncio
import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from fastapi import FastAPI
from dishka import AsyncContainer
from dishka.integrations.fastapi import setup_dishka
from vibedebate.core.config.http import HTTPSettings
from vibedebate.core.di.container import build_container
from vibedebate.core.exceptions import AppError
from vibedebate.handlers.errors import app_error_handler
from vibedebate.handlers.user import router as user_router
from vibedebate.handlers.catalog import router as catalog_router
from vibedebate.handlers.health import router as health_router
from vibedebate.handlers.debate import router as debate_router
from vibedebate.handlers.admin import router as admin_router
from vibedebate.handlers.usage import router as usage_router
from vibedebate.handlers.payments import router as payments_router
from vibedebate.handlers.game import router as game_router
from vibedebate.handlers.guest import router as guest_router
from vibedebate.services.debate.analysis import AnalysisService
from vibedebate.services.debate.analysis_events import AnalysisEvents
from vibedebate.services.payments.service import PaymentService


def create_app(
    container: AsyncContainer | None = None,
) -> FastAPI:
    container = container or build_container()

    @asynccontextmanager
    async def lifespan(
        app: FastAPI,
    ) -> AsyncIterator[None]:
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
        )

        tasks = []
        try:
            analyses = await container.get(AnalysisService)
            events = await container.get(AnalysisEvents)
            payments = await container.get(PaymentService)
            tasks = [
                asyncio.create_task(analyses.recover_pending_analyses()),
                asyncio.create_task(events.listen_for_analysis_notifications()),
                asyncio.create_task(payments.reconcile_pending()),
            ]
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await container.close()

    docs_enabled = HTTPSettings().api_docs_enabled
    app = FastAPI(
        title="VibeDebate",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.include_router(health_router)
    app.include_router(user_router)
    app.include_router(catalog_router)
    app.include_router(debate_router)
    app.include_router(admin_router)
    app.include_router(usage_router)
    app.include_router(payments_router)
    app.include_router(game_router)
    app.include_router(guest_router)
    app.add_exception_handler(AppError, app_error_handler)
    setup_dishka(container, app)

    return app
