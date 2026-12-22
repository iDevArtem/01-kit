"""Image commands. Never selected by the development supervisor."""

import argparse
import asyncio
import ipaddress
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl

import uvicorn
from botocore.exceptions import BotoCoreError, ClientError
from bson.errors import BSONError
from cryptography.fernet import InvalidToken
from pydantic import Field, field_validator, model_validator
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from migrations.runner import ready
from product import jobs
from product.api import build_api
from product.config import PRODUCT, options
from product.startup import connection_uri, startup
from product.worker import active_worker, serve
from zeroone_delivery.core.config import BaseSettings

IDENTITY = Path("/tmp/worker.id")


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
            raise ValueError("Local storage needs a provisioned object volume")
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


def trusted_proxy(value):
    network = ipaddress.ip_network(value)
    if not network.is_private or network.is_unspecified or network.prefixlen == 0:
        raise ValueError("Expected a dedicated trusted proxy address or subnet")
    return str(network)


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
        cfg = server_settings(
            os.environ,
            maintenance=action in ("backup", "restore", "monitor"),
            worker=action in ("worker", "worker-health"),
        )
        if action == "api":
            proxy = trusted_proxy(os.environ["KIT_PROXY_NETWORK"])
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
