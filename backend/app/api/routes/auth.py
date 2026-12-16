from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import User, UserProfile
from app.schemas.auth import (
    LoginIn,
    MeOut,
    ProfileOut,
    RegisterIn,
    TokenOut,
    UserOut,
    UserUpdate,
)

router = APIRouter(prefix="/auth", tags=["认证"])


def _profile_out(profile: UserProfile | None) -> ProfileOut:
    if profile is None:
        return ProfileOut()
    preferences = profile.preferences or {}
    return ProfileOut(
        level=profile.level,
        summary=profile.long_term_summary,
        facts=[str(item) for item in (preferences.get("facts") or [])],
        preferences=[str(item) for item in (preferences.get("preferences") or [])],
    )


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterIn, db: AsyncSession = Depends(get_db)) -> TokenOut:
    exists = await db.scalar(select(User).where(User.email == payload.email))
    if exists is not None:
        raise HTTPException(status_code=409, detail="该邮箱已注册，请直接登录")

    nickname = payload.nickname.strip() or payload.email.split("@")[0][:20]
    user = User(
        email=payload.email,
        nickname=nickname,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.flush()
    db.add(UserProfile(user_id=user.id, preferences={}))
    await db.commit()
    await db.refresh(user)

    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
async def login(payload: LoginIn, db: AsyncSession = Depends(get_db)) -> TokenOut:
    user = await db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="邮箱或密码不正确")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被停用")

    from datetime import datetime, timezone

    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.get("/me", response_model=MeOut)
async def me(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> MeOut:
    profile = await db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    return MeOut(user=UserOut.model_validate(user), profile=_profile_out(profile))


@router.patch("/me", response_model=MeOut)
async def update_me(
    payload: UserUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    if payload.nickname:
        user.nickname = payload.nickname.strip()[:32] or user.nickname

    profile = await db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if profile is None:
        profile = UserProfile(user_id=user.id, preferences={})
        db.add(profile)
        await db.flush()

    if payload.level:
        profile.level = payload.level[:32]
    if payload.preferences is not None:
        merged = dict(profile.preferences or {})
        merged.update(payload.preferences)
        profile.preferences = merged

    await db.commit()
    await db.refresh(user)
    await db.refresh(profile)
    return MeOut(user=UserOut.model_validate(user), profile=_profile_out(profile))
