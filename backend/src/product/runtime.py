"""Image commands. Never selected by the development supervisor."""

import argparse
import asyncio
import ipaddress
import os
import re
import socket
from pathlib import Path
from urllib.parse import parse_qsl

import uvicorn
from botocore.exceptions import BotoCoreError, ClientError
from bson.errors import BSONError
from cryptography.fernet import InvalidToken
from pydantic import Field, ValidationError, field_validator, model_validator
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from migrations.runner import ready
from product import jobs
from product.api import build_api
from product.config import PRODUCT, options
from product.startup import connection_uri, startup
from product.worker import active_worker, serve
from zeroone_delivery.core.config import BaseSettings, S3Options, SmtpOptions

IDENTITY = Path("/tmp/worker.id")
PRIVATE_IPV4 = tuple(
    ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


class ConfigurationError(ValueError):
    """Only operator-facing messages without configuration values."""


class ServerSettings(BaseSettings):
    origin: str = Field(pattern=r"^https://[a-z0-9][a-z0-9.-]*[a-z0-9]$")
    database: str = Field(pattern=r"^[a-z][a-z0-9_]{2,48}$")

    @model_validator(mode="after")
    def require_keys(self):
        if self.modules.identity and not self.factor_keys:
            raise ValueError("Factor keys required")
        return self

    @field_validator("mongo_uri")
    @classmethod
    def tls_replica(cls, value):
        match = re.fullmatch(r"mongodb://[^@/:?#]+:[^@/?#]+@[A-Za-z0-9.,:-]+/\?([^#]+)", value)
        params = parse_qsl(match[1], strict_parsing=True) if match else []
        opts = dict(params)
        if (
            len(opts) != len(params)
            or set(opts) - {"authSource", "replicaSet", "tls", "tlsCAFile"}
            or ("tlsCAFile" in opts and opts["tlsCAFile"] != "/run/kit-mongo/ca.pem")
            or opts.get("tls") != "true"
            or not opts.get("replicaSet")
        ):
            raise ValueError("Expected an authenticated TLS replica set")
        return value

    @field_validator("database")
    @classmethod
    def application_db(cls, name):
        if name in ("local", "admin", "config", "kit_development") or name.startswith("test_"):
            raise ValueError("Expected a dedicated application database")
        return name

    @property
    def cookie_name(self):
        return "__Secure-" + PRODUCT["slug"] + "-session"


def server_settings(env, *, maintenance=False, worker=False):
    values = options(env, deployed=True, maintenance=maintenance)
    volume = None
    if values["modules"].storage and not values["s3"]:
        volume = env.get("KIT_OBJECT_VOLUME_ID")
        if not volume:
            raise ConfigurationError("Missing KIT_OBJECT_VOLUME_ID for local storage")
    if values["s3"] and not values["s3"].s3_endpoint.startswith("https://"):
        raise ValueError("S3 requires HTTPS")
    return ServerSettings(
        **values,
        origin=env["KIT_ORIGIN"],
        database=env["KIT_DATABASE"],
        mongo_uri=connection_uri(env, worker),
        session_secret=env["KIT_SESSION_SECRET"] if values["modules"].identity else None,
        factor_keys=tuple(env["KIT_FACTOR_KEYS"].split(",")) if values["modules"].identity else (),
        object_folder=Path("/data/objects"),
        object_volume_id=volume,
    )


def command_settings(action):
    try:
        return server_settings(
            os.environ,
            maintenance=action in ("backup", "restore", "monitor"),
            worker=action in ("worker", "worker-health"),
        )
    except KeyError as exc:
        # A KeyError can also come from product config. Never log arbitrary keys or values.
        name = exc.args[0]
        if name == "KIT_MONGO_URI":
            raise ConfigurationError("Missing KIT_MONGO_HOST or KIT_MONGO_URI") from None
        if name in ("KIT_ORIGIN", "KIT_DATABASE", "KIT_SESSION_SECRET", "KIT_FACTOR_KEYS"):
            raise ConfigurationError(f"Missing {name}") from None
        raise
    except ValidationError as exc:
        fields = {
            "origin",
            "database",
            "mongo_uri",
            "session_secret",
            "factor_keys",
            "object_volume_id",
            "registration",
        }
        fields.update(name for name in SmtpOptions.model_fields if name.startswith("smtp_"))
        fields.update(name for name in S3Options.model_fields if name.startswith("s3_"))
        names = {
            "KIT_" + location[0].upper()
            for error in exc.errors(include_input=False, include_context=False)
            if (location := error["loc"]) and location[0] in fields
        }
        if names:
            raise ConfigurationError("Missing or invalid " + ", ".join(sorted(names))) from None
        raise


def trusted_proxy(value=None):
    if value is not None:
        try:
            network = ipaddress.ip_network(value)
        except ValueError:
            raise ConfigurationError("Invalid KIT_PROXY_NETWORK: expected an IP or CIDR") from None
        if not network.is_private or network.is_unspecified or network.prefixlen == 0:
            raise ConfigurationError("KIT_PROXY_NETWORK must identify a private proxy address or subnet")
        return str(network)

    # Uvicorn listens on IPv4. Use the absolute DNS name to avoid search-domain expansion.
    try:
        records = socket.getaddrinfo("coolify-proxy.", None, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        raise ConfigurationError(
            "Cannot resolve coolify-proxy. Check the shared Docker network or set KIT_PROXY_NETWORK"
        ) from None
    addresses = {ipaddress.IPv4Address(record[4][0]) for record in records}
    if len(addresses) != 1:
        raise ConfigurationError("Expected one IPv4 address for coolify-proxy. Check KIT_PROXY_NETWORK")
    address = addresses.pop()
    if not any(address in network for network in PRIVATE_IPV4):
        raise ConfigurationError("Refusing non-private IPv4 address for coolify-proxy")
    for port in (443, 80):
        try:
            with socket.create_connection((str(address), port), timeout=2):
                return f"{address}/32"
        except OSError:
            continue
    raise ConfigurationError(
        "Cannot reach coolify-proxy on port 443 or 80. Check the proxy or set KIT_PROXY_NETWORK"
    )


async def command(cfg, action, args=None):
    if action == "migrate":
        return await startup(cfg, automatic=False)
    if action == "worker":
        if not cfg.modules.worker:
            raise RuntimeError("Worker disabled for this profile")
        await startup(cfg, worker=True)
        return await serve(cfg, identity_file=IDENTITY)
    async with AsyncMongoClient(cfg.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=4000) as client:
        db = client[cfg.database]
        if action == "restore":
            from product.operations import operate

            return await operate(action, db, cfg, Path("/data/backups"))
        if action == "worker-health":
            if not await ready(db):
                raise RuntimeError("Schema not ready")
            if not await active_worker(db, cfg, worker_id=IDENTITY.read_text()):
                raise RuntimeError("Missing heartbeat")
            return
        if not await ready(db):
            raise RuntimeError("Schema not ready")
        if action == "jobs":
            return await jobs.review(db, cfg, args)
        if action == "signup-code":
            from zeroone_delivery.identity.security import issue_signup_code
            from zeroone_delivery.identity.sessions import SessionKeys

            if not cfg.modules.identity or cfg.registration != "invite" or not os.isatty(1):
                raise RuntimeError("Invite mode and a private terminal required")
            print(
                await issue_signup_code(
                    db, SessionKeys.derive(cfg.session_secret.get_secret_value()).recovery
                )
            )
        if action in ("monitor", "backup"):
            from product.operations import operate

            await operate(action, db, cfg, Path("/data/backups"))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "api",
            "worker",
            "worker-health",
            "migrate",
            "signup-code",
            "jobs",
            "monitor",
            "backup",
            "restore",
            "config",
        ],
    )
    jobs.arguments(parser)
    args = parser.parse_args()
    action = args.action
    try:
        cfg = command_settings(action)
        if action == "api":
            proxy = trusted_proxy(os.environ.get("KIT_PROXY_NETWORK"))
            asyncio.run(startup(cfg))
            uvicorn.run(
                build_api(cfg),
                host="0.0.0.0",
                port=8000,
                proxy_headers=True,
                forwarded_allow_ips=proxy,
                access_log=False,
            )
        elif action == "config":
            print(cfg.modules.model_dump_json(indent=2))
        else:
            asyncio.run(command(cfg, action, args))
    except ConfigurationError as exc:
        raise SystemExit(f"{action} failed: {exc}") from None
    except (
        KeyError,
        ValueError,
        OSError,
        RuntimeError,
        PyMongoError,
        BSONError,
        InvalidToken,
        BotoCoreError,
        ClientError,
    ) as exc:
        raise SystemExit(
            f"{action} failed ({type(exc).__name__}). Check settings, database and storage."
        ) from None


if __name__ == "__main__":
    main()
