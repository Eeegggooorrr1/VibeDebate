from functools import wraps


def retry_ai_operation(method):
    @wraps(method)
    async def wrapped(self, *args, **kwargs):
        return await self.retry.run(lambda: method(self, *args, **kwargs))

    return wrapped
