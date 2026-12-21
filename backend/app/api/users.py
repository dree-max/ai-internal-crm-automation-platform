import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserRole
from app.schemas import UserOut, UserUpdate
from app.security import (
    PasswordPolicyError,
    hash_password,
    require_admin,
    validate_password_policy,
)

router = APIRouter(prefix="/api/users", tags=["users"], dependencies=[Depends(require_admin)])
logger = logging.getLogger(__name__)


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return user


def _active_admin_count(db: Session) -> int:
    return (
        db.query(User)
        .filter(User.role == UserRole.ADMIN.value, User.is_active.is_(True))
        .count()
    )


def _guard_last_admin(db: Session, target: User, *, action: str) -> None:
    """Never let the workspace end up without an active admin."""
    if target.role != UserRole.ADMIN.value or not target.is_active:
        return
    if _active_admin_count(db) <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"The workspace needs at least one active admin, so you cannot {action} the last one.",
        )


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)) -> list[User]:
    return db.query(User).order_by(User.created_at.asc()).all()


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db)) -> User:
    return _get_user_or_404(db, user_id)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> User:
    user = _get_user_or_404(db, user_id)
    updates = payload.model_dump(exclude_unset=True)

    if user.id == admin.id:
        if updates.get("is_active") is False:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate yourself.")
        if updates.get("role") == UserRole.MEMBER.value:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot demote yourself.")

    if updates.get("role") == UserRole.MEMBER.value:
        _guard_last_admin(db, user, action="demote")

    if updates.get("is_active") is False:
        _guard_last_admin(db, user, action="deactivate")

    new_password = updates.pop("password", None)
    if new_password:
        try:
            validate_password_policy(new_password, email=user.email, name=user.name)
        except PasswordPolicyError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        user.hashed_password = hash_password(new_password)
        # Force the member to sign in again everywhere with the new password.
        user.token_version = int(user.token_version or 0) + 1
        logger.info("auth.password.reset_by_admin user=%s admin=%s", user.email, admin.email)

    role_update = updates.pop("role", None)
    if role_update is not None:
        user.role = role_update.value if hasattr(role_update, "value") else role_update

    for field, value in updates.items():
        if value is not None:
            setattr(user, field, value)

    if user.is_active is False:
        # Deactivation revokes any live session immediately.
        user.token_version = int(user.token_version or 0) + 1

    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", response_model=UserOut)
def deactivate_user(
    user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> User:
    """Soft delete: deactivates the account and blocks future logins."""
    if user_id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate yourself.")
    user = _get_user_or_404(db, user_id)
    _guard_last_admin(db, user, action="deactivate")
    user.is_active = False
    user.token_version = int(user.token_version or 0) + 1
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("auth.user.deactivated user=%s admin=%s", user.email, admin.email)
    return user
