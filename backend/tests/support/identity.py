import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwk, jwt

from vibedebate.core.config import UserSettings


PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = PRIVATE.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
)
PUBLIC = jwk.construct(
    PRIVATE.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ),
    algorithm="RS256",
).to_dict()
PUBLIC.update(kid="test", use="sig", alg="RS256")
SETTINGS = UserSettings(
    keycloak_issuer="https://user.test/realms/test",
    keycloak_jwks_url="https://user.test/certs",
    keycloak_audience="api",
    keycloak_client_id="web",
    _env_file=None,
)


def token(subject="alice", roles=None, **changes):
    claims = {
        "sub": subject,
        "iss": SETTINGS.keycloak_issuer,
        "aud": "api",
        "iat": int(time.time()),
        "exp": int(time.time()) + 120,
        "typ": "Bearer",
        "resource_access": {"api": {"roles": roles if roles is not None else ["user"]}},
    }
    claims.update(changes)
    return jwt.encode(claims, PEM, algorithm="RS256", headers={"kid": "test"})
