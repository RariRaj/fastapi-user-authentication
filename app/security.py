from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError
hasher = PasswordHasher(type=Type.ID)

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