from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError

# JWT configuration
ALGORITHM = "HS256"

ACCESS_TOKEN_SECONDS = 15 * 60

# Argon2id password hasher
hasher = PasswordHasher(type=Type.ID)


# Dummy hash for unknown users
DUMMY_HASH = hasher.hash(
    "dummy-password-for-verification"
)

# Hash a password before storing it
def hash_password(password: str) -> str:
    return hasher.hash(password)

# Verify a submitted password against a stored hash
def verify_password(
    password: str,
    hashed_password: str
) -> bool:

    try:
        return hasher.verify(
            hashed_password,
            password
        )

    except VerifyMismatchError:
        return False

def create_access_token(
    user_id: int,
    secret: str
) -> str:

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(
            seconds=ACCESS_TOKEN_SECONDS
        )
    }

    return jwt.encode(
        payload,
        secret,
        algorithm=ALGORITHM
    )
def get_token_user_id(
    token: str,
    secret: str
) -> int:

    payload = jwt.decode(
        token,
        secret,
        algorithms=[ALGORITHM],
        options={
            "require": ["sub", "iat", "exp"]
        }
    )

    return int(payload["sub"])