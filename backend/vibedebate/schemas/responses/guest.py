from pydantic import BaseModel


class GuestReplyResponse(BaseModel):
    reply: str
