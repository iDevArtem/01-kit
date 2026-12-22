import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from authlib.oauth2.rfc7636 import create_s256_code_challenge
from authlib.oidc.core import CodeIDToken
from cryptography.exceptions import InvalidTag
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet

from zeroone_delivery.core.errors import Problem

from .crypto import PkceCipher

CALLBACK = "/auth/return"
TELEGRAM = "https://oauth.telegram.org"
GOOGLE = "https://accounts.google.com"


class Forbidden(ValueError):
    pass


@dataclass(frozen=True, slots=True, repr=False)
class Oidc:
    provider: str
    origin: str
    client_id: str
    client_secret: str
    cipher: PkceCipher

    @property
    def issuer(self):
        return TELEGRAM if self.provider == "telegram" else GOOGLE

    def prepare(self, session_id: str, challenge_id: str, state: str) -> tuple[str, str]:
        verifier, nonce = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
        sealed = self.cipher.seal(session_id, challenge_id, verifier, nonce)
        query = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": self.origin + CALLBACK,
                "response_type": "code",
                "scope": "openid profile" if self.provider == "telegram" else "openid",
                "state": state,
                "nonce": nonce,
                "code_challenge_method": "S256",
                "code_challenge": create_s256_code_challenge(verifier),
            }
        )
        return (
            TELEGRAM + "/auth?" if self.provider == "telegram" else GOOGLE + "/o/oauth2/v2/auth?"
        ) + query, sealed

    async def exchange(
        self, session_id: str, challenge_id: str, sealed: str, code: str
    ) -> tuple[str, int | None]:
        try:
            verifier, nonce = self.cipher.open(session_id, challenge_id, sealed)
            async with httpx.AsyncClient(timeout=10, follow_redirects=False, trust_env=False) as client:
                response = await client.post(
                    TELEGRAM + "/token"
                    if self.provider == "telegram"
                    else "https://oauth2.googleapis.com/token",
                    auth=(self.client_id, self.client_secret) if self.provider == "telegram" else None,
                    data={
                        **({"client_secret": self.client_secret} if self.provider == "google" else {}),
                        "grant_type": "authorization_code",
                        "client_id": self.client_id,
                        "code": code,
                        "code_verifier": verifier,
                        "redirect_uri": self.origin + CALLBACK,
                    },
                )
                if response.status_code in (400, 401, 403):
                    raise Forbidden
                tokens = response.raise_for_status().json()
                # Только фиксированный JWKS. Заголовок токена не выбирает источник ключей.
                keys = await client.get(
                    TELEGRAM + "/.well-known/jwks.json"
                    if self.provider == "telegram"
                    else "https://www.googleapis.com/oauth2/v3/certs"
                )
                jwks = KeySet.import_key_set(keys.raise_for_status().json())
            signed = jwt.decode(tokens["id_token"], jwks, algorithms=["RS256"])
            claims = CodeIDToken(
                signed.claims,
                signed.header,
                {"iss": {"value": self.issuer}, "aud": {"value": self.client_id}},
                {
                    "client_id": self.client_id,
                    "nonce": nonce,
                    "access_token": tokens.get("access_token"),
                },
            )
            claims.validate(leeway=0)
            subject = claims["sub"]
            if (
                not isinstance(subject, str)
                or not subject.strip()
                or claims["iss"] != self.issuer
                or claims["aud"] not in (self.client_id, [self.client_id])
                or claims.get("nonce") != nonce
                or claims.get("azp", self.client_id) != self.client_id
                or len(subject) > 255
                or claims["exp"] <= time.time()
                or claims["iat"] > time.time()
            ):
                raise Forbidden
            telegram_id = claims.get("id") if self.provider == "telegram" else None
            if self.provider == "telegram" and (
                type(telegram_id) is not int or not 0 < telegram_id < 2**53
            ):
                raise Forbidden
            return subject, telegram_id
        except httpx.HTTPError:
            raise Problem(503, "integration.offline") from None
        except (InvalidTag, JoseError, ValueError, TypeError, KeyError, AttributeError):
            raise Problem(401, "external.invalid") from None
