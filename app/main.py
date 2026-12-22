import os
import jwt
from dotenv import load_dotenv
import sqlite3
from contextlib import asynccontextmanager
from app.rate_limiter import LoginLimiter

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    Request,
    Response,
    status
)
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.database import initialize, connection

from app.rate_limiter import LoginLimiter
from app.database import initialize, connection
from app.schemas import (
    UserCreate,
    UserPublic,
    Login,
    TokenResponse
)

from app.security import (
    hash_password,
    verify_password,
    create_access_token,
    get_token_user_id,
    ACCESS_TOKEN_SECONDS,
    DUMMY_HASH
)


@asynccontextmanager
async def lifespan(app: FastAPI):

    # Load environment variables
    load_dotenv()

    # Read JWT secret
    secret = os.getenv("JWT_SECRET", "")

    # Validate configuration
    if len(secret.strip()) < 32:
        raise RuntimeError(
            "JWT_SECRET is missing or too short."
        )

    # Store JWT secret
    app.state.jwt_secret = secret

    # Initialize database
    app.state.path = "users.db"

    initialize(app.state.path)

    # Initialize login rate limiter
    app.state.login_limiter = LoginLimiter()

    print("Database initialized successfully.")
    print("Login rate limiter initialized.")

    yield

    print("Application shutting down.")

app = FastAPI(
    title="User Registration and Login API",
    description=(
        "A FastAPI application for user registration, "
        "authentication and JWT-based access control."
    ),
    version="1.0.0",
    lifespan=lifespan
)
# Bearer authentication
bearer = HTTPBearer(auto_error=False)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
):
    errors = []

    for error in exc.errors():
        errors.append({
            "loc": error["loc"],
            "msg": error["msg"],
            "type": error["type"]
        })

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": errors}
    )


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "message": "Authentication API is running successfully"
    }


@app.post(
    "/auth/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Authentication"]
)
def register(
    data: UserCreate,
    db=Depends(connection)
):

    # Step 1: Normalize email
    email = str(data.email).strip().lower()

    # Step 2: Hash the password
    hashed_password = hash_password(
        data.password.get_secret_value()
    )

    try:
        # Step 3: Insert user into database
        cursor = db.execute(
            """
            INSERT INTO users (
                email,
                username,
                password_hash
            )
            VALUES (?, ?, ?)
            """,
            (
                email,
                data.username,
                hashed_password
            )
        )

        # Step 4: Commit the transaction
        db.commit()

    except sqlite3.IntegrityError as exc:

        # Undo unsuccessful transaction
        db.rollback()

        if exc.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email or username already registered"
            ) from None

        raise

    # Step 5: Retrieve the newly registered user
    user = db.execute(
        """
        SELECT id, email, username, is_active
        FROM users
        WHERE id = ?
        """,
        (cursor.lastrowid,)
    ).fetchone()

    # Step 6: Return public user information
    return dict(user)
# User login endpoint
@app.post(
    "/auth/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    tags=["Authentication"]
)
def login(
    data: Login,
    request: Request,
    response: Response,
    db=Depends(connection)
):

    # Identify client IP address
    client_ip = (
        request.client.host
        if request.client
        else "unknown"
    )
    # Check login rate limit
    retry_after = request.app.state.login_limiter.check(
        client_ip
    )
    # Reject excessive login attempts
    if retry_after > 0:

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Too many login attempts. "
                "Please try again later."
            ),
            headers={
                "Retry-After": str(retry_after)
            }
        )
    # Extract login credentials
    email = data.email.lower()

    password = data.password.get_secret_value()

    # Retrieve user from database
    user = db.execute(
        """
        SELECT id, password_hash, is_active
        FROM users
        WHERE email = ?
        """,
        (email,)
    ).fetchone()

    # Select actual or dummy password hash
    if user is None:
        stored_hash = DUMMY_HASH
    else:
        stored_hash = user["password_hash"]

    # Verify submitted password
    is_password_valid = verify_password(
        password,
        stored_hash
    )

    # Validate credentials and account status
    if (
        user is None
        or not is_password_valid
        or not user["is_active"]
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    # Generate JWT access token
    access_token = create_access_token(
        user_id=user["id"],
        secret=request.app.state.jwt_secret
    )

    # Prevent caching of the token response
    response.headers["Cache-Control"] = "no-store"

    # Return authentication response
    return TokenResponse(
        access_token=access_token,
        expires_in=ACCESS_TOKEN_SECONDS
    )
# Authentication dependency
def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db=Depends(connection)
) -> UserPublic:

    # Create a reusable authentication error
    error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"}
    )

    # Check whether credentials are present
    if credentials is None:
        raise error

    # Extract the JWT access token
    token = credentials.credentials

    # Validate JWT and retrieve user ID
    try:
        user_id = get_token_user_id(
            token=token,
            secret=request.app.state.jwt_secret
        )

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        OverflowError
    ):
        raise error from None

    # Validate the SQLite user ID range
    if not 1 <= user_id <= 2**63 - 1:
        raise error

    # Retrieve the current user
    user = db.execute(
        """
        SELECT id, email, username, is_active
        FROM users
        WHERE id = ?
        """,
        (user_id,)
    ).fetchone()

    # Check account status
    if user is None or not user["is_active"]:
        raise error

    # Return validated public user information
    return UserPublic(**dict(user))
@app.get(
    "/users/me",
    response_model=UserPublic,
    status_code=status.HTTP_200_OK,
    tags=["Users"]
)
def read_profile(
    current_user: UserPublic = Depends(get_current_user)
):
    return current_user