import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    create_engine,
    event,
    String,
    Text,
    Integer,
    Boolean,
    Float,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from .config import settings


def now():
    return datetime.now(timezone.utc).timestamp()


def uid():
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    # Freeze schema inference across SQLAlchemy upgrades (2.1 defaults to Double).
    type_annotation_map = {float: Float()}


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password: Mapped[str] = mapped_column(Text)
    created: Mapped[float] = mapped_column(default=now)


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(100))
    branding: Mapped[str] = mapped_column(Text, default="{}")


class Member(Base):
    __tablename__ = "memberships"
    org_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(30), default="developer")


class Session(Base):
    __tablename__ = "sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    csrf: Mapped[str] = mapped_column(String(64))
    expires: Mapped[float] = mapped_column(index=True)


class Reset(Base):
    __tablename__ = "password_resets"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    expires: Mapped[float]


class Provider(Base):
    __tablename__ = "providers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(40))
    base_url: Mapped[str] = mapped_column(String(2048), default="")
    credential: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="unverified")
    models: Mapped[str] = mapped_column(Text, default="[]")
    last_checked: Mapped[float | None]
    created: Mapped[float] = mapped_column(default=now)


class APIKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    prefix: Mapped[str] = mapped_column(String(16))
    provider_id: Mapped[str | None] = mapped_column(ForeignKey("providers.id"))
    scopes: Mapped[str] = mapped_column(String(100), default="chat,models")
    rpm: Mapped[int] = mapped_column(Integer, default=60)
    request_limit: Mapped[int] = mapped_column(Integer, default=10000)
    requests: Mapped[int] = mapped_column(Integer, default=0)
    window: Mapped[int] = mapped_column(Integer, default=0)
    window_count: Mapped[int] = mapped_column(Integer, default=0)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    expires: Mapped[float | None]
    last_used: Mapped[float | None]
    created: Mapped[float] = mapped_column(default=now)


class RequestLog(Base):
    __tablename__ = "api_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    key_id: Mapped[str] = mapped_column(ForeignKey("api_keys.id"))
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"))
    model: Mapped[str] = mapped_column(String(256))
    status: Mapped[int] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer)
    streaming: Mapped[bool] = mapped_column(Boolean)
    usage: Mapped[str | None] = mapped_column(Text)
    created: Mapped[float] = mapped_column(default=now, index=True)
    __table_args__ = (Index("ix_requests_org_created", "org_id", "created"),)


class Audit(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    actor: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(100))
    resource: Mapped[str] = mapped_column(String(100), default="")
    created: Mapped[float] = mapped_column(default=now)


engine = create_engine(
    settings().database_url,
    pool_pre_ping=True,
    **(
        {"connect_args": {"check_same_thread": False, "timeout": 20}}
        if settings().database_url.startswith("sqlite")
        else {}
    )
)
if settings().database_url.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def pragma(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")


DB = sessionmaker(engine, expire_on_commit=False)


def database():
    with DB() as db:
        yield db


def audit(db, org, actor, action, resource=""):
    db.add(Audit(org_id=org, actor=actor, action=action, resource=resource))


class Throttle(Base):
    __tablename__ = "throttles"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    expires: Mapped[float] = mapped_column(index=True)
