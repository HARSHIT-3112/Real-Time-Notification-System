"""
app/routers/auth.py
===================
Authentication routes. For now: signup.

This is an APIRouter — a mini collection of routes that main.py plugs into the
main app. Keeping auth routes here (instead of in main.py) keeps the app modular.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas import LoginRequest, Token, UserCreate, UserRead
from app.security import create_access_token, hash_password, verify_password

# prefix="/auth": every route here is automatically under /auth (so the path
# below becomes /auth/signup). tags=["auth"] groups these in the /docs page.
router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=UserRead,                 # <-- the OUTPUT filter (whitelist)
    status_code=status.HTTP_201_CREATED,     # 201 = "a new resource was created"
)
def signup(payload: UserCreate, db: Session = Depends(get_db)) -> User:
    """
    Create a new user account.

    Parameters:
      payload: UserCreate  -> FastAPI parses & VALIDATES the JSON body into this
                              schema. Invalid email? Request rejected with 422
                              before this function even runs.
      db: Session          -> injected by Depends(get_db); a fresh Session that
                              FastAPI closes for us afterward.

    Returns the created User. Even though it's a full ORM object (with
    hashed_password), `response_model=UserRead` filters the output down to
    id/email/created_at — the hash never leaves the server.
    """
    # 1. Enforce the unique-email rule with a friendly error. (The DB's UNIQUE
    #    constraint is the ultimate backstop, but checking here lets us return a
    #    clean 409 instead of a raw database error.)
    existing = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    # 2. Hash the password (never store the raw one) and build the User.
    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )

    # 3. Persist: add -> commit -> refresh (reload DB-generated id & created_at).
    db.add(user)
    db.commit()
    db.refresh(user)

    return user


@router.post("/login", response_model=Token)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> Token:
    """
    Verify credentials and, if valid, issue a signed JWT.

    Security note: we return the SAME 401 whether the email doesn't exist OR the
    password is wrong. Telling an attacker "that email exists but the password is
    wrong" would leak which emails are registered (user enumeration). Same error
    for both cases closes that leak.
    """
    user = db.execute(
        select(User).where(User.email == payload.email)
    ).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # The token's subject is the user's id (as a string, per the JWT spec).
    access_token = create_access_token(subject=str(user.id))
    return Token(access_token=access_token)


@router.get("/me", response_model=UserRead)
def read_me(current_user: User = Depends(get_current_user)) -> User:
    """
    Return the currently-logged-in user. This route is PROTECTED: the
    Depends(get_current_user) runs first, so if there's no valid token, this
    body never executes and the caller gets a 401. If we get here, current_user
    is a real, current User loaded from the database.
    """
    return current_user
