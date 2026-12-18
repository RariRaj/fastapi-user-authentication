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

Under development.

## Author

Rari Raj C