"""Unit tests for the password hashing and session-token helpers."""

import re

from application.security import (
    create_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)


def test_hash_password_uses_argon2id_and_never_stores_the_plaintext():
    password_hash = hash_password("CorrectHorse1!")

    assert password_hash.startswith("$argon2id$")
    assert "CorrectHorse1!" not in password_hash


def test_hash_password_salts_every_hash():
    assert hash_password("CorrectHorse1!") != hash_password("CorrectHorse1!")


def test_verify_password_accepts_only_the_original_password():
    password_hash = hash_password("CorrectHorse1!")

    assert verify_password(password_hash, "CorrectHorse1!")
    assert not verify_password(password_hash, "correcthorse1!")
    assert not verify_password(password_hash, "")


def test_verify_password_rejects_a_malformed_hash_without_raising():
    assert not verify_password("$argon2id$not-a-real-hash", "CorrectHorse1!")


def test_changed_password_hash_replaces_the_old_credentials():
    old_hash = hash_password("CorrectHorse1!")
    new_hash = hash_password("NewCorrect2@")

    assert verify_password(new_hash, "NewCorrect2@")
    assert not verify_password(new_hash, "CorrectHorse1!")
    assert not verify_password(old_hash, "NewCorrect2@")


def test_session_tokens_are_random_and_stored_only_as_digests():
    first, second = create_session_token(), create_session_token()

    assert first != second
    assert len(first) >= 43  # 32 random bytes, URL-safe base64
    digest = hash_session_token(first)
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert digest == hash_session_token(first)
    assert digest != hash_session_token(second)
