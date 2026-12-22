import asyncio
import threading
import time
from secrets import token_bytes

import pytest
from argon2 import Type, extract_parameters

from zeroone_delivery.identity.credentials import (
    check_code,
    code_digest,
    create_code,
    new_password,
    username_key,
)
from zeroone_delivery.identity.passwords import Passwords


def test_username_boundaries_ascii_and_case():
    assert username_key("Aa_") == "aa_"
    assert username_key("I" * 32) == "i" * 32
    for invalid in (
        "ab",
        "a" * 33,
        "a b",
        " Bob",
        "Артем",
        "Art\n",
        "AdMiN",
        "Root",
        "system",
        "SUPPORT",
    ):
        with pytest.raises(ValueError):
            username_key(invalid)


def test_length_after_normalization_and_no_trimming():
    assert new_password(" " + "я" * 6 + " ") == " " + "я" * 6 + " "
    assert new_password("e\u0301" * 8) == "é" * 8
    assert new_password("e\u0301" * 128) == "é" * 128
    for password in (
        "e\u0301" * 7,
        "ю" * 129,
        "12345678",
        "Password",
        "123456789012345",
        "PasswordPassword",
    ):
        with pytest.raises(ValueError):
            new_password(password)


def test_random_codes_are_keyed_and_purpose_specific():
    key = token_bytes(32)
    code = create_code()
    assert len(code) == 22 and create_code() != code
    digest = code_digest(key, "recovery", code)
    assert check_code(key, "recovery", code, digest)
    assert not check_code(key, "signup", code, digest)
    assert not check_code(key, "recovery", create_code(), digest)
    assert not check_code(token_bytes(32), "recovery", code, digest)


@pytest.mark.asyncio
async def test_argon2id_profile_salt_and_verification():
    with Passwords() as passwords:
        value = " " + "e\u0301" * 15
        first, second = await asyncio.gather(passwords.hash(value), passwords.hash(value))
        assert first != second
        params = extract_parameters(first)
        assert (params.type, params.memory_cost, params.time_cost, params.parallelism) == (
            Type.ID,
            65536,
            3,
            1,
        )
        assert params.salt_len >= 16
        assert await passwords.verify(first, " " + "é" * 15)
        assert not await passwords.verify(first, value.strip())


@pytest.mark.asyncio
async def test_argon2_pool_is_bounded(monkeypatch):
    active = peak = 0
    lock = threading.Lock()
    barrier = threading.Barrier(2, timeout=3)

    def count(self, value):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(active, peak)
        barrier.wait()
        time.sleep(0.005)
        with lock:
            active -= 1
        return "test"

    monkeypatch.setattr("argon2.PasswordHasher.hash", count)
    with Passwords() as passwords:
        await asyncio.gather(*(passwords.hash("long passphrase №" + str(i)) for i in range(8)))
    assert peak == 2


def test_invite_uses_account_username_policy():
    from zeroone_delivery.workspaces.models import Invitation

    for name in ("root", "Admin", "Support", "system"):
        with pytest.raises(ValueError):
            Invitation(workspaceId="id", version=1, username=name, role="editor")
