import hashlib
import hmac
import re
import secrets
import unicodedata
from functools import cache
from pathlib import Path
from typing import Literal

USERNAME_PATTERN = r"^[A-Za-z0-9_]{3,32}$"
RESERVED = ("admin", "root", "system", "support")
MIN_PASSWORD = 15
MAX_PASSWORD = 128
type Purpose = Literal["recovery", "signup", "backup", "email"]


def username_key(username: str) -> str:
    if not re.fullmatch(USERNAME_PATTERN, username) or username.lower() in RESERVED:
        raise ValueError("Недопустимое имя пользователя")
    return username.lower()


@cache
def _blocked() -> frozenset[str]:
    path = Path(__file__).with_name("common-passwords.txt")
    values = frozenset(
        line for line in path.read_text().splitlines() if line and not line.startswith("#")
    )
    if not values or not all(re.fullmatch("[a-f0-9]{64}", line) for line in values):
        raise RuntimeError("Повреждён список распространённых паролей")
    return values


def normalize_password(password: str) -> str:
    return unicodedata.normalize("NFC", password)


def new_password(password: str) -> str:
    value = normalize_password(password)
    if not MIN_PASSWORD <= len(value) <= MAX_PASSWORD:
        raise ValueError(f"Длина пароля должна быть от {MIN_PASSWORD} до {MAX_PASSWORD} символов")
    if hashlib.sha256(value.casefold().encode()).hexdigest() in _blocked():
        raise ValueError("Слишком распространённый пароль")
    return value


def create_code() -> str:
    return secrets.token_urlsafe(16)


def code_digest(key: bytes, purpose: Purpose, code: str) -> str:
    return hmac.digest(key, f"01delivery:v1:{purpose}:{code}".encode(), "sha256").hex()


def check_code(key: bytes, purpose: Purpose, code: str, stored: str) -> bool:
    return hmac.compare_digest(code_digest(key, purpose, code), stored)
