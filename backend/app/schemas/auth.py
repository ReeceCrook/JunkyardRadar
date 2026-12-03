from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field

MIN_PASSWORD_LENGTH = 10


def _normalize_email(v: str) -> str:
    return v.strip().lower()


Email = Annotated[EmailStr, AfterValidator(_normalize_email)]


class RegisterRequest(BaseModel):
    email: Email
    # Length beats composition rules (NIST SP 800-63B). Max bounds hashing cost.
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    display_name: str | None = Field(default=None, max_length=80)


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")
