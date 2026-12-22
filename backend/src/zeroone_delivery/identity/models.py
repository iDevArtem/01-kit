from typing import Literal
from unicodedata import category

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from .credentials import username_key
from .mail import normalize_address

type Locale = Literal["en", "ru", "uk"]
type Theme = Literal["light", "dark"]


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Credentials(Input):
    username: str
    password: SecretStr = Field(min_length=1, max_length=512)

    @field_validator("username")
    @classmethod
    def valid_name(cls, value: str) -> str:
        username_key(value)
        return value


class Login(Input):
    username: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=512)
    factor: SecretStr | None = Field(default=None, max_length=64)

    @field_validator("username")
    @classmethod
    def identifier(cls, value):
        return normalize_address(value) if "@" in value else username_key(value)


class Signup(Credentials):
    signupCode: SecretStr | None = Field(default=None, max_length=128)
    locale: Locale = "en"
    theme: Theme = "light"


class Reset(Credentials):
    code: SecretStr = Field(min_length=1, max_length=128)
    factor: SecretStr | None = Field(default=None, max_length=64)


class EditProfile(Input):
    displayName: str = Field(min_length=1, max_length=80)
    locale: Locale
    theme: Theme
    version: int = Field(gt=0, le=2**53 - 1)

    @field_validator("displayName")
    @classmethod
    def clean(cls, value: str) -> str:
        if not value.strip() or any(category(c) in ("Cc", "Cs") or c in "\u202d\u202e" for c in value):
            raise ValueError("Invalid display name")
        return value.strip()


class Profile(EditProfile):
    timezone: str
    username: str


class SessionView(BaseModel):
    csrfToken: str
    user: Profile | None
    registration: Literal["open", "invite", "closed"] = "open"


class SignedIn(SessionView):
    user: Profile


class IssuedCode(SignedIn):
    recoveryCode: str = Field(repr=False)
