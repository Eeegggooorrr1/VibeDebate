from vibedebate.core.exceptions import UnprocessableEntityError

from .dto import DebateSetupIssue, SubtopicRefusalReason


class DebateSetupRejectedError(UnprocessableEntityError):
    def __init__(self, issue: DebateSetupIssue):
        messages = {
            "topic": "The topic needs a question or claim to debate",
            "user_position": "The user's position must be coherent and relevant to the topic",
            "opponent_position": "The opponent's position must be coherent and relevant to the topic",
            "no_disagreement": "The two positions need a substantive disagreement",
        }
        super().__init__(messages[issue], code=f"debate_setup_{issue}")


class SubtopicRejectedError(UnprocessableEntityError):
    def __init__(self, reason: SubtopicRefusalReason):
        messages = {
            "unrelated": "The subtopic is unrelated to this debate",
            "not_debatable": "The subtopic needs a question or claim to debate",
            "position_conflict": "The subtopic conflicts with the assigned positions",
        }
        super().__init__(messages[reason], code=f"chat_topic_{reason}")
