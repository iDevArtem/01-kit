"""Run the product's queue independently of the HTTP server."""

import asyncio
import logging
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from migrations.runner import compatible_history, ready
from product.jobs import HANDLERS, enabled_kinds, product_kind
from zeroone_delivery.core import smtp
from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.transactions import transaction
from zeroone_delivery.integrations import bots, telegram
from zeroone_delivery.jobs.queue import LostLease, begin_external, claim, defer, finish, heartbeat
from zeroone_delivery.notifications import delivery
from zeroone_delivery.storage import open_storage, require_binding
from zeroone_delivery.storage.uploads import cleanup, purge, reconcile

logger = logging.getLogger(__name__)
JOB_ERRORS = (OSError, PyMongoError, Problem, RuntimeError, ValueError, BotoCoreError, ClientError)


def worker_config(settings, kinds):
    return {
        "object_volume_id": settings.object_volume_id,
        "s3_target": settings.s3.target if settings.s3 else None,
        "modules": settings.modules.model_dump(),
        "kinds": sorted(kinds),
        "email_driver": settings.email_driver,
    }


async def active_worker(db, settings, *, worker_id=None):
    query = {
        **worker_config(settings, enabled_kinds(settings.modules)),
        "$expr": {"$gt": ["$expires_at", "$$NOW"]},
    }
    if worker_id is not None:
        query["_id"] = worker_id
    return bool(await db.workers.find_one(query))


class Worker:
    def __init__(self, db, settings, storage, *, handlers=None):
        self.db = db
        self.settings = settings
        self.storage = storage
        self.id = uuid4().hex
        self.next_cleanup = 0
        self.cursor = ""
        handlers = HANDLERS if handlers is None else handlers
        self.handlers = {product_kind(k): v for k, v in handlers.items()}
        self.kinds = enabled_kinds(settings.modules, handlers)

    async def execute(self, lease):
        db = self.db

        async def prepare(tx, *, submit=False):
            job = await db.jobs.find_one(lease.guard(), session=tx)
            if not job:
                raise LostLease
            if lease.kind in self.handlers:
                await self.handlers[lease.kind](db, tx, job["target"])
                await finish(db, lease, tx)
                return None, None
            if lease.kind == "notify":
                await delivery.notify(db, tx, job["target"], self.settings)
                await finish(db, lease, tx)
                return None, None
            if lease.kind in ("telegram", "account_chat", "channel"):
                message = (
                    await delivery.prepare_chat(db, tx, job, self.settings)
                    if lease.kind != "channel"
                    else await bots.channel_delivery(db, tx, job, self.settings.connections)
                )
                if message:
                    await begin_external(db, lease, tx)
                return job["target"], message
            mail = (
                await delivery.prepare_mail(db, tx, job, self.settings)
                if lease.kind in ("email", "account_email")
                else None
            )
            if submit and mail:
                await begin_external(db, lease, tx)
            return job["target"], mail

        target, mail = await transaction(db, prepare)
        if target is None:
            return
        if lease.kind == "cleanup":
            repeat = await cleanup(db, self.storage, target)
            if repeat:
                await defer(db, lease, repeat)
                return
        elif lease.kind == "delete":
            await purge(db, self.storage, target)
        elif mail and lease.kind in ("telegram", "account_chat", "channel"):
            token, chat_id, text = mail
            await telegram.call(token, "sendMessage", chat_id=chat_id, text=text)
            await finish(db, lease, submitted=True)
            return
        elif mail and self.settings.smtp:

            async def begin():
                _, current = await transaction(db, lambda tx: prepare(tx, submit=True))
                return current

            if await smtp.submit(self.settings.smtp, target, begin, subject=self.settings.product_name):
                await finish(db, lease, submitted=True)
                return
        elif mail:
            await delivery.send(self.settings.mail_folder, mail, target, self.settings.product_name)
        await finish(db, lease)

    async def once(self):
        if not await compatible_history(self.db):
            raise RuntimeError("Incompatible migration history")
        if self.settings.modules.storage:
            await require_binding(self.db, self.storage)
        clock = asyncio.get_running_loop().time()
        if self.settings.modules.storage and clock >= self.next_cleanup:
            self.cursor = await reconcile(self.db, self.cursor)
            self.next_cleanup = clock + 60
        lease = await claim(self.db, self.id, self.kinds)
        if not lease:
            return False
        try:
            async with heartbeat(self.db, lease):
                try:
                    await self.execute(lease)
                except Exception as exc:
                    # Arbitrary product errors are isolated after the transaction aborts.
                    # Keep fencing and cancellation independent of the retry budget.
                    if isinstance(exc, LostLease) or (
                        lease.kind not in self.handlers and not isinstance(exc, JOB_ERRORS)
                    ):
                        raise
                    logger.warning("job=%s error=%s", lease.kind, type(exc).__name__)
                    if not await self.db.jobs.find_one(
                        {"_id": lease.request_id, "lease_token": lease.token, "state": "uncertain"}
                    ):
                        await finish(self.db, lease, error=exc)
        except LostLease:
            logger.warning("job=%s lease lost", lease.kind)
        return True

    async def pulse(self):
        if self.settings.modules.storage:
            await require_binding(self.db, self.storage)
        await self.db.workers.update_one(
            {"_id": self.id},
            [
                {
                    "$set": {
                        "last_seen": "$$NOW",
                        "expires_at": {"$add": ["$$NOW", 30000]},
                        **worker_config(self.settings, self.kinds),
                    }
                }
            ],
            upsert=True,
        )

    async def report(self):
        while True:
            try:
                await self.pulse()
            except PyMongoError as exc:
                logger.warning("Heartbeat error=%s", type(exc).__name__)
            await asyncio.sleep(10)

    async def run(self):
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(self.report())
            while True:
                try:
                    if not await self.once():
                        await asyncio.sleep(1)
                except PyMongoError as exc:
                    logger.warning("Worker error=%s", type(exc).__name__)
                    await asyncio.sleep(2)


async def serve(settings, *, identity_file=None):
    if not settings.modules.worker:
        raise RuntimeError("Worker disabled for this profile")
    async with AsyncMongoClient(
        settings.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=3000
    ) as client:
        db = client[settings.database]
        if not await ready(db):
            raise RuntimeError("Run local migrations before worker startup")
        storage = open_storage(settings) if settings.modules.storage else None
        try:
            if storage:
                await require_binding(db, storage)
                await storage.check()
            worker = Worker(db, settings, storage)
            if identity_file:
                identity_file.write_text(worker.id)
            await worker.run()
        finally:
            if storage:
                await storage.close()
