from vibedebate.core.exceptions import (
    AppError,
    ForbiddenError,
    ServiceUnavailableError,
    UnprocessableEntityError,
)


class GuestRateLimitedError(AppError):
    status_code = 429
    code = "guest_rate_limited"
    message = "Too many guest requests"


class GuestBudgetExhaustedError(AppError):
    status_code = 429
    code = "guest_daily_budget_exhausted"
    message = "The guest debate budget is exhausted"


class GuestChallengeRequiredError(ForbiddenError):
    code = "guest_challenge_required"
    message = "Guest verification is required"


class GuestChallengeInvalidError(ForbiddenError):
    code = "guest_challenge_invalid"
    message = "Guest verification has expired or is invalid"


class GuestProtectionUnavailableError(ServiceUnavailableError):
    code = "guest_protection_unavailable"
    message = "Guest debate protection is temporarily unavailable"


class GuestInputTooLargeError(UnprocessableEntityError):
    code = "guest_input_too_large"
    message = "The guest debate input is too large"
