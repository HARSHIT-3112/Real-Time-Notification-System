"""
app/database.py
===============
The connection layer between our application and PostgreSQL.

This module builds THREE long-lived objects ONCE (when it is first imported at
startup) and hands them to the rest of the app:

  1. engine       -> owns the connection POOL to Postgres
  2. SessionLocal -> a factory that produces short-lived Session objects
  3. Base         -> the registry that all ORM models will inherit from

Nothing here runs a query itself; the machinery is used by request handlers,
which always go through a Session.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings  # central configuration (reads .env)

# ---------------------------------------------------------------------------
# The connection URL. Format:  dialect+driver://user:password@host:port/dbname
#
#   dialect  = postgresql   (which SQL flavor to speak)
#   driver   = psycopg2     (which library speaks it over the socket)
#   user     = notif_user
#   password = notif_pass
#   host     = localhost    (FastAPI runs on the host, outside Docker)
#   port     = 5433         (the HOST port we published; Docker forwards to 5432)
#   dbname   = notifications
#
# We read it from an environment variable so that in production we can inject a
# real secret without changing code. The default points at our local Docker DB.
# (Hardcoding the password as a default is a known dev-only shortcut; we will
#  move secrets into proper config at the auth/config milestone.)
# ---------------------------------------------------------------------------
DATABASE_URL = settings.database_url

# ---------------------------------------------------------------------------
# THE ENGINE — created once, lives for the whole process.
# It manages a POOL of connections (default: 5 kept open + up to 10 overflow).
# It does NOT connect right now; it opens connections lazily on first use and
# then REUSES them instead of reopening. This is the "build the expensive thing
# once at startup" principle, applied to database connections.
# ---------------------------------------------------------------------------
engine = create_engine(
    DATABASE_URL,
    echo=True,           # print every generated SQL statement — invaluable while learning
    pool_pre_ping=True,  # before lending a pooled connection, ping it so we never
                         # hand out a dead one (e.g. after the DB restarted)
)

# ---------------------------------------------------------------------------
# THE SESSION FACTORY — created once. It is NOT a session itself.
# Calling SessionLocal() returns a brand-new Session: a short-lived unit of
# work that borrows a connection from the engine's pool, runs your queries,
# and returns the connection when closed. One Session per request, typically.
#
#   autocommit=False -> changes are grouped into a transaction until we commit
#   autoflush=False  -> we control exactly when pending changes are sent to the DB
# ---------------------------------------------------------------------------
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

# ---------------------------------------------------------------------------
# THE DECLARATIVE BASE — created once.
# Every ORM model (e.g. class Notification) will subclass this Base. SQLAlchemy
# keeps an internal registry on Base that maps each subclass to a real table,
# so it knows how to turn `class Notification` into `CREATE TABLE notifications`.
# ---------------------------------------------------------------------------
Base = declarative_base()


def get_db():
    """
    FastAPI DEPENDENCY that provides a database Session to a route, and always
    closes it afterward.

    How FastAPI uses this: when a route declares `db: Session = Depends(get_db)`,
    FastAPI calls this function, runs it up to `yield`, and injects the yielded
    Session into the route. After the route finishes (success OR error), it
    resumes here and runs the `finally` block — returning the connection to the
    pool. The try/finally guarantees no connection is ever leaked.

    It's a GENERATOR (uses yield), not a normal function: the code before yield
    is "setup", the code after yield is "teardown".
    """
    db = SessionLocal()          # borrow a Session (and a pooled connection)
    try:
        yield db                 # hand it to the route; execution pauses here
    finally:
        db.close()               # runs after the request; returns conn to pool
