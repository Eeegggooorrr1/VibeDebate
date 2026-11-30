import logging
from dataclasses import dataclass

from vibedebate.ai.providers.exceptions import AIError
from vibedebate.ai.summary.builder import ChatContextBuilder
from vibedebate.ai.summary.dto import SummaryState, ContextWindow
from vibedebate.ai.summary.policy import ContextCompressionPolicy
from vibedebate.ai.summary.service import ContextSummarizer
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.repositories.debates.context_summary import ChatContextSummaryRepository


@dataclass
class ContextCompressionService:
    repository: ChatContextSummaryRepository
    summarizer: ContextSummarizer
    policy: ContextCompressionPolicy
    builder: ChatContextBuilder
    usage: AIUsageContext

    async def prepare_compressed_context(
        self,
        chat_id,
        owner,
        debate_id,
        history,
        prefix,
        context,
        state: SummaryState | None = None,
    ):
        state = state or await self.repository.get(chat_id)
        persist = (
            not state or state.covered_through_sequence_no < history[-1].sequence_no
        )
        if not persist:
            state = None
        while True:
            tail = [
                m
                for m in history
                if not state or m.sequence_no > state.covered_through_sequence_no
            ]
            messages = self.builder.build_prompt_history(history, state)
            if not self.policy.should_compress(prefix + messages, len(tail)):
                return ContextWindow(messages, state)
            candidates = tail[: -self.policy.settings.compression_keep_messages]
            batch = []
            size = 0
            for message in candidates:
                if (
                    size + len(message.content)
                    > self.policy.settings.compression_batch_chars
                ):
                    break
                batch.append(message)
                size += len(message.content)
            if not batch or size < self.policy.settings.compression_min_batch_chars:
                return ContextWindow(messages, state)
            try:
                with self.usage.scope(
                    owner, "context_summary", chat_id=chat_id, debate_id=debate_id
                ):
                    summary, _ = await self.summarizer.summarize(
                        {
                            key: context[key]
                            for key in (
                                "topic",
                                "side",
                                "seed_claim",
                                "user_position",
                                "opponent_position",
                            )
                            if key in context
                        },
                        [
                            dict(id=str(m.id), role=m.role, content=m.content)
                            for m in batch
                        ],
                        state.summary if state else None,
                    )
            except AIError:
                logging.getLogger(__name__).warning(
                    "Context compression failed; retaining complete available context"
                )
                return ContextWindow(messages, state)
            version = state.version if state else 0
            through = batch[-1].sequence_no
            if persist and not await self.repository.save(
                chat_id, summary, through, version
            ):
                current = await self.repository.get(chat_id)
                if (
                    current
                    and current.covered_through_sequence_no < history[-1].sequence_no
                ):
                    return ContextWindow(self.builder.build_prompt_history(history, current), current)
                persist = False
            state = SummaryState(
                summary=summary,
                covered_through_sequence_no=through,
                version=version + 1,
            )
