from dataclasses import dataclass
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from vibedebate.models.user import User
from vibedebate.models.enums import UserStatus


@dataclass
class UserRepository:
    session: AsyncSession

    async def get_or_create_user(
        self,
        subject: str,
        display_name: str | None,
    ) -> User:
        existing = await self.session.scalar(
            select(User).where(User.keycloak_sub == subject)
        )

        if existing is not None:
            return existing

        await self.session.execute(
            insert(User)
            .values(keycloak_sub=subject, display_name=display_name)
            .on_conflict_do_nothing(index_elements=[User.keycloak_sub])
        )

        return (
            await self.session.scalars(select(User).where(User.keycloak_sub == subject))
        ).one()

    async def get_user_by_id(
        self,
        user_id: UUID,
        *,
        for_update: bool = False,
    ) -> User | None:
        return await self.session.get(
            User, user_id, with_for_update=for_update, populate_existing=for_update
        )

    def set_display_name(self, user: User, name: str) -> None:
        user.display_name = name

    async def update_user_status(
        self,
        user: User,
        status: UserStatus,
    ) -> None:
        user.status = status
        await self.session.flush()
