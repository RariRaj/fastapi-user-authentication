# User Registration and Login System

A backend authentication API built using FastAPI and Python.

This project focuses on learning secure user registration,
authentication, password hashing, JWT-based authorization,
input validation and automated API testing.

## Planned Features

- User registration
- Unique email and username validation
- Password hashing using Argon2id
- User login
- JWT access token generation
- Token expiry validation
- Protected user profile endpoint
- Active and inactive user checks
- Login rate limiting
- Automated API testing

## Technology Stack

- Python 3.11
- FastAPI
- Uvicorn
- SQLite
- Pydantic
- Argon2id
- PyJWT
- Pytest
- HTTPX

## Planned API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /auth/register | Register a new user |
| POST | /auth/login | Authenticate a user |
| GET | /users/me | Retrieve the current user's profile |

## Project Status

## Account Status Management

The project includes a local development utility for
activating and deactivating registered user accounts.

### Deactivate a user

```bash
python scripts/manage_user.py rari@example.com deactivate
```

### Activate a user

```bash
python scripts/manage_user.py rari@example.com activate
```

### View available commands

```bash
python scripts/manage_user.py --help
```

### Authentication behavior

- Active users can log in and access their profiles.
- Inactive users cannot obtain new access tokens.
- Inactive users cannot access protected endpoints.
- Account status is checked against the database.
- Reactivation can restore access through an existing
  unexpired JWT because token revocation is not implemented.

This utility is intended for local development and testing.

## Author

Rari Raj C