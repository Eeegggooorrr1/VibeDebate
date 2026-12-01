import hmac
import secrets
from dataclasses import dataclass
from time import time

from altcha import Challenge, Payload, create_challenge, verify_solution

from .config import GuestProtectionSettings
from .exceptions import GuestChallengeInvalidError, GuestProtectionUnavailableError
from .interfaces import GuestChallengeRepository


@dataclass(frozen=True)
class GuestChallengeService:
    settings: GuestProtectionSettings
    used_challenges: GuestChallengeRepository

    async def issue(self, identity: str) -> Challenge:
        settings = self.settings
        signature_key, solution_key = self._keys()
        counter = settings.guest_altcha_minimum_trials + secrets.randbelow(
            settings.guest_altcha_maximum_trials - settings.guest_altcha_minimum_trials + 1
        )
        expires_at = int(time()) + settings.guest_altcha_challenge_ttl_seconds
        challenge = create_challenge(
            algorithm="PBKDF2/SHA-256",
            cost=settings.guest_altcha_pbkdf2_iterations,
            counter=counter,
            key_prefix_length=16,
            expires_at=expires_at,
            data={"guest": hmac.digest(signature_key, identity.encode(), "sha256").hex()},
            hmac_secret=signature_key,
            hmac_key_secret=solution_key,
        )
        await self.used_challenges.register(challenge.parameters.nonce, expires_at)
        return challenge

    async def verify_and_consume(self, identity: str, proof: str) -> None:
        signature_key, solution_key = self._keys()

        try:
            payload = Payload.from_base64(proof)
            parameters = payload.challenge.parameters
            expires_at = parameters.expires_at
            binding = hmac.digest(signature_key, identity.encode(), "sha256").hex()
            valid = (
                type(expires_at) is int
                and expires_at > time()
                and isinstance(parameters.data, dict)
                and parameters.data.get("guest") == binding
                and bool(parameters.key_signature)
                and verify_solution(payload, signature_key, hmac_key_secret=solution_key).verified
            )
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
            raise GuestChallengeInvalidError() from None

        if not valid or not await self.used_challenges.consume(parameters.nonce):
            raise GuestChallengeInvalidError()

    def _keys(self) -> tuple[bytes, bytes]:
        configured_secret = self.settings.guest_altcha_signing_secret
        secret = (configured_secret.get_secret_value() if configured_secret else "").encode()
        if len(secret) < 32:
            raise GuestProtectionUnavailableError()

        return (
            hmac.digest(secret, b"guest-altcha-challenge", "sha256"),
            hmac.digest(secret, b"guest-altcha-solution", "sha256"),
        )
