from dishka import AsyncContainer, make_async_container
from dishka.integrations.fastapi import FastapiProvider
from .debate import DebateProvider
from .config import ConfigProvider
from .infrastructure import InfrastructureProvider
from .application import ApplicationProvider
from .authentication import AuthenticationProvider
from .game import GameProvider
from .guest import GuestProvider


def build_container() -> AsyncContainer:
    return make_async_container(
        ConfigProvider(),
        InfrastructureProvider(),
        ApplicationProvider(),
        DebateProvider(),
        GameProvider(),
        GuestProvider(),
        AuthenticationProvider(),
        FastapiProvider(),
    )
