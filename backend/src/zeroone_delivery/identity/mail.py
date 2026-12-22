import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from email_validator import EmailNotValidError, validate_email

from zeroone_delivery.core.mail import deliver

from .credentials import code_digest


def normalize_address(address):
    try:
        return validate_email(
            address, check_deliverability=False, allow_smtputf8=False
        ).ascii_email.lower()
    except EmailNotValidError:
        raise ValueError("Invalid email") from None


def challenge(user, address, key):
    token = secrets.token_urlsafe(18)
    return {
        "_id": user["_id"],
        "epoch": user["auth_epoch"],
        "email": address,
        "digest": code_digest(key, "email", token),
        "expires_at": datetime.now(UTC) + timedelta(minutes=30),
    }, token


class AccountMail:
    def __init__(self, folder, name, smtp):
        self.name = name
        self.smtp = smtp
        self.folder = folder

    async def send(self, address, token, locale):
        label = {
            "en": "Email verification code",
            "ru": "Код подтверждения почты",
            "uk": "Код підтвердження пошти",
        }[locale]
        text = f"{label} (30 min)\n\n{token}\n"
        key = uuid4().hex
        if self.smtp:
            from zeroone_delivery.core.errors import Problem
            from zeroone_delivery.core.smtp import submit

            async def confirmed():
                return address, text

            try:
                await submit(self.smtp, key, confirmed, subject=self.name)
            except (OSError, ValueError) as exc:
                raise Problem(503, "server.unavailable") from exc
        else:
            await deliver(self.folder, address, self.name, text, key)
