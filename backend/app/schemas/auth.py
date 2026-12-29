from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class AuthSessionRead(BaseModel):
    username: str
    role: str
    csrf_token: str
