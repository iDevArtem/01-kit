"""Public product capabilities and private configuration are deliberately separate."""

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

_source = tomllib.loads(Path(__file__).with_name("profiles.toml").read_text())
PRESETS = _source["presets"]
DEFAULT = _source["default"]
type ProfileName = Literal[*PRESETS]


class Features(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    profile: ProfileName = DEFAULT
    identity: bool = True
    accountEmail: bool = True
    collaboration: bool = True
    storage: bool = True
    notifications: bool = True
    worker: bool = True
    apiKeys: bool = True
    google: bool = False
    telegram: bool = False
    miniApp: bool = False
    bots: bool = False
    telegramDelivery: bool = False

    @model_validator(mode="after")
    def compatible(self):
        for enabled, needed in (
            ("storage", "worker"),
            ("notifications", "worker"),
            *(
                (flag, "identity")
                for flag in (
                    "accountEmail",
                    "collaboration",
                    "notifications",
                    "storage",
                    "google",
                    "telegram",
                )
            ),
            ("apiKeys", "collaboration"),
            ("bots", "collaboration"),
            ("bots", "worker"),
            ("miniApp", "telegram"),
            ("telegramDelivery", "telegram"),
            ("telegramDelivery", "notifications"),
        ):
            if getattr(self, enabled) and not getattr(self, needed):
                raise ValueError(f"{enabled} requires {needed}")
        return self


def features(config, override=None):
    profile = override if override is not None else config.get("profile", DEFAULT)
    if not isinstance(profile, str) or profile not in PRESETS:
        raise ValueError("Unknown product profile")
    modules = config.get("modules", {})
    if not isinstance(modules, dict) or "profile" in modules:
        raise ValueError("Expected module flags")
    return Features(profile=profile, **(PRESETS[profile] | modules))


class Provider(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)
    client_id: str = Field(min_length=1, max_length=256, pattern=r"^[a-zA-Z0-9._-]+$")
    client_secret: SecretStr = Field(min_length=1, repr=False)


class Connections(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)
    google: Provider | None = None
    telegram: Provider | None = None
    bot_token: SecretStr | None = Field(default=None, repr=False)
    webhook_secret: SecretStr | None = Field(default=None, repr=False)
    provider_encryption_keys: dict[str, SecretStr] = Field(default_factory=dict, repr=False)
    provider_active_key_id: str = Field(default="", pattern=r"^[a-zA-Z0-9_-]{0,64}$")

    def validate_for(self, modules):
        import re
        from base64 import b64decode

        for name in ("google", "telegram"):
            if getattr(modules, name) and not getattr(self, name):
                raise ValueError(f"Missing credentials for {name}")
        if modules.telegram and not re.fullmatch(r"[1-9][0-9]{2,18}", self.telegram.client_id):
            raise ValueError("Expected a numeric Telegram client id")
        if modules.miniApp or modules.telegramDelivery:
            token = self.bot_token.get_secret_value() if self.bot_token else ""
            if (
                not re.fullmatch(r"[1-9][0-9]{2,18}:[A-Za-z0-9_-]{30,100}", token)
                or token.split(":")[0] != self.telegram.client_id
            ):
                raise ValueError("Expected the bot for this Telegram client")
        if modules.telegramDelivery and (
            not self.webhook_secret
            or not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", self.webhook_secret.get_secret_value())
        ):
            raise ValueError("Missing Telegram webhook secret")
        if modules.bots:
            if (
                not self.provider_active_key_id
                or self.provider_active_key_id not in self.provider_encryption_keys
            ):
                raise ValueError("Missing active encryption key")
            if any(
                not re.fullmatch("[A-Za-z0-9_-]{1,64}", kid)
                or len(b64decode(key.get_secret_value(), validate=True)) != 32
                for kid, key in self.provider_encryption_keys.items()
            ):
                raise ValueError("Expected base64 AES-256 keys")


def load_connections(modules, env):
    import json

    def provider(name):
        return Provider(
            client_id=env.get(f"KIT_{name}_CLIENT_ID"),
            client_secret=env.get(f"KIT_{name}_CLIENT_SECRET"),
        )

    return Connections(
        google=provider("GOOGLE") if modules.google else None,
        telegram=provider("TELEGRAM") if modules.telegram else None,
        bot_token=env.get("KIT_TELEGRAM_BOT_TOKEN")
        if modules.miniApp or modules.telegramDelivery
        else None,
        webhook_secret=env.get("KIT_TELEGRAM_WEBHOOK_SECRET") if modules.telegramDelivery else None,
        provider_encryption_keys=json.loads(env.get("KIT_CONNECTION_KEYS", "{}"))
        if modules.bots
        else {},
        provider_active_key_id=env.get("KIT_CONNECTION_KEY_ID", "") if modules.bots else "",
    )
