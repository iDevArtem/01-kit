from zeroone_delivery.core.errors import Problem
from zeroone_delivery.core.limits import FACTOR, SECURITY
from zeroone_delivery.identity.factors import proof
from zeroone_delivery.identity.service import now


async def check_password(store, session, body):
    uid = session.document["user_id"]
    await store.limits.take(SECURITY, uid, now())
    user = await store.db.users.find_one({"_id": uid})
    if not user or not await store.passwords.verify(
        user["password_hash"], body.password.get_secret_value()
    ):
        raise Problem(401, "auth.invalid")
    reservation = None
    if user.get("totp") and body.factor:
        reservation = await store.limits.take(FACTOR, uid, now())
    return user["password_hash"], reservation


async def confirm(store, tx, user, body, expected):
    password_hash, reservation = expected
    if user["password_hash"] != password_hash:
        raise Problem(401, "auth.expired")
    changes = proof(store, user, body.factor)
    if reservation:
        await store.limits.release(reservation, session=tx)
    if changes:
        await store.db.users.update_one({"_id": user["_id"]}, {"$set": changes}, session=tx)
