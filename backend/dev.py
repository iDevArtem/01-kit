"""Local process supervisor. Owns only its own child processes and data directory."""

import argparse
import asyncio
import fcntl
import os
import secrets
import shutil
import signal
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection, HTTPException
from pathlib import Path

import uvicorn
from pymongo import AsyncMongoClient

from local_mongo import HOST, free_port, local_uri, replica
from migrations.runner import VERSION, migrate, ready
from product import jobs
from product.api import build_api
from product.config import PRODUCT, ROOT, options
from product.worker import serve
from zeroone_delivery.core.config import Settings
from zeroone_delivery.core.features import Features
from zeroone_delivery.identity.security import issue_signup_code
from zeroone_delivery.identity.sessions import SessionKeys

LOCAL = ROOT / ".local"
STOP = LOCAL / "stop"
SECRET = LOCAL / "session.key"
FACTOR_KEYS = LOCAL / "totp.keys"
WEB = int(os.environ.get("KIT_WEB_PORT", PRODUCT["webPort"]))
API = int(os.environ.get("KIT_API_PORT", PRODUCT["apiPort"]))
MONGO = int(os.environ.get("KIT_MONGO_PORT", PRODUCT["mongoPort"]))
if len({WEB, API, MONGO}) != 3 or not all(1024 <= port <= 65535 for port in (WEB, API, MONGO)):
    raise SystemExit("Choose three separate unprivileged local ports")
HAS_WEB = (ROOT / "apps/web/package.json").is_file()
ORIGIN = f"http://{HOST}:{WEB if HAS_WEB else API}"


@contextmanager
def lock():
    with (LOCAL / "server.lock").open("a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def healthy(port: int, path: str):
    conn = HTTPConnection(HOST, port, timeout=5)
    try:
        conn.request("GET", path)
        return conn.getresponse().status == 200
    except (OSError, HTTPException):
        return False
    finally:
        conn.close()


def running_features():
    conn = HTTPConnection(HOST, API, timeout=5)
    try:
        conn.request("GET", "/api/features")
        result = conn.getresponse()
        if result.status == 200:
            return Features.model_validate_json(result.read(4096))
    except (OSError, HTTPException, ValueError):
        return None
    finally:
        conn.close()


def control(action):
    with lock() as free:
        if free:
            print(PRODUCT["name"], "stopped")
            return
        if action == "status":
            api = healthy(API, "/health/ready")
            web = not HAS_WEB or healthy(WEB, "/")
            active = running_features()
            print("Profile", active.profile if active else "unavailable")
            api = api and active is not None
            enabled = not active or active.worker
            worker = not enabled or healthy(API, "/health/worker")
            if HAS_WEB:
                print(f"Web {ORIGIN} {'ready' if web else 'not ready'}")
            print(f"API + MongoDB {'ready' if api else 'not ready'}")
            print(f"Worker {'ready' if worker else 'not ready'}" if enabled else "Worker disabled")
            if not (api and web and worker):
                raise SystemExit(1)
            return
        STOP.touch()
    for _ in range(200):
        time.sleep(0.25)
        with lock() as free:
            if free:
                print(PRODUCT["name"], "stopped")
                return
    raise SystemExit("Waiting for local processes to stop timed out")


def event(message):
    with (LOCAL / "processes.log").open("a") as log:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), message, file=log)


async def observe(args=None):
    from product.operations import operate

    active = running_features()
    if not active:
        raise SystemExit("Start the local environment first")
    os.environ["KIT_PROFILE"] = active.profile
    cfg = settings()
    if cfg.modules != active:
        raise SystemExit("Configuration changed. Restart local environment first.")
    async with AsyncMongoClient(
        local_uri(MONGO), tz_aware=True, serverSelectionTimeoutMS=3000
    ) as client:
        path = (await client.admin.command("getCmdLineOpts"))["parsed"]["storage"]["dbPath"]
        if Path(path).resolve() != (LOCAL / "mongo").resolve():
            raise SystemExit("Unexpected database path")
        if args and args.action == "jobs":
            if not await ready(client[cfg.database]):
                raise SystemExit("Schema not ready")
            return await jobs.review(client[cfg.database], cfg, args)
        await operate("monitor", client[cfg.database], cfg, LOCAL / "backups", local=True)


async def ensure_account_keys(db):
    if not SECRET.is_file():
        # A migrated core can acquire its first key ring. Never replace a lost key.
        if FACTOR_KEYS.exists():
            raise SystemExit("Existing key ring requires the original .local/session.key")
        for table in ("users", "sessions", "signup_codes", "auth_flows", "challenges"):
            if await db[table].find_one({}, {"_id": 1}):
                raise SystemExit("Existing accounts require the original .local/session.key")
        with SECRET.open("x") as file:
            os.fchmod(file.fileno(), 0o600)
            file.write(secrets.token_urlsafe(48))
    if not FACTOR_KEYS.exists():
        if await db.users.find_one(
            {"$or": [{"totp": {"$exists": True}}, {"pending_totp": {"$exists": True}}]}, {"_id": 1}
        ):
            raise SystemExit("Existing authenticators require the original .local/totp.keys")
        with FACTOR_KEYS.open("x") as keys:
            os.fchmod(keys.fileno(), 0o600)
            keys.write(secrets.token_urlsafe(48) + "\n")


async def migration(action):
    async with AsyncMongoClient(
        local_uri(MONGO), tz_aware=True, serverSelectionTimeoutMS=3000
    ) as client:
        db = client["kit_development"]
        if action == "backup":
            from product.operations import operate

            await operate("backup", db, settings(maintenance=True), LOCAL / "backups", local=True)
            return
        if action == "signup-code":
            if not await ready(db):
                raise SystemExit("Run make migrate first")
            key = SessionKeys.derive(SECRET.read_text().strip()).recovery
            print(await issue_signup_code(db, key))
            return
        applied = await migrate(db)
        modules = options()["modules"]
        if modules.identity:
            await ensure_account_keys(db)
        if modules.storage:
            from product.operations import provision_storage

            await provision_storage(db, settings())
        print(f"Schema v{VERSION} applied" if applied else f"Schema v{VERSION} verified")


def settings(*, maintenance=False):
    values = options(maintenance=maintenance)
    identity = values["modules"].identity
    keys = tuple(FACTOR_KEYS.read_text().splitlines()) if identity else ()
    if identity and not keys:
        raise SystemExit("Missing local TOTP keys")
    return Settings(
        **values,
        object_folder=LOCAL / "objects",
        mail_folder=LOCAL / "mail",
        factor_keys=keys,
        origin=ORIGIN,
        mongo_uri=local_uri(MONGO),
        database="kit_development",
        session_secret=SECRET.read_text().strip() if identity else None,
    )


def shutdown(child):
    if child.poll() is None:
        child.terminate()
        child.wait(timeout=25)


def run(action):
    with lock() as free, ExitStack() as stack:
        if not free:
            raise SystemExit("Local environment is busy. Use make status or make stop.")
        STOP.unlink(missing_ok=True)
        if action in ("restore", "restore-check"):
            from local_ops import drill

            drill(LOCAL, keep=action == "restore", port=MONGO)
            return
        identity = options(maintenance=action == "backup")["modules"].identity
        if not identity and action in ("signup-code", "user", "seed"):
            raise SystemExit("Account module is disabled")
        if identity and action != "migrate" and not SECRET.is_file():
            raise SystemExit("Run make setup first")
        if action == "dev":
            modules = settings().modules
            free_port(API)
            if HAS_WEB:
                free_port(WEB)
        mongo = stack.enter_context(replica(LOCAL / "mongo", MONGO))
        if action in ("user", "seed"):
            from local_ops import populate

            asyncio.run(populate(settings(), LOCAL, action == "seed"))
            return
        if action in ("migrate", "backup", "signup-code"):
            asyncio.run(migration(action))
            return
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: STOP.touch())
        event("Starting " + ("API and Web" if HAS_WEB else "API") + " · " + modules.profile)
        stack.callback(event, "Stopping local environment")
        backend = subprocess.Popen([sys.executable, __file__, "api"])
        stack.callback(shutdown, backend)
        for _ in range(100):
            if backend.poll() is not None:
                raise SystemExit("API exited during startup")
            if healthy(API, "/health/ready"):
                break
            time.sleep(0.15)
        else:
            raise SystemExit("API readiness timed out")
        worker = None
        if modules.worker:
            worker = subprocess.Popen([sys.executable, __file__, "worker"])
            event("Worker started")
            stack.callback(lambda: shutdown(worker))
        nextjs = None
        if HAS_WEB:
            web = ROOT / "apps/web"
            web_env = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
            nextjs = subprocess.Popen(
                [
                    "node",
                    str(web / "node_modules/next/dist/bin/next"),
                    "dev",
                    "--webpack",
                    "--hostname",
                    HOST,
                    "--port",
                    str(WEB),
                ],
                cwd=web,
                env={**web_env, "KIT_API_PORT": str(API), "NEXT_TELEMETRY_DISABLED": "1"},
            )
            stack.callback(shutdown, nextjs)
        print(PRODUCT["name"], "→", ORIGIN, flush=True)
        while not STOP.exists():
            if worker is not None and worker.poll() is not None:
                event("Restarting worker")
                print("Restarting local worker", flush=True)
                time.sleep(2)
                worker = subprocess.Popen([sys.executable, __file__, "worker"])
            for child in (mongo, backend, nextjs):
                if child is not None and child.poll() is not None:
                    raise SystemExit(f"Local process exited ({child.returncode})")
            time.sleep(0.25)


if __name__ == "__main__":
    os.umask(0o077)
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=(
            "migrate",
            "dev",
            "status",
            "stop",
            "api",
            "signup-code",
            "worker",
            "config",
            "monitor",
            "jobs",
            "backup",
            "restore-check",
            "restore",
            "user",
            "seed",
            "logs",
            "doctor",
        ),
    )
    jobs.arguments(parser)
    args = parser.parse_args()
    action = args.action
    if action in ("stop", "status"):
        control(action)
    elif action in ("monitor", "jobs"):
        with lock() as free:
            if free:
                raise SystemExit("Start local services first")
            asyncio.run(observe(args))
    elif action == "logs":
        log = LOCAL / "processes.log"
        print("\n".join(log.read_text().splitlines()[-60:]) if log.is_file() else "No process history")
    elif action == "doctor":
        for tool in (("node", "pnpm") if HAS_WEB else ()) + ("uv", "mongod"):
            if not shutil.which(tool):
                raise SystemExit("Missing " + tool)
        cfg = settings()
        with lock() as free:
            if free:
                for port in ([WEB] if HAS_WEB else []) + [API, MONGO]:
                    free_port(port)
        print("Local tools, profile and ports OK", cfg.modules.profile, WEB, API, MONGO)
    elif action == "config":
        print(settings().modules.model_dump_json(indent=2))
    elif action == "api":
        uvicorn.run(build_api(settings()), host=HOST, port=API, access_log=False, proxy_headers=False)
    elif action == "worker":
        asyncio.run(serve(settings()))
    else:
        run(action)
