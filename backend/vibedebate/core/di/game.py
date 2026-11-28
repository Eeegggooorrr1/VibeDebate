from dishka import Provider, Scope, provide

from vibedebate.ai.game.config import GameAISettings
from vibedebate.ai.game.service import GameIntelligence, GameJudge
from vibedebate.core.config.game import GameSettings
from vibedebate.services.game.policy import GamePolicy
from vibedebate.services.game.service import GameService


class GameProvider(Provider):
    intelligence = provide(GameIntelligence, scope=Scope.APP)
    judge = provide(GameJudge, scope=Scope.APP)
    policy = provide(GamePolicy, scope=Scope.APP)
    service = provide(GameService, scope=Scope.REQUEST)

    @provide(scope=Scope.APP)
    def ai_settings(self) -> GameAISettings:
        return GameAISettings()

    @provide(scope=Scope.APP)
    def settings(self) -> GameSettings:
        return GameSettings()
