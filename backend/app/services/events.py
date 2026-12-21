import json
import logging

CHANNEL = "product_events"
log = logging.getLogger("events")


def _iso(value):
    """ISO-8601 with a T separator: every browser (including Safari) parses it."""
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


async def notify(conn, payload: dict) -> None:
    """Publish a change on the Postgres channel. Inside a transaction, NOTIFY is delivered only if
    and when that transaction commits, so listeners never see a rolled-back bid."""
    await conn.execute("SELECT pg_notify(%s, %s)", (CHANNEL, json.dumps(payload, default=_iso)))


def log_email(to_user: str, subject: str) -> None:
    """Emails are out of scope: they are logged to the console instead of sent."""
    log.info("[email -> %s] %s", to_user, subject)
