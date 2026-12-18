from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import initialize


@asynccontextmanager
async def lifespan(app: FastAPI):

    # Application startup
    app.state.path = "users.db"

    initialize(app.state.path)

    print("Database initialized successfully.")

    yield

    # Application shutdown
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


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "message": "Authentication API is running successfully"
    }