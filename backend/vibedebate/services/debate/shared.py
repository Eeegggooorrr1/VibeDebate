from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.models.debate import Debate
from vibedebate.models.enums import UserStatus
from vibedebate.repositories.accounts.user import UserRepository
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.services.user.exceptions import UserDeletedError


async def resolve_active_user_id(
    session: AsyncSession,
    current: CurrentUser,
) -> UUID:
    user = await UserRepository(session).get_or_create_user(
        current.subject, current.display_name
    )

    if user.status == UserStatus.DELETED:
        raise UserDeletedError()

    return user.id


def build_debate_prompt_context(
    debate: Debate,
) -> dict[str, Any]:
    return {
        "topic": debate.topic_title,
        "user_position": debate.user_position,
        "opponent_position": debate.opponent_position,
    }
