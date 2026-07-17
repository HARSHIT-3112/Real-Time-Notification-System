"""
app/dependencies.py
===================
Reusable FastAPI dependencies for authentication.

get_current_user is the gate: any route that wants "you must be logged in" just
declares `current_user: User = Depends(get_current_user)`. FastAPI runs this
first; if it raises, the route body never executes.
"""

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import decode_access_token

# HTTPBearer teaches FastAPI to look for an `Authorization: Bearer <token>`
# header and pull the token out of it. It also makes the /docs page show an
# "Authorize" button. If the header is missing/malformed it errors before our
# code runs.
bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Turn a bearer token into the User it represents.

    Steps:
      1. Extract the raw token string from the Authorization header.
      2. Verify its signature + expiry and read the payload (decode_access_token).
      3. Pull the 'sub' claim (the user id we stored at login).
      4. LOOK THE USER UP in the database (option b) — this both fetches their
         current data AND rejects tokens for users who no longer exist.
    Any failure → 401 with the same generic message (don't leak specifics).
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},  # standard hint for 401 on bearer auth
    )

    token = credentials.credentials  # the part after "Bearer "

    try:
        payload = decode_access_token(token)   # raises if tampered or expired
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except jwt.InvalidTokenError:
        raise credentials_exception

    # The DB lookup — the heart of "option b".
    user = db.get(User, int(user_id))
    if user is None:
        # Valid token, but the user was deleted/never existed → reject.
        raise credentials_exception

    return user
