"""FastAPI dependencies for resolving optional and required account sessions.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""

from typing import Annotated

from fastapi import Cookie, Depends, HTTPException

from adapter.db.beliefdb.auth.entity.account_entity import AccountEntity
from adapter.db.beliefdb.auth.repository.auth_repository import AuthRepository
from application.composition import (
    get_auth_repository,
    get_change_password_usecase,
    get_login_usecase,
    get_logout_usecase,
    get_register_usecase,
    get_resolve_session_usecase,
)
from core.belief.auth.change_password_usecase import ChangePasswordUsecase
from core.belief.auth.login_usecase import LoginUsecase
from core.belief.auth.logout_usecase import LogoutUsecase
from core.belief.auth.register_usecase import RegisterUsecase
from core.belief.auth.resolve_session_usecase import ResolveSessionUsecase

SESSION_COOKIE = "belief_session"

AuthRepositoryDep = Annotated[AuthRepository, Depends(get_auth_repository)]


def provide_register_usecase(repository: AuthRepositoryDep) -> RegisterUsecase:
    return get_register_usecase(repository)


def provide_login_usecase(repository: AuthRepositoryDep) -> LoginUsecase:
    return get_login_usecase(repository)


def provide_logout_usecase(repository: AuthRepositoryDep) -> LogoutUsecase:
    return get_logout_usecase(repository)


def provide_change_password_usecase(
    repository: AuthRepositoryDep,
) -> ChangePasswordUsecase:
    return get_change_password_usecase(repository)


def provide_resolve_session_usecase(
    repository: AuthRepositoryDep,
) -> ResolveSessionUsecase:
    return get_resolve_session_usecase(repository)


RegisterUsecaseDep = Annotated[RegisterUsecase, Depends(provide_register_usecase)]
LoginUsecaseDep = Annotated[LoginUsecase, Depends(provide_login_usecase)]
LogoutUsecaseDep = Annotated[LogoutUsecase, Depends(provide_logout_usecase)]
ChangePasswordUsecaseDep = Annotated[
    ChangePasswordUsecase, Depends(provide_change_password_usecase)
]
ResolveSessionUsecaseDep = Annotated[
    ResolveSessionUsecase, Depends(provide_resolve_session_usecase)
]


def get_optional_user(
    usecase: ResolveSessionUsecaseDep,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> AccountEntity | None:
    """Resolve a session cookie when present; visitors resolve to None."""
    result = usecase.execute(ResolveSessionUsecase.RequestDto(token=token))
    return result.account if result else None


OptionalUserDep = Annotated[AccountEntity | None, Depends(get_optional_user)]


def get_current_user(user: OptionalUserDep) -> AccountEntity:
    """Require a valid account session."""
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


CurrentUserDep = Annotated[AccountEntity, Depends(get_current_user)]
