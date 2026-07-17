"""
app/schemas.py
==============
Pydantic SCHEMAS — the shape of data crossing the API boundary (the JSON in
requests and responses).

Keep this mentally separate from app/models.py:
    models.py  = how data is STORED   (database tables, incl. hashed_password)
    schemas.py = how data is EXCHANGED (validated input, filtered output)

FastAPI uses these classes to (a) validate & parse incoming JSON and (b) decide
exactly which fields go OUT in a response.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr


class UserCreate(BaseModel):
    """
    The signup REQUEST body. This is what a client must send.

    - email: EmailStr -> Pydantic rejects anything that isn't a valid email,
      automatically, before our code runs.
    - password: the RAW password (over HTTPS in production). We hash it
      immediately in the route and never store it as-is.
    """

    email: EmailStr
    password: str


class UserRead(BaseModel):
    """
    The user RESPONSE shape. This is what we send BACK.

    Notice what's missing: there is NO password and NO hashed_password field.
    Because Pydantic only serializes the fields declared here, the hash CANNOT
    leak out — even if the route hands Pydantic a full User object. Whitelist by
    construction.
    """

    id: int
    email: EmailStr
    created_at: datetime

    # from_attributes=True lets Pydantic build this schema by reading ATTRIBUTES
    # off an object (like our SQLAlchemy User: user.id, user.email, ...), instead
    # of only from a dict. This is what lets us `return user` (an ORM object)
    # and have FastAPI turn it into this filtered JSON.
    model_config = ConfigDict(from_attributes=True)


class NotificationCreate(BaseModel):
    """
    The create-notification REQUEST body.

    Notice what's ABSENT: no user_id (the owner is taken from the JWT, never the
    client), no is_read (new notifications start unread), no id/created_at (the
    DB assigns those). A client can only set the content — nothing about
    ownership or state. Safety by schema design.
    """

    message: str
    title: str | None = None
    priority: int = 0


class NotificationRead(BaseModel):
    """The notification RESPONSE shape (what we send back)."""

    id: int
    user_id: int
    message: str
    title: str | None
    is_read: bool
    priority: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    """The login REQUEST body: the credentials a user submits."""

    email: EmailStr
    password: str


class Token(BaseModel):
    """
    The login RESPONSE: the issued JWT.

    token_type="bearer" is the standard label; clients then send the token as
    the header  `Authorization: Bearer <access_token>`.
    """

    access_token: str
    token_type: str = "bearer"
