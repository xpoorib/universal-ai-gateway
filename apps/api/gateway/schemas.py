from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, EmailStr


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Register(Strict):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    name: str = Field(min_length=1, max_length=100)
    organization: str = Field(min_length=1, max_length=100)


class Login(Strict):
    email: EmailStr
    password: str = Field(max_length=128)


class ProviderInput(Strict):
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["mock", "openai", "openai-compatible"]
    base_url: str = Field(default="", max_length=2048)
    api_key: str = Field(default="", max_length=4096)


class KeyInput(Strict):
    name: str = Field(min_length=1, max_length=100)
    provider_id: str | None = None
    scopes: list[Literal["chat", "models", "usage", "providers"]] = ["chat", "models"]
    rpm: int = Field(default=60, ge=1, le=1000)
    request_limit: int = Field(default=10000, ge=1, le=10000000)
    expires_days: int = Field(default=90, ge=1, le=365)


class Message(Strict):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=100000)


class Chat(Strict):
    model: str = Field(
        min_length=1, max_length=256, description="provider UUID/model identifier"
    )
    messages: list[Message] = Field(min_length=1, max_length=100)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=131072)


class MemberInput(Strict):
    email: EmailStr
    role: Literal["administrator", "developer", "viewer"]


class Branding(Strict):
    app_name: str = Field(min_length=1, max_length=60)
    accent: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")


class ResetComplete(Strict):
    token: str = Field(max_length=200)
    password: str = Field(min_length=12, max_length=128)
