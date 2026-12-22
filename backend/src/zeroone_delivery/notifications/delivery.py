from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.mail import deliver
from zeroone_delivery.integrations.chat import chat
from zeroone_delivery.jobs.queue import enqueue


# Never expose names of files or workspaces in persistent messages.
class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: Literal["avatar.v1", "file.v1", "account.v1"]
    number: int = Field(gt=0)


def render(event, locale):
    labels = {
        "account.v1": {
            "en": "Account updated",
            "ru": "Аккаунт обновлён",
            "uk": "Обліковий запис оновлено",
        },
        "avatar.v1": {"en": "Avatar updated", "ru": "Аватар обновлён", "uk": "Аватар оновлено"},
        "file.v1": {
            "en": "File version {number} saved",
            "ru": "Сохранена версия файла {number}",
            "uk": "Збережено версію файлу {number}",
        },
    }
    return labels[event.template][locale].format(number=event.number)


def address_key(user):
    if not user.get("email"):
        return None
    return sha256(user["email"].encode()).hexdigest()


async def recipient(db, tx, target, settings, job=None):
    if job and job["kind"] in ("account_email", "account_chat"):
        user = await db.users.find_one({"_id": job["user_id"], "status": "active"}, session=tx)
        return (user, Event(**job["event"])) if user else None
    if not settings.modules.storage:
        return None
    from zeroone_delivery.storage.library import enabled_scope, resolve

    v = await db.file_versions.find_one({"_id": target}, session=tx)
    if not v:
        return None
    user = await db.users.find_one({"_id": v["user_id"], "status": "active"}, session=tx)
    if not user:
        return None
    try:
        _, row = await resolve(db, tx, user["_id"], target)
        enabled_scope(settings.modules, user["_id"], row["workspace_id"], row["project_id"])
    except Problem as exc:
        if exc.status in (403, 404):
            return None
        raise
    event = Event(template="avatar.v1" if v["avatar"] else "file.v1", number=v["number"])
    return user, event


async def notify(db, tx, target, settings):
    result = await recipient(db, tx, target, settings)
    if not result:
        return
    await distribute(db, tx, target, *result, settings)


async def announce(db, tx, target, user_id, event, settings):
    import re

    if not settings.modules.notifications:
        return
    if event.template != "account.v1" or not re.fullmatch("[a-f0-9]{32}", target):
        raise ValueError("Expected account event and opaque id")
    user = await db.users.find_one({"_id": user_id, "status": "active"}, session=tx)
    if user:
        await distribute(db, tx, target, user, event, settings, account=True)


async def distribute(db, tx, target, user, event, settings, *, account=False):
    driver = settings.email_driver

    async def schedule(kind, extra):
        if account:
            kind = "account_chat" if kind == "telegram" else "account_email"
            extra.update(user_id=user["_id"], event=event.model_dump())
        await enqueue(db, tx, kind, target)
        await db.jobs.update_one({"_id": kind + ":" + target}, {"$set": extra}, session=tx)

    if user.get("in_app", True):
        await db.notifications.insert_one(
            {
                "_id": target,
                "user_id": user["_id"],
                "event": event.model_dump(),
                "created_at": datetime.now(UTC),
                "read_at": None,
            },
            session=tx,
        )
    if settings.modules.telegramDelivery:
        row = await chat(db, tx, user["_id"], settings.connections.telegram.client_id)
        if row and row.get("notify"):
            await schedule("telegram", {"identity": row["_id"]})
    if (
        settings.modules.accountEmail
        and user.get("email_enabled")
        and user.get("email_driver") == driver
        and address_key(user)
    ):
        await schedule("email", {"destination": address_key(user), "driver": driver})


async def prepare_chat(db, tx, job, settings):
    result = await recipient(db, tx, job["target"], settings, job)
    if result:
        user, event = result
        cfg = settings.connections
        row = await chat(db, tx, user["_id"], cfg.telegram.client_id)
        if row and row["_id"] == job["identity"] and row.get("notify"):
            return cfg.bot_token.get_secret_value(), row["telegram_id"], render(event, user["locale"])


async def prepare_mail(db, tx, job, settings):
    if not settings.modules.accountEmail:
        return None
    driver = settings.email_driver
    result = await recipient(db, tx, job["target"], settings, job)
    if not result:
        return
    user, event = result
    if (
        user.get("email_enabled")
        and user.get("email_driver") == job["driver"] == driver
        and user.get("email")
        and job["destination"] == address_key(user)
    ):
        return user["email"], render(event, user["locale"])


async def send(folder, mail, target, subject="01.delivery"):
    address, text = mail
    await deliver(folder, address, subject, text, target)
