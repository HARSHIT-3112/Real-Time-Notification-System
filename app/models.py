"""
app/models.py
=============
Our ORM MODELS — Python classes that map one-to-one to database tables.

The mental model:
    class   ->  a TABLE           (Notification  -> "notifications")
    attribute -> a COLUMN         (message       -> the "message" column)
    instance -> a ROW             (Notification(...) -> one row of data)

These classes are pure definition. They do NOT touch the database on their own;
they describe its SHAPE. Creating the table and inserting rows happens later,
through the engine and a Session.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base  # the registry every model must inherit from


class Notification(Base):
    """One notification, addressed to one user."""

    # The real table name in Postgres. Convention: lowercase, plural.
    __tablename__ = "notifications"

    # PRIMARY KEY. A unique integer the database auto-generates (1, 2, 3, ...).
    # `Mapped[int]` is a type hint telling SQLAlchemy (and your editor) "this
    # column holds an int". `mapped_column(...)` configures the actual column.
    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # WHO the notification is for. Now a real FOREIGN KEY: user_id MUST reference
    # an existing users.id (the database enforces it — no orphan notifications).
    # ondelete="CASCADE": if the user is deleted, their notifications go too.
    # index=True: fast "all notifications for user X" lookups. NOT NULL: every
    # notification must have an owner.
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    # WHAT it says. Text = unbounded-length string (unlike String(n), which
    # caps length). A message body has no natural length limit, so Text fits.
    message: Mapped[str] = mapped_column(Text, nullable=False)

    # Optional heading. `Mapped[str | None]` + nullable=True means this column
    # is allowed to be empty (NULL).
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # READ state. Boolean = True/False. default=False means: when we create a
    # Notification in Python without specifying is_read, SQLAlchemy sets it to
    # False before insert. NOT NULL: it must always be one or the other.
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Priority level of the notification: 0 = normal, higher = more urgent.
    # A real feature (urgent alerts jump the queue later). NOT NULL, but because
    # the table may ALREADY have rows, we give a server_default so existing rows
    # are backfilled with 0 when this column is added via migration.
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    # WHEN it was created, WITH timezone (timestamptz) so times are unambiguous.
    # server_default=func.now() tells the DATABASE to fill this in with its own
    # current time at insert. (Contrast with `default=` above, which fills a
    # value in PYTHON. Using the DB's clock keeps timestamps consistent even if
    # many app servers have slightly different clocks.)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        """A readable representation for debugging/printing. Not stored in the DB."""
        return (
            f"<Notification id={self.id} user_id={self.user_id} "
            f"is_read={self.is_read}>"
        )


class User(Base):
    """A user account. Maps to the 'users' table."""

    __tablename__ = "users"

    # Unique integer handle. Notifications will point at this via user_id (a
    # foreign key), once we wire that relationship up.
    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # The login identifier. unique=True: the DATABASE enforces no two accounts
    # share an email (the final referee, safe even against race conditions).
    # index=True: we look users up by email on every login, so make it fast.
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )

    # The password HASH — never the real password. String is fine because a
    # bcrypt hash is a fixed-length string like "$2b$12$....".
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    # When the account was created. DB fills it in with its own clock.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r}>"
