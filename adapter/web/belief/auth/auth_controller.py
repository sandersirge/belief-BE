"""HTTP endpoints for registration, login, and account maintenance.

AI assistance: developed by the team: Sander Sirge's changes made with Claude
(Anthropic) and those by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

import re

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from adapter.observability.belief_metrics import get_metrics
from adapter.web.belief.auth.account_response import AccountResponse
from adapter.web.belief.auth.auth_dependencies import (
    SESSION_COOKIE,
    ChangePasswordUsecaseDep,
    CurrentUserDep,
    LoginUsecaseDep,
    LogoutUsecaseDep,
    RegisterUsecaseDep,
)
from application.config import get_session_cookie_secure
from core.belief.auth.change_password_usecase import ChangePasswordUsecase
from core.belief.auth.errors import (
    AuthenticationRequiredError,
    IncorrectPasswordError,
    InvalidCredentialsError,
    UsernameTakenError,
)
from core.belief.auth.login_usecase import LoginUsecase
from core.belief.auth.logout_usecase import LogoutUsecase
from core.belief.auth.register_usecase import RegisterUsecase

router = APIRouter(prefix="/auth", tags=["auth"])
_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,32}$")
_SESSION_MAX_AGE = 60 * 60 * 24 * 14


class Credentials(BaseModel):
    """Username and password request body."""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class PasswordChange(BaseModel):
    """Current and replacement password request body."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


def _validate_username(username: str) -> str:
    username = username.strip()
    if not _USERNAME_PATTERN.fullmatch(username):
        raise HTTPException(
            status_code=422,
            detail="Username must be 3-32 letters, numbers, or underscores",
        )
    return username


def _validate_password(password: str) -> None:
    if (
        len(password) < 8
        or not re.search(r"[a-z]", password)
        or not re.search(r"[A-Z]", password)
        or not re.search(r"\d", password)
        or not re.search(r"[^A-Za-z0-9]", password)
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Password must be at least 8 characters and include lowercase, "
                "uppercase, a number, and a symbol"
            ),
        )


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=_SESSION_MAX_AGE,
        httponly=True,
        secure=get_session_cookie_secure(),
        samesite="lax",
        path="/",
    )


@router.post("/register", response_model=AccountResponse, status_code=201)
def register(
    credentials: Credentials, response: Response, usecase: RegisterUsecaseDep
) -> AccountResponse:
    """Create an account and establish its browser session."""
    username = _validate_username(credentials.username)
    _validate_password(credentials.password)
    try:
        result = usecase.execute(
            RegisterUsecase.RequestDto(username=username, password=credentials.password)
        )
    except UsernameTakenError as error:
        raise HTTPException(
            status_code=409, detail="Username is already taken"
        ) from error
    _set_session_cookie(response, result.token)
    return AccountResponse.from_entity(result.account)


@router.post("/login", response_model=AccountResponse)
def login(
    credentials: Credentials, response: Response, usecase: LoginUsecaseDep
) -> AccountResponse:
    """Verify credentials and establish a browser session."""
    try:
        result = usecase.execute(
            LoginUsecase.RequestDto(
                username=credentials.username, password=credentials.password
            )
        )
    except InvalidCredentialsError as error:
        get_metrics().record_login("failure")
        raise HTTPException(
            status_code=401, detail="Invalid username or password"
        ) from error
    get_metrics().record_login("success")
    _set_session_cookie(response, result.token)
    return AccountResponse.from_entity(result.account)


@router.get("/me", response_model=AccountResponse)
def get_current_account(user: CurrentUserDep) -> AccountResponse:
    """Return the identity associated with the current session."""
    return AccountResponse.from_entity(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, usecase: LogoutUsecaseDep) -> Response:
    """Revoke and expire the browser session cookie, if present."""
    usecase.execute(LogoutUsecase.RequestDto(token=request.cookies.get(SESSION_COOKIE)))
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=get_session_cookie_secure(),
        samesite="lax",
        path="/",
    )
    response.status_code = 204
    return response


@router.post("/password", status_code=204)
def change_password(
    passwords: PasswordChange,
    request: Request,
    response: Response,
    usecase: ChangePasswordUsecaseDep,
    user: CurrentUserDep,
) -> Response:
    """Verify the current password and replace it without ending this session."""
    _validate_password(passwords.new_password)
    try:
        usecase.execute(
            ChangePasswordUsecase.RequestDto(
                account=user,
                current_password=passwords.current_password,
                new_password=passwords.new_password,
                token=request.cookies.get(SESSION_COOKIE),
            )
        )
    except IncorrectPasswordError as error:
        raise HTTPException(
            status_code=401, detail="Current password is incorrect"
        ) from error
    except AuthenticationRequiredError as error:
        raise HTTPException(
            status_code=401, detail="Authentication required"
        ) from error
    response.status_code = 204
    return response
