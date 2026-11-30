from vibedebate.core.exceptions import UnprocessableEntityError

from .dto import SubtopicRefusalReason


class SubtopicRejectedError(UnprocessableEntityError):
    def __init__(self, reason: SubtopicRefusalReason):
        messages = {
            "unrelated": "The subtopic is unrelated to this debate",
            "not_debatable": "The subtopic needs a question or claim to debate",
            "position_conflict": "The subtopic conflicts with the assigned positions",
        }
        super().__init__(messages[reason], code=f"chat_topic_{reason}")
