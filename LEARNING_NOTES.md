# Learning notes · FastAPI registration and login

**Rari Raj** · Python 3.11 · FastAPI · SQLite · Pytest

I built an API that lets users register, sign in and view their own profiles. The most useful exercise was disabling a test account after login. The same unexpired token returned a profile before deactivation and a `401` afterwards. That showed me why this API checks both token validity and current account status.

[Setup and API examples](README.md) · [Automated tests](tests/test_auth.py)

## Concepts I practised

| Area | What I implemented or practised | Where to look |
| --- | --- | --- |
| Python development | Virtual environments, dependency installation, package imports, type hints, classes, inheritance, dictionaries, list comprehensions, exceptions and context managers | `requirements.txt`, `app/` |
| HTTP and REST | GET and POST routes, JSON bodies, request and response headers, path decorators and status codes | `app/main.py` |
| FastAPI lifecycle | Uvicorn and ASGI, an asynchronous lifespan context manager, startup configuration and shared application state | `lifespan()` |
| Dependency injection | Used `Depends()` and `yield` to provide a database connection and close it after use. Combined database and bearer dependencies in one authentication check. | `connection()`, `get_current_user()` |
| Pydantic validation | Used `BaseModel`, `EmailStr`, `SecretStr`, `Field`, regular expressions, inherited models and `extra="forbid"`. Separated input models from public response models. | `app/schemas.py` |
| SQLite schema design | Defined an integer primary key, unique email and username constraints, case-insensitive username comparison and a default active status | `app/database.py` |
| SQL and transactions | Used parameterized INSERT, SELECT and UPDATE statements, `sqlite3.Row`, `fetchone()`, `lastrowid`, `rowcount`, commit and rollback | `app/main.py`, `scripts/manage_user.py` |
| Password handling | Generated salted Argon2id hashes, verified submitted passwords, handled mismatches and used a dummy hash for unknown accounts | `app/security.py`, login route |
| JWT authentication | Signed HS256 access tokens with a 900-second lifetime. Required `sub`, `iat` and `exp`, fixed the allowed algorithm and checked expiry. | `create_access_token()`, `get_token_user_id()` |
| Configuration | Generated a random signing key with `secrets`, loaded `JWT_SECRET` with `python-dotenv` and checked it at startup | `.env.example`, `app/main.py` |
| Profile access | Extracted credentials with `HTTPBearer`, derived the user ID from the verified token and queried only public fields for that user | `GET /users/me` |
| Error handling | Used `HTTPException`, a custom validation handler, generic login failures and `Cache-Control: no-store` for token responses | `app/main.py` |
| Account management | Built a command-line utility using `argparse`, `pathlib` and a main guard. Practised reversible account deactivation and reactivation. | `scripts/manage_user.py` |
| Concurrency and throttling | Built a per-IP sliding window using timestamps, `monotonic()`, `threading.Lock` and `ceil()` to calculate `Retry-After` | `app/rate_limiter.py` |
| Automated testing | Used Pytest fixtures, parameterization, assertions, `TestClient`, `tmp_path` and `monkeypatch` for isolated unit and API integration tests | `tests/test_auth.py` |
| Documentation and version control | Practised Swagger UI testing, OpenAPI documentation, Markdown, Git staging, reviewing diffs, incremental commits and pushing changes to GitHub | `README.md`, `.gitignore`, commit history |

## How a request moves through the application

| Endpoint | What I built | Expected result |
| --- | --- | --- |
| `GET /health` | A basic liveness check | `200` when the API responds |
| `POST /auth/register` | Validate input, normalize email, hash the password and insert the user | `201` with public fields, `409` on duplicate registration |
| `POST /auth/login` | Check the IP limit, find the account, verify the password and confirm active status | `200` with a token, `401` on authentication failure, `429` when throttled |
| `GET /users/me` | Validate the bearer token and look up the current user by ID | `200` with the caller’s profile or `401` |

A malformed request body receives `422`. For example, the registration schema rejects a three-character password. The login schema accepts a non-empty password for verification, so a wrong three-character password produces `401` when the client is within its rate limit.

## Design decisions I can explain

### Why check the database after validating a JWT?

A signed token proves that the server issued those claims. The database tells me whether the account is still active. I chose an extra lookup so that disabling a user blocks access immediately. Reactivation can restore access through an unexpired token because this version does not permanently revoke it.

### Why enforce uniqueness in SQLite?

Two registration requests can both see an available email before either inserts it. The database constraint protects the final write. I handle a duplicate by rolling back the transaction and returning `409`.

### Why use two clocks?

JWT issuance and expiration refer to real UTC timestamps. The login limiter measures elapsed seconds within one process. A monotonic clock lets it measure that interval independently of wall-clock adjustments.

### How does the sliding window work?

I count five accepted login attempts per IP in the previous 60 seconds, including both successful and failed authentication. With attempts at seconds 100, 110, 120, 130 and 140, a request at 145 receives `429` and `Retry-After: 15`. At 160 the oldest attempt expires. A lock keeps the count and update together when multiple threads share the limiter.

## Debugging experience

Uvicorn initially failed with `NameError: name 'bearer' is not defined`. I traced the problem to `Depends(bearer)`. Python evaluates that default argument when it defines the function, so I placed `bearer = HTTPBearer(auto_error=False)` above `get_current_user()`. I then checked the authorization control in Swagger UI and tested the route with and without a token.

## How I checked the application

I used Swagger UI for manual checks and wrote **19 automated cases**. The test fixture changes to a temporary directory before startup, supplies a temporary signing key and checks the database location before sending requests.

| Test area | Cases | Behaviour checked |
| --- | ---: | --- |
| Health | 1 | Application startup and response |
| Registration | 7 | Argon2id storage, public output, duplicate accounts, invalid fields and password redaction |
| Login and profile | 4 | Successful flow, invalid credentials, missing credentials and isolation between two users |
| Invalid JWTs | 4 | Expired token, missing expiration, wrong signing key and malformed token |
| Inactive account | 1 | New login and an existing token both fail after deactivation |
| Rate limiting | 2 | HTTP 429, retry timing, recovery, sliding-window boundaries and separate clients |

Run these from the repository root with the virtual environment active.

```powershell
python -m pytest tests/test_auth.py -v
python -m pytest tests/test_auth.py::test_inactive_account -v
python -m pytest tests/test_auth.py::test_sliding_window -v
```

For the expiry test I signed an already expired token for an existing test user. For the limiter tests I replaced only the limiter’s clock. Both tests run without waiting for real timeouts.

## Short mentor demo

1. Start the server with `python -m uvicorn app.main:app --reload` and open [Swagger UI](http://127.0.0.1:8000/docs).
2. Register a fictional account, repeat registration to show `409`, then sign in.
3. Call `/users/me` without credentials to show `401`. Authorize with the token and repeat to show `200`.
4. Keep the same token authorized. In a second terminal, run `python scripts/manage_user.py learner@example.com deactivate` using the practice account’s email. Repeat the profile request and confirm `401`.
5. Restore the account with `python scripts/manage_user.py learner@example.com activate`. Run the test suite and show the results without displaying the token or signing key.

## Current limits and next steps

- **Local state.** The limiter resets on restart and each worker has its own counters. I studied shared rate limiting as a future enhancement. This implementation uses a Python dictionary.
- **Token lifecycle.** Users sign in again after expiry. Refresh-token rotation, persistent revocation and secure client storage would need a separate design.
- **Account security.** Email format validation does not verify ownership. Email verification, account recovery, audit logging and deployment security remain future work.
- **CRUD scope.** I practised create, read and update operations. The local utility changes account status. The API does not expose permanent account deletion.

