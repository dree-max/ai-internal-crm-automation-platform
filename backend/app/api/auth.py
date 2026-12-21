import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User, UserRole
from app.schemas import (
    LoginRequest,
    PasswordChange,
    SessionResponse,
    TokenResponse,
    UserCreate,
    UserOut,
)
from app.security import (
    PasswordPolicyError,
    _cookie_kwargs,
    _set_cookie,
    clear_session_cookies,
    create_access_token,
    dummy_password_hash,
    get_current_user,
    get_optional_user,
    hash_password,
    login_limiter,
    login_rate_limit_keys,
    new_csrf_token,
    set_session_cookies,
    validate_password_policy,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _enforce_password_policy(password: str, *, email: str, name: str) -> None:
    try:
        validate_password_policy(password, email=email, name=name)
    except PasswordPolicyError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _client_ip(request: Request) -> str:
    """Client address for throttling.

    ``X-Forwarded-For`` is client-controlled, so it is only honoured when the
    deployment explicitly says a trusted proxy sets it (TRUST_FORWARDED_FOR).
    """
    if settings.trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def _ttl_seconds() -> int:
    return settings.access_token_ttl_minutes * 60


def _issue_token(user: User) -> str:
    return create_access_token(user.email, user.role, token_version=user.token_version or 0)


def _authenticate(payload: LoginRequest, request: Request, db: Session) -> User:
    """Verify credentials, applying brute-force protection and audit logging."""
    email = _normalize_email(str(payload.email))
    client_ip = _client_ip(request)
    identifier_key, ip_key = login_rate_limit_keys(client_ip, email)

    # Two buckets: one for this account (stops password guessing) and a looser
    # per-IP bucket (stops spraying many accounts from one host).
    retry_after = max(
        login_limiter.retry_after(
            identifier_key,
            limit=settings.login_max_attempts,
            window=settings.login_attempt_window_seconds,
        ),
        login_limiter.retry_after(
            ip_key,
            limit=settings.login_max_attempts_per_ip,
            window=settings.login_attempt_window_seconds,
        ),
    )
    if retry_after:
        logger.warning(
            "auth.login.throttled email=%s ip=%s retry_after=%ss request_id=%s",
            email,
            client_ip,
            retry_after,
            getattr(request.state, "request_id", "-"),
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Please wait a few minutes and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        # Spend the same hashing work as a real verification so the response
        # time does not reveal whether the account exists.
        verify_password(payload.password, dummy_password_hash())
        login_limiter.record_failure(identifier_key)
        login_limiter.record_failure(ip_key)
        logger.warning(
            "auth.login.failed email=%s ip=%s reason=unknown_account request_id=%s",
            email,
            client_ip,
            getattr(request.state, "request_id", "-"),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password."
        )

    if not verify_password(payload.password, user.hashed_password):
        login_limiter.record_failure(identifier_key)
        login_limiter.record_failure(ip_key)
        logger.warning(
            "auth.login.failed email=%s ip=%s reason=bad_password request_id=%s",
            email,
            client_ip,
            getattr(request.state, "request_id", "-"),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password."
        )

    if not user.is_active:
        logger.warning("auth.login.blocked email=%s reason=deactivated", user.email)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    login_limiter.reset(identifier_key)
    logger.info(
        "auth.login.success email=%s role=%s ip=%s request_id=%s",
        user.email,
        user.role,
        client_ip,
        getattr(request.state, "request_id", "-"),
    )
    return user


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: User | None = Depends(get_optional_user),
) -> User:
    """Bootstrap the first admin, then require an admin to add more users."""
    existing_count = db.query(User).count()
    if existing_count > 0 and (actor is None or actor.role != UserRole.ADMIN.value):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Registration is closed. An admin must create additional users.",
        )

    email = _normalize_email(str(payload.email))
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Name is required.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered.")

    _enforce_password_policy(payload.password, email=email, name=name)

    role = UserRole.ADMIN.value if existing_count == 0 else payload.role.value
    user = User(
        email=email,
        name=name,
        hashed_password=hash_password(payload.password),
        role=role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Two first-run registrations racing for the same email (or for the
        # bootstrap admin slot) must not produce a 500 or a duplicate account.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered."
        ) from None
    db.refresh(user)

    logger.info(
        "auth.register user=%s role=%s actor=%s ip=%s request_id=%s",
        user.email,
        user.role,
        actor.email if actor else "bootstrap",
        _client_ip(request),
        getattr(request.state, "request_id", "-"),
    )
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> TokenResponse:
    """Sign in. Sets the browser session cookies and, when enabled, returns a token.

    Kept for scripts and API clients; the web app uses ``POST /api/auth/session``
    so no credential ever reaches JavaScript.
    """
    user = _authenticate(payload, request, db)
    token = _issue_token(user)
    set_session_cookies(response, token, ttl_seconds=_ttl_seconds(), request=request)
    return TokenResponse(
        access_token=token if settings.allow_bearer_tokens else None,
        expires_in=_ttl_seconds(),
        user=UserOut.model_validate(user),
    )


@router.post("/session", response_model=SessionResponse)
def create_session(
    payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> SessionResponse:
    """Cookie-only sign-in for the browser UI."""
    user = _authenticate(payload, request, db)
    set_session_cookies(response, _issue_token(user), ttl_seconds=_ttl_seconds(), request=request)
    return SessionResponse(user=UserOut.model_validate(user), expires_in=_ttl_seconds())


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response) -> None:
    """Clear the browser session cookies."""
    clear_session_cookies(response, request)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    """Revoke every session for the caller, on every device."""
    user.token_version = int(user.token_version or 0) + 1
    db.add(user)
    db.commit()
    clear_session_cookies(response, request)
    logger.info("auth.logout_all email=%s token_version=%s", user.email, user.token_version)


@router.get("/csrf")
def issue_csrf_token(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Ensure the readable CSRF cookie exists for the current session."""
    token = request.cookies.get(settings.csrf_cookie_name) or new_csrf_token()
    _set_cookie(
        response,
        settings.csrf_cookie_name,
        token,
        max_age=_ttl_seconds(),
        httponly=False,
        attrs=_cookie_kwargs(_ttl_seconds(), request),
    )
    return {"csrf_token": token}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    payload: PasswordChange,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TokenResponse:
    """Change the caller's password, revoke other sessions and rotate this one."""
    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is wrong.")
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current one.",
        )

    _enforce_password_policy(payload.new_password, email=user.email, name=user.name)

    user.hashed_password = hash_password(payload.new_password)
    user.token_version = int(user.token_version or 0) + 1
    db.add(user)
    db.commit()
    db.refresh(user)

    logger.info("auth.password.changed email=%s token_version=%s", user.email, user.token_version)
    token = _issue_token(user)
    set_session_cookies(response, token, ttl_seconds=_ttl_seconds(), request=request)
    return TokenResponse(
        access_token=token if settings.allow_bearer_tokens else None,
        expires_in=_ttl_seconds(),
        user=UserOut.model_validate(user),
    )
