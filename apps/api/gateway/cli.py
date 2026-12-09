"""Operator-only maintenance commands. Never expose these via HTTP."""

import argparse
from sqlalchemy import select, delete
from .db import DB, User, Member, Reset, RequestLog, Session, Throttle, now, audit
from .security import token, digest
from .config import settings


def main():
    parser = argparse.ArgumentParser(description="Universal AI Gateway operator tools")
    sub = parser.add_subparsers(dest="command", required=True)
    reset = sub.add_parser(
        "reset-password", help="Issue a single-use reset token (requires server access)"
    )
    reset.add_argument("email")
    sub.add_parser(
        "prune", help="Delete expired auth data and request history outside retention"
    )
    args = parser.parse_args()
    with DB() as db:
        if args.command == "reset-password":
            u = db.scalar(select(User).where(User.email == args.email.lower()))
            if not u:
                parser.error("User not found")
            raw = token()
            db.execute(delete(Reset).where(Reset.user_id == u.id))
            db.add(Reset(digest=digest(raw), user_id=u.id, expires=now() + 1800))
            for m in db.scalars(select(Member).where(Member.user_id == u.id)):
                audit(db, m.org_id, "operator", "password_reset.issued", u.id)
            db.commit()
            print(
                "Single-use token (expires in 30 minutes). Deliver through a verified secure channel:"
            )
            print(raw)
            print(
                'Submit POST /api/auth/reset with {"token": "…", "password": "new password"}.'
            )
        else:
            for cls in (Reset, Session, Throttle):
                db.execute(delete(cls).where(cls.expires < now()))
            result = db.execute(
                delete(RequestLog).where(
                    RequestLog.created < now() - settings().retention_days * 86400
                )
            )
            db.commit()
            print(
                f"Deleted {result.rowcount} expired request records. Audit logs retained."
            )


if __name__ == "__main__":
    main()
