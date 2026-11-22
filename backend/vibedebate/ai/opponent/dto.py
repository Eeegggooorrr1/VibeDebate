from vibedebate.ai.providers.dto import AIChunk


class OpponentChunk(AIChunk):
    user_victory: bool = False
