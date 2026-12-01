import logging
from dataclasses import dataclass
from datetime import date

from altcha import Challenge

from vibedebate.ai.guest.service import GuestDebateAI
from vibedebate.ai.providers.dto import AIUsage
from vibedebate.ai.providers.exceptions import AIError
from .budget import GuestCostPolicy
from .challenge import GuestChallengeService
from .config import GuestProtectionSettings
from .exceptions import (
    GuestBudgetExhaustedError,
    GuestChallengeRequiredError,
    GuestProtectionUnavailableError,
)
from .interfaces import GuestBudgetRepository, GuestRateLimits

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GuestDebateService:
    intelligence: GuestDebateAI
    rates: GuestRateLimits
    challenges: GuestChallengeService
    budget: GuestBudgetRepository
    costs: GuestCostPolicy
    settings: GuestProtectionSettings

    async def issue_challenge(self, identity: str) -> Challenge:
        try:
            await self.rates.check_challenge(identity)
            if await self.budget.is_exhausted(self.settings.daily_budget_usd_nanos):
                raise GuestBudgetExhaustedError()
            return await self.challenges.issue(identity)
        except GuestProtectionUnavailableError:
            logger.warning("Guest challenge issuance is unavailable")
            raise

    async def reply(self, identity: str, question: str, argument: str, proof: str | None) -> str:
        try:
            await self.rates.check_reply(identity)
            messages = self.intelligence.prepare(question, argument)
            amount = self.costs.reserve_for(messages, self.intelligence.settings.max_output_tokens)

            if self.settings.daily_budget_usd_nanos < amount:
                raise GuestBudgetExhaustedError()
            if proof is not None:
                await self.challenges.verify_and_consume(identity, proof)
            elif await self.rates.needs_challenge(identity):
                raise GuestChallengeRequiredError()

            day = await self.budget.reserve(amount, self.settings.daily_budget_usd_nanos)
        except GuestProtectionUnavailableError:
            logger.warning("Guest protection is unavailable")
            raise

        if day is None:
            raise GuestBudgetExhaustedError()

        try:
            result = await self.intelligence.reply(messages)
        except AIError as error:
            await self._settle(day, amount, error.usage)
            raise

        await self._settle(day, amount, result.usage)
        return result.content

    async def _settle(self, day: date, reserved: int, usage: AIUsage | None) -> None:
        actual = self.costs.bill(usage) if usage is not None else None
        if actual is None:
            return
        if actual > reserved:
            logger.error("Guest API usage exceeded reservation for %s", day)
        try:
            await self.budget.settle(day, reserved, actual)
        except GuestProtectionUnavailableError:
            logger.warning("Guest usage settlement failed for %s", day)
