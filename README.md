# FastAPI User Registration and Login API

A Python REST API for creating accounts, signing in with an email and password, and retrieving the signed-in user's profile. The project demonstrates how FastAPI dependencies, SQLite constraints, Argon2id password hashing and short-lived JWTs work together.

**19 automated tests** cover the authentication flow, including what happens when an account is disabled after a token has been issued.

[Quick start](#quick-start) · [API reference](#api-reference) · [Account management](#account-management) · [Tests](#tests) · [Security and limitations](#security-and-limitations)

## Features

- Register with a unique email address and username.
- Store salted Argon2id hashes and exclude password fields from public profiles.
- Issue signed JWT access tokens with a 15-minute lifetime.
- Check token signatures, required claims, expiration and current account status.
- Limit login requests to five per client IP in a rolling 60-second window.
- Activate and deactivate local test accounts from the command line.
- Explore the API in Swagger UI and run isolated tests without a live server.

## Quick start

Use Python 3.11, Git and a terminal. The Windows instructions use PowerShell. SQLite comes with Python. No separate database server is required.

### 1. Open the project

If you already have the repository, open its root folder in VS Code. Otherwise, copy the HTTPS URL from GitHub's **Code** menu and run these commands in PowerShell.

```powershell
$repo = Read-Host "Paste the GitHub HTTPS clone URL"
git clone $repo fastapi-auth
cd fastapi-auth
```

Run all remaining commands from the directory containing `app/`, `tests/` and `requirements.txt`. The server resolves `users.db` relative to this directory.

### 2. Install dependencies

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

**macOS or Linux**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` in place of `python` in the remaining commands. In VS Code, select the same environment through **Python: Select Interpreter**.

### 3. Generate the local signing key

For a fresh installation, run the following command once. It creates `.env` in the project root without displaying the secret.

```shell
python -c "import secrets; open('.env', 'x').write('JWT_SECRET=' + secrets.token_hex(32) + '\n')"
```

If `.env` already exists, the command stops with `FileExistsError` to preserve your configuration. Keep the existing key if it is already configured. If `JWT_SECRET` is missing or empty, add a freshly generated value to that file.

| Setting | Meaning |
| --- | --- |
| `JWT_SECRET` | Required signing key. The command generates 32 random bytes encoded as 64 hexadecimal characters. Startup rejects a missing key or a trimmed value shorter than 32 characters. |
| `users.db` | Local SQLite file created on startup. |
| `ACCESS_TOKEN_SECONDS` | Token lifetime in `app/security.py`, set to 900 seconds. |
| `LoginLimiter.limit` and `LoginLimiter.window` | Settings in `app/rate_limiter.py`, set to 5 requests and 60 seconds. |

Only `JWT_SECRET` is read from the environment in this configuration. Keep `.env.example` as a blank template. Changing the signing key invalidates tokens signed with the previous key.

### 4. Start the development server

```shell
python -m uvicorn app.main:app --reload
```

Open [Swagger UI](http://127.0.0.1:8000/docs), [ReDoc](http://127.0.0.1:8000/redoc) or the [OpenAPI schema](http://127.0.0.1:8000/openapi.json). Check [GET /health](http://127.0.0.1:8000/health) for a `200` response. Stop the server with **Ctrl+C**.

## API reference

| Method | Path | Authentication | Success |
| --- | --- | --- | --- |
| GET | `/health` | Public | `200` · API liveness |
| POST | `/auth/register` | Public | `201` · Public profile |
| POST | `/auth/login` | Public | `200` · Bearer access token |
| GET | `/users/me` | Bearer token | `200` · Current user's profile |

Both POST endpoints accept `application/json`. The following examples use fictional credentials.

### Register an account

In Swagger UI, expand **POST /auth/register**, choose **Try it out**, paste the JSON and select **Execute**.

```json
{
  "email": "learner@example.com",
  "username": "learner_01",
  "password": "practice password only"
}
```

| Field | Registration rules |
| --- | --- |
| `email` | Valid email format, up to 254 characters. Stored and looked up in lowercase. |
| `username` | 3–30 ASCII letters, digits or underscores. Unique regardless of letter case. |
| `password` | 15–128 characters. Case and spaces are preserved. |

Extra fields such as `is_active` are rejected. SQLite enforces uniqueness. New accounts start active.

**Example response · 201 Created**

```json
{
  "id": 1,
  "email": "learner@example.com",
  "username": "learner_01",
  "is_active": true
}
```

The generated ID depends on the existing data. Repeating the same registration returns `409`.

### Sign in

Execute **POST /auth/login** with just the email and password. The login schema accepts passwords of 1–128 characters. Argon2id then checks the submitted password against the stored hash.

```json
{
  "email": "learner@example.com",
  "password": "practice password only"
}
```

**Example response · 200 OK**

```json
{
  "access_token": "<signed JWT>",
  "token_type": "bearer",
  "expires_in": 900
}
```

The placeholder represents the token returned by your server. The response includes `Cache-Control: no-store`. Unknown emails, incorrect passwords and inactive accounts receive the same `401` message. The application also performs a dummy password verification for unknown emails to reduce timing differences.

### Retrieve your profile

1. Copy only the `access_token` value from your successful login response, without quotes.
2. In Swagger UI, select **Authorize**, paste the token alone, then select **Authorize** and **Close**.
3. Execute **GET /users/me**. The response should match the public profile returned at registration.
4. Select **Logout** in the authorization dialog and repeat the request. Expect `401`.

Swagger UI adds the Bearer prefix. Other HTTP clients should send this header.

```http
Authorization: Bearer <access_token>
```

The API determines the user ID from the signed `sub` claim. The client does not supply an ID in the path or request body. When the token expires, sign in again.

### Error responses

| Status | Typical cause | What to check |
| --- | --- | --- |
| `401 Unauthorized` | Incorrect credentials, inactive account, missing or invalid token | Check the account and sign in again. |
| `409 Conflict` | Email or username already registered | Use a unique email and username. |
| `422 Unprocessable Entity` | Missing, malformed or unexpected fields | Inspect the field location and message in `detail`. |
| `429 Too Many Requests` | Login limit reached | Wait the number of seconds in `Retry-After`. |

Authentication errors use a string in `detail`. Validation errors use a list of field locations, messages and error types. The custom handler omits raw submitted values.

## Architecture

```mermaid
flowchart TD
    A[Client] --> B[FastAPI routes]
    B --> C[Register]
    B --> D[Login]
    B --> E[Current profile]
    C --> F[Validate input and hash password]
    F --> G[(SQLite users)]
    D --> H[Check IP rate limit]
    H --> I[Verify password and active status]
    G --> I
    I --> J[Issue signed JWT]
    E --> K[Validate Bearer token]
    K --> L[Check current account status]
    G --> L
    L --> M[Return public profile]
```

FastAPI lifespan loads the signing key, creates the users table if needed and initializes the login limiter. The database dependency opens a connection for each request that needs one and closes it after use.

### Project structure

| Path | Responsibility |
| --- | --- |
| `app/__init__.py` | Defines the application package |
| `app/main.py` | Lifespan, endpoints, authentication dependency and validation error handler |
| `app/database.py` | SQLite table initialization and connection management |
| `app/schemas.py` | Pydantic models for requests and responses |
| `app/security.py` | Argon2id hashing and verification, JWT creation and validation |
| `app/rate_limiter.py` | Thread-safe, in-memory sliding window limiter |
| `scripts/manage_user.py` | Local account activation and deactivation |
| `tests/test_auth.py` | Pytest fixtures, API integration tests and limiter unit test |
| `requirements.txt` | Python dependencies |
| `.env.example` | Configuration template |
| `.gitignore` | Excludes local secrets, database files, virtual environments and caches |

### SQLite users table

| Column | Type | Constraint or purpose |
| --- | --- | --- |
| `id` | INTEGER | Auto-incrementing primary key |
| `email` | TEXT | Required and unique |
| `username` | TEXT | Required and unique with `COLLATE NOCASE` |
| `password_hash` | TEXT | Required encoded Argon2id hash. Excluded from public responses. |
| `is_active` | INTEGER | Defaults to `1` for active. Use `0` for inactive. |

The table is initialized with `CREATE TABLE IF NOT EXISTS`. Changes to an existing schema require a separate migration.

## Account management

Use a second terminal with the virtual environment activated. These commands modify the local project database. Use a practice account you registered earlier.

```shell
python scripts/manage_user.py --help
python scripts/manage_user.py learner@example.com deactivate
```

Try signing in and accessing `/users/me` with an existing token. Both requests should return `401`. Reactivate the account after testing.

```shell
python scripts/manage_user.py learner@example.com activate
```

Deactivation preserves the account and password hash. An unexpired token can work again after reactivation because the application checks current account status on each profile request. The utility requires local database access and is intended for development.

## Tests

Run from the project root with the virtual environment active. Uvicorn can remain stopped. The test fixture starts the application through `TestClient`, creates a temporary SQLite database and supplies a fresh signing secret.

```shell
python -m pytest tests/test_auth.py -v
```

The suite contains **19 cases**. Pytest counts each parameterized input separately.

| Area | Cases | What the suite verifies |
| --- | ---: | --- |
| Health | 1 | Application startup and liveness |
| Registration | 7 | Public fields, Argon2id storage, duplicate email and username, invalid fields and password redaction |
| Login and profile | 4 | Token lifetime, invalid credentials, missing credentials and profile isolation |
| Invalid JWTs | 4 | Expired token, missing expiration, incorrect signature and malformed token |
| Inactive account | 1 | Login and existing token access after deactivation |
| Rate limiting | 2 | HTTP 429, retry interval, recovery, rolling window and separate clients |

Run selected tests while developing.

```shell
python -m pytest tests/test_auth.py::test_invalid_credentials -v
python -m pytest tests/test_auth.py::test_invalid_token -v
python -m pytest tests/test_auth.py -k "login_limit or sliding_window" -v
```

The expiry test signs an already expired token for an existing test user. The limiter tests replace only the limiter clock, so the suite needs no real-time waiting.

## Security and limitations

This is a learning project designed for local development. Review these points before deployment.

- **Token lifecycle.** HS256 tokens require `sub`, `iat` and `exp`. Their contents are readable. Swagger Logout removes the local credential. Server-side revocation and refresh tokens are outside the current implementation.
- **Login throttling.** The first five validly structured attempts from one IP within 60 seconds reach authentication, including successful logins. Further attempts receive `429` until a slot opens. Rejected attempts do not extend the window. Requests rejected during validation bypass this limiter.
- **Deployment.** The limiter resets on restart and each worker has independent counters. Shared IPs can affect multiple users. Review shared atomic rate limits, registration throttling, account-level controls and trusted proxy settings.
- **Credential handling.** Use HTTPS, protect signing keys, plan key rotation and review client token storage. Keep passwords, hashes, tokens and secrets out of logs and Git. Cookie-based authentication would also require a CSRF review.
- **Account lifecycle.** Add email verification, account recovery and security audit logging. Review account enumeration through registration conflicts. If refresh tokens are introduced, design rotation, reuse detection and revocation together.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `JWT_SECRET is missing or too short` | Verify the root `.env` file contains the generated key and restart Uvicorn. |
| `NameError: name 'bearer' is not defined` | Define `bearer = HTTPBearer(auto_error=False)` before `get_current_user()`. |
| `ModuleNotFoundError: No module named 'app'` | Run `python -m pytest` or Uvicorn from the project root. |
| `404` at the base URL | Open `/docs` or `/health`. No root endpoint is defined. |
| Previously registered user cannot be found | Confirm the server was started in the directory containing the intended `users.db`. |
| `401` immediately after Swagger authorization | Sign in again and paste only the raw token into the Authorize dialog. Check the account is active. |

## Author

Rari Raj C
