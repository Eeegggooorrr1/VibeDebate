from dataclasses import dataclass

from vibedebate.ai.debates.dto import ChatSeed
from vibedebate.ai.generation.budget import ContextBudgetPolicy
from vibedebate.ai.generation.exceptions import ContextLimitExceededError
from vibedebate.ai.opponent.service import OpponentReplyService
from vibedebate.ai.providers.dto import AISource
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.schemas.internal.debate import PreparedTurn


@dataclass(frozen=True)
class DebateWebSearch:
    opponent: OpponentReplyService
    usage: AIUsageContext
    context_budget: ContextBudgetPolicy

    async def needs_separate_research(self, turn: PreparedTurn, seed: ChatSeed | None) -> bool:
        options = turn.stream_options
        if not options or not options.web_search:
            return False

        context = self._context(turn, seed)
        with self._scope(turn, "opponent_search_decision"):
            needed = await self.opponent.should_search(
                context=context, argument=turn.user.content, previous_reply=self._previous_reply(turn)
            )
        if not needed:
            self._without_search(turn, context)
        return needed and options.model == "deepseek-v4-pro"

    async def attach_evidence(self, turn: PreparedTurn, seed: ChatSeed | None) -> list[AISource]:
        context = self._context(turn, seed)
        with self._scope(turn, "opponent_web_research"):
            evidence = await self.opponent.research(
                context=context, argument=turn.user.content, previous_reply=self._previous_reply(turn)
            )
        self._without_search(turn, context)
        instruction = self.opponent.build_reply_instruction(
            context | {"web_evidence": evidence.text if evidence else ""}
        )
        try:
            self.context_budget.ensure_prompt_fits_context([instruction, *turn.messages[1:]])
        except ContextLimitExceededError:
            return []
        turn.messages[0] = instruction
        return evidence.sources if evidence else []

    def _without_search(self, turn: PreparedTurn, context: dict) -> None:
        context.pop("web_search_date", None)
        turn.stream_options = turn.stream_options.model_copy(update={"web_search": False})
        turn.messages[0] = self.opponent.build_reply_instruction(context)

    def _scope(self, turn: PreparedTurn, operation: str):
        return self.usage.scope(
            turn.user_id, operation, debate_id=turn.debate_id,
            chat_id=turn.user.chat_id, message_id=turn.response.id,
        )

    @staticmethod
    def _context(turn: PreparedTurn, seed: ChatSeed | None) -> dict:
        return turn.context | ({"seed_claim": seed.seed_claim} if seed else {})

    @staticmethod
    def _previous_reply(turn: PreparedTurn) -> str:
        return next(
            (message.content for message in reversed(turn.history) if message.role == "assistant"),
            "",
        )
