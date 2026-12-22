"""Composition shared by the local supervisor and image entry points."""

import json
import os
import tomllib
from pathlib import Path

from zeroone_delivery.core.config import S3Options, SmtpOptions
from zeroone_delivery.core.features import features, load_connections

ROOT = Path(__file__).resolve().parents[3]
PRODUCT = json.loads((ROOT / "product.json").read_text())


def connection_options(model, env):
    return {
        name: env["KIT_" + name.upper()]
        for name in model.model_fields
        if name.startswith(("s3_", "smtp_")) and "KIT_" + name.upper() in env
    }


def options(env=None, *, deployed=False, maintenance=False):
    env = os.environ if env is None else env
    config = tomllib.loads((ROOT / "kit.toml").read_text())
    if "KIT_ACCOUNT_EMAIL" in env:
        value = env["KIT_ACCOUNT_EMAIL"]
        if value not in ("true", "false"):
            raise ValueError("Invalid KIT_ACCOUNT_EMAIL")
        config.setdefault("modules", {})["accountEmail"] = value == "true"
    modules = features(config, env.get("KIT_PROFILE"))
    if not maintenance and PRODUCT.get("web", True) and not modules.identity:
        raise ValueError("Web requires identity. Use core with an API-only product.")
    if (
        not PRODUCT.get("web", True)
        and (modules.google or modules.telegram)
        and not PRODUCT.get("externalWeb")
    ):
        raise ValueError("OIDC requires a Web client for /auth/return")
    storage = config["storage"] if modules.storage else {}
    driver = (
        env.get("KIT_STORAGE_DRIVER", storage.get("driver", "local"))
        if deployed and modules.storage
        else storage.get("driver", "local")
    )
    s3 = None
    if driver == "s3":
        s3 = S3Options(direct=storage["direct"], **connection_options(S3Options, env))
    elif driver != "local" or storage.get("direct"):
        raise ValueError("Direct upload requires S3")
    mail = (
        config["notifications"]["email"] if modules.notifications and modules.accountEmail else "local"
    )
    if mail not in ("smtp", "local"):
        raise ValueError("Expected local or smtp delivery")
    smtp = (
        SmtpOptions(**connection_options(SmtpOptions, env))
        if modules.accountEmail and (mail == "smtp" or deployed)
        else None
    )
    return {
        "product_name": PRODUCT["name"],
        "modules": modules,
        "connections": load_connections(modules, env),
        "registration": env.get("KIT_REGISTRATION", "closed")
        if deployed
        else config["auth"]["registration"],
        "quota_bytes": storage.get("quota_bytes", 67108864),
        "s3": s3,
        "smtp": smtp if modules.notifications else None,
        "account_smtp": smtp if deployed else None,
    }
