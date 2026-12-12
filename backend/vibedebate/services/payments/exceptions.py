from vibedebate.core.exceptions import AppError


class CheckoutUnavailableError(AppError):
    status_code = 503
    code = "checkout_unavailable"
    message = "Checkout is unavailable"


class PaymentProviderError(AppError):
    status_code = 502
    code = "payment_provider_error"
    message = "Could not verify the payment with the provider"


class PaymentNotFoundError(AppError):
    status_code = 404
    code = "payment_not_found"
    message = "Payment not found"


class SubscriptionAlreadyActiveError(AppError):
    status_code = 409
    code = "subscription_already_active"
    message = "The subscription is already active"


class CheckoutReviewRequiredError(AppError):
    status_code = 409
    code = "checkout_review_required"
    message = "An earlier checkout needs reconciliation"
