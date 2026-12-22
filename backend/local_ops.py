"""Only available to the local supervisor, never copied into server images."""

import asyncio
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from pymongo import AsyncMongoClient

from local_mongo import free_port, local_uri, replica
from product import backup, operations
from product.api import build_api
from product.config import PRODUCT
from zeroone_delivery.identity.models import Signup
from zeroone_delivery.identity.security import issue_signup_code
from zeroone_delivery.identity.service import now
from zeroone_delivery.identity.sessions import new_session
from zeroone_delivery.storage.local import LocalStorage
from zeroone_delivery.workspaces.models import NewSpace, ProjectEdit
from zeroone_delivery.workspaces.service import create, edit


async def populate(cfg, folder, seed):
    if cfg.registration == "closed":
        raise ValueError("Registration is closed")
    app = build_api(cfg)
    async with app.router.lifespan_context(app):
        store = app.state.accounts
        password = secrets.token_urlsafe(32)
        username = "demo" if seed else os.environ.get("KIT_USERNAME", "developer")
        data = Signup(username=username, password=password, locale=PRODUCT["locale"])
        if seed and await store.db.users.find_one({"username_key": "demo"}):
            raise ValueError("Demo account already exists")
        credentials = folder / f"{username}.credentials"
        with credentials.open("x") as out:
            os.fchmod(out.fileno(), 0o600)
            try:
                guest = new_session(store.keys, now())
                await store.db.sessions.insert_one(guest.document)
                if cfg.registration == "invite":
                    code = await issue_signup_code(store.db, store.keys.recovery)
                    data = Signup(
                        username=username, password=password, locale=PRODUCT["locale"], signupCode=code
                    )
                session, _, recovery = await store.register(guest, data, "127.0.0.1", "Local setup")
            except Exception:
                if out.tell() == 0:
                    credentials.unlink()
                raise
            out.write(f"{username}\n{password}\n{recovery}\n")
        print("Local username, password and recovery code saved in .local/" + credentials.name)
        try:
            if seed and cfg.modules.collaboration:
                space = await create(store, session, NewSpace(requestId=str(uuid4()), name="Studio"))
                await edit(
                    store, session, ProjectEdit(workspaceId=space["id"], version=1, name="Launch")
                )
        finally:
            await store.logout(session)


async def recover(folder, port, path, cipher, keys):
    async with AsyncMongoClient(local_uri(port), tz_aware=True, serverSelectionTimeoutMS=3000) as client:
        objects = folder / "objects"
        objects.mkdir(mode=0o700)
        return await backup.restore(
            client["kit_development"], LocalStorage(objects), path, cipher, PRODUCT["slug"], keys=keys
        )


def drill(local, *, keep, port):
    backups = local / "backups"
    path = operations.selected(backups)
    cipher = operations.key(backups)
    keys = operations.recovery_keys(local)
    digest = backup.checksum(path)
    using = port if keep else free_port()
    with TemporaryDirectory(dir=local) as tmp:
        folder = Path(tmp) / "snapshot"
        folder.mkdir()
        with replica(folder / "mongo", using):
            result = asyncio.run(recover(folder, using, path, cipher, keys))
        if keep:
            dest = local / ("recovered-" + uuid4().hex)
            folder.rename(dest)
            print("Recovered database and objects", dest)
    operations.attest(path, cipher, expected=digest)
    print(
        "Verified",
        sum(result.values()) - result.get("#objects", 0),
        "documents,",
        result.get("#objects", 0),
        "objects",
    )
