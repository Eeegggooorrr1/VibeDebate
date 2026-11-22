from dataclasses import dataclass


@dataclass(frozen=True)
class AdminAnalyticsSettings:
    hourly_requests: int = 40
    min_failures: int = 5
    failure_share: float = 0.25
    blocked_requests: int = 3
    daily_tokens: int = 500_000
