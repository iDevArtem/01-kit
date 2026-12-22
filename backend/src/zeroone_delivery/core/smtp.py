"""Optional authenticated SMTP over TLS. Used for account codes and queued delivery."""

import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from zeroone_delivery.core.config import SmtpOptions


async def submit(cfg: SmtpOptions, key: str, begin, *, subject="01.delivery"):
    def connect():
        server = smtplib.SMTP_SSL(
            cfg.smtp_host, cfg.smtp_port, timeout=10, context=ssl.create_default_context()
        )
        try:
            server.login(cfg.smtp_user, cfg.smtp_password.get_secret_value())
        except Exception:
            server.close()
            raise
        return server

    server = await asyncio.to_thread(connect)
    try:
        # Mark uncertain durably before crossing the irreversible SMTP boundary.
        mail = await begin()
        if not mail:
            return False
        address, text = mail
        message = EmailMessage()
        message["From"] = cfg.smtp_from
        message["To"] = address
        message["Message-ID"] = f"<{key}@{cfg.smtp_from.split('@')[1]}>"
        message["Subject"] = subject
        message.set_content(text)
        await asyncio.to_thread(server.send_message, message)
        return True
    finally:
        server.close()
