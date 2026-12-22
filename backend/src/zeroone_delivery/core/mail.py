import asyncio
import os
from email.message import EmailMessage
from tempfile import NamedTemporaryFile
from uuid import UUID

from .errors import Problem


async def deliver(folder, address, subject, text, key):
    """Private local outbox, committed once per delivery even after a lost reply."""
    if not folder:
        raise Problem(503, "server.unavailable")

    def save():
        folder.mkdir(mode=0o700, exist_ok=True, parents=True)
        mail = EmailMessage()
        mail["To"] = address
        mail["From"] = f"{subject} <local@delivery.invalid>"
        mail["Subject"] = subject
        mail.set_content(text, cte="8bit")
        path = folder / (UUID(key).hex + ".eml")
        with NamedTemporaryFile(dir=folder) as out:
            out.write(mail.as_bytes())
            out.flush()
            try:
                os.link(out.name, path)
            except FileExistsError:
                if not path.is_file() or path.is_symlink():
                    raise

    try:
        await asyncio.to_thread(save)
    except OSError:
        raise Problem(503, "server.unavailable") from None
