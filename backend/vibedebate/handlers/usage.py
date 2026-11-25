from typing import Literal

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Response

from vibedebate.core.auth.annotations import AuthenticatedUser
from vibedebate.schemas.responses.usage import UsageReport
from vibedebate.services.usage import UsageService

router = APIRouter(prefix="/api/v1/me", route_class=DishkaRoute, tags=["usage"])


@router.get("/usage")
async def usage(
    user: AuthenticatedUser,
    service: FromDishka[UsageService],
    period: Literal["week", "month"] = "week",
) -> UsageReport:
    return await service.report(user, period)


@router.post("/subscription/demo", status_code=204)
async def activate(user: AuthenticatedUser, service: FromDishka[UsageService]):
    await service.activate(user)
    return Response(status_code=204)


@router.delete("/subscription", status_code=204)
async def cancel(user: AuthenticatedUser, service: FromDishka[UsageService]):
    await service.cancel(user)
    return Response(status_code=204)
