import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError

from zeroone_delivery.identity.credentials import new_password, normalize_password


class Passwords(AbstractContextManager):
    """Один пул на процесс. Два одновременных вычисления требуют 128 МиБ для Argon2."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher(type=Type.ID, memory_cost=65536, time_cost=3, parallelism=1)
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="01-argon2")
        self._slots = asyncio.Semaphore(2)

    async def hash(self, password: str) -> str:
        value = new_password(password)
        async with self._slots:
            return await asyncio.get_running_loop().run_in_executor(self._pool, self._hasher.hash, value)

    async def verify(self, encoded: str, password: str) -> bool:
        async with self._slots:
            try:
                return await asyncio.get_running_loop().run_in_executor(
                    self._pool,
                    self._hasher.verify,
                    encoded,
                    normalize_password(password),
                )
            except VerifyMismatchError:
                return False

    def __exit__(self, *exc) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)
