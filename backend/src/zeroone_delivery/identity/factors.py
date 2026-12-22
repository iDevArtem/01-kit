import base64
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import pyotp
import segno
from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from zeroone_delivery.core.errors import Problem

from .credentials import code_digest
from .sessions import derive_key


def cipher(settings):
    keys = settings.factor_keys or (settings.session_secret,)
    return MultiFernet(
        [Fernet(base64.urlsafe_b64encode(derive_key(key.get_secret_value(), "totp"))) for key in keys]
    )


def decrypted(vault, data):
    try:
        return vault.decrypt(data).decode("ascii")
    except InvalidToken:
        raise Problem(503, "server.unavailable") from None


def verified_step(secret, code, previous=-1):
    totp = pyotp.TOTP(secret)
    current = int(datetime.now(UTC).timestamp()) // totp.interval
    if code.isascii() and code.isdigit() and len(code) == 6:
        for step in (current, current - 1, current + 1):
            if hmac.compare_digest(totp.generate_otp(step), code) and step > previous:
                return step
    raise Problem(401, "factor.invalid")


def proof(store, user, factor):
    """Return changes to be consumed atomically with the protected operation."""
    if not user.get("totp"):
        return {}
    if not factor:
        raise Problem(401, "factor.required")
    value = factor.get_secret_value().strip()
    if len(value) == 6:
        secret = decrypted(store.vault, user["totp"])
        step = verified_step(secret, value, user["last_step"])
        return {"last_step": step, "totp": store.vault.encrypt(secret.encode())}
    digest = code_digest(store.keys.recovery, "backup", value)
    if digest not in user["backups"]:
        raise Problem(401, "factor.invalid")
    return {"backups": [item for item in user["backups"] if item != digest]}


def setup(store, user, sid):
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user["username"], issuer_name=store.product_name)
    qr = segno.make_qr(uri).png_data_uri(scale=5)
    return {"secret": secret, "image": qr}, {
        "pending_totp": {
            "secret": store.vault.encrypt(secret.encode()),
            "session": sid,
            "until": datetime.now(UTC) + timedelta(minutes=10),
        }
    }


def confirm(store, user, sid, code):
    pending = user.get("pending_totp", {})
    if user.get("totp") or pending.get("session") != sid or pending["until"] <= datetime.now(UTC):
        raise Problem(409, "factor.expired")
    secret = decrypted(store.vault, pending["secret"])
    step = verified_step(secret, code)
    codes = [secrets.token_hex(8) for _ in range(8)]
    changes = {
        "totp": store.vault.encrypt(secret.encode()),
        "last_step": step,
        "backups": [code_digest(store.keys.recovery, "backup", code) for code in codes],
    }
    return {"codes": codes}, changes
