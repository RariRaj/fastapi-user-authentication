from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr
)

class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)

    password: SecretStr = Field(
        min_length=1,
        max_length=128
    )

class UserCreate(Login):
    username: str = Field(
        pattern=r"^[a-zA-Z0-9_]{3,30}$"
    )

    password: SecretStr = Field(
        min_length=15,
        max_length=128
    )
class UserPublic(BaseModel):
    id: int
    email: EmailStr
    username: str
    is_active: bool

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int