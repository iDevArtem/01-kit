import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from .features import Connections, Features


class S3Options(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, frozen=True)
    s3_endpoint: str = Field(pattern=r"^(https://[a-zA-Z0-9.-]+|http://127\.0\.0\.1)(:[0-9]+)?$")
    s3_access_key_id: SecretStr = Field(min_length=1)
    s3_secret_access_key: SecretStr = Field(min_length=1)
    s3_bucket: str = Field(pattern=r"^[A-Za-z0-9.-]{3,63}$")
    s3_region: str = "us-east-1"
    s3_prefix: str = Field(default="kit-development", pattern=r"^[a-zA-Z0-9_-]+$")
    dependency_timeout_seconds: int = Field(default=10, ge=1, le=15)
    direct: bool = False

    @property
    def target(self):
        return self.model_dump(include={"s3_endpoint", "s3_bucket", "s3_prefix"})


class SmtpOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, frozen=True)
    smtp_host: str = Field(pattern=r"^[A-Za-z0-9.-]+$")
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_user: str = Field(min_length=1, repr=False)
    smtp_password: SecretStr = Field(min_length=1)
    smtp_from: str = Field(pattern=r"^[A-Za-z0-9._+-]+@[a-zA-Z0-9.-]+$")


class RecoveryKeys(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, frozen=True)
    connections: Connections = Field(default_factory=Connections, repr=False)
    session_secret: SecretStr | None = Field(default=None, min_length=43, repr=False)
    factor_keys: tuple[SecretStr, ...] = Field(default=(), repr=False)

    @field_validator("factor_keys")
    @classmethod
    def strong_keys(cls, keys):
        if any(len(key.get_secret_value()) < 43 for key in keys):
            raise ValueError("Invalid key length")
        return keys


class BaseSettings(RecoveryKeys):
    product_name: str = Field(default="01.delivery", min_length=1, max_length=70, pattern=r"^[^\p{C}]+$")
    origin: str
    database: str
    account_smtp: SmtpOptions | None = None
    modules: Features = Field(default_factory=Features)

    @model_validator(mode="after")
    def validate_connections(self):
        if self.modules.identity and not self.session_secret:
            raise ValueError("Missing session secret")
        self.connections.validate_for(self.modules)
        return self

    mongo_uri: str = Field(repr=False)
    registration: Literal["open", "invite", "closed"] = "open"
    mail_folder: Path | None = None
    object_folder: Path | None = None
    object_volume_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    s3: S3Options | None = None
    smtp: SmtpOptions | None = None
    quota_bytes: int = Field(default=64 * 1024 * 1024, ge=1)

    @property
    def email_driver(self):
        return "smtp" if self.smtp else "local"


class Settings(BaseSettings):
    origin: str = Field(pattern=r"^http://127\.0\.0\.1:[0-9]{4,5}$")
    database: str = Field(pattern=r"^(kit_development|test_[0-9a-f]{32})$")

    @field_validator("mongo_uri")
    @classmethod
    def isolated_mongo(cls, value: str) -> str:
        if not re.fullmatch(
            r"mongodb://127\.0\.0\.1:[0-9]{4,5}/\?replicaSet=kit_local&directConnection=true", value
        ):
            raise ValueError("Expected an isolated local replica")
        return value

    @property
    def cookie_name(self):
        return "kit_session_" + self.origin.rsplit(":", 1)[-1]
