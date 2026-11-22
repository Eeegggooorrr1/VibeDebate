from vibedebate.core.exceptions import UnprocessableEntityError


class AIContentBlockedError(UnprocessableEntityError):
    code = "ai_content_blocked"
    message = "Content is prohibited by the configured policy"

    def __init__(self, *args, usage=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usage = usage
