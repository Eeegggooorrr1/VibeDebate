from typing import Annotated
from uuid import UUID

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Query

from vibedebate.core.auth.annotations import AdminUser
from vibedebate.schemas.requests.admin import (
    DateRange,
    EventQuery,
    UsageQuery,
    UserListQuery,
)
from vibedebate.schemas.responses.admin import (
    DashboardReport,
    EventList,
    UsageReport,
    UserDetails,
    UserList,
)
from vibedebate.services.admin_analytics import AdminAnalyticsService

router = APIRouter(prefix="/api/v1/admin", route_class=DishkaRoute, tags=["admin"])


@router.get("/dashboard")
async def dashboard(
    query: Annotated[DateRange, Query()],
    user: AdminUser,
    service: FromDishka[AdminAnalyticsService],
) -> DashboardReport:
    return await service.activity.report(query)


@router.get("/usage")
async def usage(
    query: Annotated[UsageQuery, Query()],
    user: AdminUser,
    service: FromDishka[AdminAnalyticsService],
) -> UsageReport:
    return await service.usage.report(query)


@router.get("/events")
async def events(
    query: Annotated[EventQuery, Query()],
    user: AdminUser,
    service: FromDishka[AdminAnalyticsService],
) -> EventList:
    return await service.usage.events(query)


@router.get("/users")
async def users(
    query: Annotated[UserListQuery, Query()],
    user: AdminUser,
    service: FromDishka[AdminAnalyticsService],
) -> UserList:
    return await service.users.directory(query)


@router.get("/users/{user_id}")
async def user_details(
    user_id: UUID,
    query: Annotated[UsageQuery, Query()],
    user: AdminUser,
    service: FromDishka[AdminAnalyticsService],
) -> UserDetails:
    return await service.user_details(user_id, query)
