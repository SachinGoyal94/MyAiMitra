"""Password hashing and login-token tests."""

from security import create_access_token, decode_access_token, hash_password, verify_password

# bcrypt hash of "correct horse" (cost 4). Verifying it proves that hashes
# created before this code (same bcrypt format) keep working.
PREVIOUS_HASH = "$2b$04$NOXJ7i2NNuwUIhr8AdDOH.zNtA/GK.vTTfal.21T20JrDEDwouoOS"


def test_hashes_are_salted_bcrypt_and_verifiable():
    hashed = hash_password("wonderland123")
    assert hashed.startswith("$2b$")
    assert hashed != hash_password("wonderland123")  # random salt per hash
    assert verify_password("wonderland123", hashed)
    assert not verify_password("wonderland124", hashed)


def test_verify_rejects_missing_or_malformed_hashes():
    assert not verify_password("wonderland123", None)
    assert not verify_password("wonderland123", "")
    assert not verify_password("wonderland123", "not-a-hash")


def test_hashes_created_earlier_still_verify():
    assert verify_password("correct horse", PREVIOUS_HASH)


def test_long_and_multibyte_passwords():
    long = "a" * 100
    assert verify_password(long, hash_password(long))
    assert verify_password(long, hash_password("a" * 73))  # bcrypt ignores bytes past 72

    multibyte = "a" + "é" * 60  # 121 bytes and the 72-byte cut lands inside a character
    assert verify_password(multibyte, hash_password(multibyte))
    assert len(hash_password(multibyte)) < 200  # fits the users.hashed_password column


def test_tokens_round_trip_and_reject_tampering():
    token = create_access_token("alice", expires_minutes=5)
    assert decode_access_token(token) == "alice"
    assert decode_access_token(token[:-3] + "xyz") is None
    assert decode_access_token("garbage") is None


def test_expired_tokens_are_rejected():
    assert decode_access_token(create_access_token("alice", expires_minutes=-1)) is None
