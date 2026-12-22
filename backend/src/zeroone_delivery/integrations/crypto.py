"""Ключи шифрования задаёт владелец среды. В MongoDB хранится только конверт."""

import json
import os
import secrets
from base64 import b64decode, b64encode, urlsafe_b64decode, urlsafe_b64encode

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, Field, SecretStr

from zeroone_delivery.core.features import Connections
from zeroone_delivery.identity.sessions import derive_key


class Envelope(BaseModel):
    key_id: str
    nonce: str
    ciphertext: str = Field(repr=False)


class PkceCipher:
    """Содержимое операции доступно только с её ID и тем же сеансом."""

    def __init__(self, secret: str):
        self._cipher = AESGCM(derive_key(secret, "oidc:pkce:v1"))

    @staticmethod
    def _aad(session_id: str, challenge_id: str) -> bytes:
        return f"oidc:pkce:v1:{session_id}:{challenge_id}".encode()

    def seal(self, session_id: str, challenge_id: str, verifier: str, nonce: str) -> str:
        iv = secrets.token_bytes(12)
        data = (verifier + "." + nonce).encode()
        encrypted = self._cipher.encrypt(iv, data, self._aad(session_id, challenge_id))
        return "v1." + urlsafe_b64encode(iv + encrypted).decode()

    def open(self, session_id: str, challenge_id: str, sealed: str) -> tuple[str, str]:
        version, payload = sealed.split(".", 1)
        if version != "v1":
            raise ValueError("Неизвестная версия ключа PKCE")
        raw = urlsafe_b64decode(payload)
        data = self._cipher.decrypt(raw[:12], raw[12:], self._aad(session_id, challenge_id))
        verifier, nonce = data.decode().split(".", 1)
        return verifier, nonce


def cipher(cfg: Connections, key_id: str) -> AESGCM:
    key = cfg.provider_encryption_keys.get(key_id)
    if not key_id or not key:
        raise ValueError("Нет ключа шифрования")
    raw = b64decode(key.get_secret_value(), validate=True)
    if len(raw) != 32:
        raise ValueError("Нужен ключ AES-256")
    return AESGCM(raw)


def context(connection: str, provider: str, url: str, generation: int, key_id: str) -> bytes:
    return json.dumps(["connection.v1", connection, provider, url, generation, key_id]).encode()


def seal(
    cfg: Connections,
    value: SecretStr,
    connection: str,
    provider: str,
    url: str,
    generation: int,
) -> Envelope:
    key_id = cfg.provider_active_key_id
    aad = context(connection, provider, url, generation, key_id)
    nonce = os.urandom(12)
    encrypted = cipher(cfg, key_id).encrypt(nonce, value.get_secret_value().encode(), aad)
    return Envelope(
        key_id=key_id, nonce=b64encode(nonce).decode(), ciphertext=b64encode(encrypted).decode()
    )


def unseal(
    cfg: Connections,
    envelope: Envelope,
    connection: str,
    provider: str,
    url: str,
    generation: int,
) -> SecretStr:
    aad = context(connection, provider, url, generation, envelope.key_id)
    try:
        data = cipher(cfg, envelope.key_id).decrypt(
            b64decode(envelope.nonce, validate=True),
            b64decode(envelope.ciphertext, validate=True),
            aad,
        )
        return SecretStr(data.decode())
    except (ValueError, InvalidTag):
        raise ValueError("Доступ к секрету подключения невозможен") from None
