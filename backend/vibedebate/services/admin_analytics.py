from dataclasses import dataclass
from uuid import UUID

from vibedebate.repositories.administration.activity import AdminActivityRepository
from vibedebate.repositories.administration.usage import AdminUsageRepository
from vibedebate.repositories.administration.users import AdminUserRepository
from vibedebate.schemas.requests.admin import UsageQuery, UserListQuery
from vibedebate.schemas.responses.admin import UserDetails
from vibedebate.services.user.exceptions import UserNotFoundError


@dataclass
class AdminAnalyticsService:
    activity: AdminActivityRepository
    usage: AdminUsageRepository
    users: AdminUserRepository

    async def user_details(self, user_id: UUID, query: UsageQuery) -> UserDetails:
        directory = await self.users.directory(
            UserListQuery(
                date_from=query.date_from, date_to=query.date_to, user_id=user_id
            )
        )
        if not directory.items:
            raise UserNotFoundError()
        return UserDetails(
            user=directory.items[0],
            activity=await self.activity.report(query, user_id),
            usage=await self.usage.report(query, user_id),
            moderation=await self.users.moderation(user_id),
        )
