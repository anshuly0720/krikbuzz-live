"""Sends "Wicket!" to every fan who asked for it, even when their browser tab is closed.

It runs in the worker, next to the simulator. A wicket is only put into a queue here, so a
slow push service can never delay a ball.
"""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from pywebpush import WebPushException, webpush
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cricket.fold import InningsCard
from app.cricket.model import Delivery
from app.models import PushSubscription
from app.push.keys import vapid

log = logging.getLogger("push")

# The demo match never ends. Without these two limits, one tap would mean buzzing all night.
ALERTS_LAST = timedelta(hours=1)
QUIET_TIME = timedelta(seconds=60)  # at most one alert a minute

AT_ONCE = 10
TIMEOUT = 10  # seconds for one request to a push service
STALE_AFTER = 60  # seconds: a phone that was off longer than this doesn't get the old news
GONE = (403, 404, 410)  # the browser unsubscribed, or our key has changed


def wicket_alert(ball: Delivery, card: InningsCard, match_id: str) -> dict[str, Any]:
    wicket = ball.wicket or {}
    out = next(line for line in card.batters if line.name == wicket["playerOut"])
    return {
        "title": f"Wicket! {card.batting_team} {card.runs}/{card.wickets}",
        "body": f"{out.name} is out for {out.runs} ({out.dismissal}), {card.overs} overs.",
        "url": f"/match/{match_id}/",
    }


class WicketAlerts:
    def __init__(
        self,
        match_id: str,
        sessionmaker: async_sessionmaker[AsyncSession],
        secret: str,
        contact: str,
    ) -> None:
        self.match_id, self.sessionmaker = match_id, sessionmaker
        self.secret, self.contact = secret, contact
        self.waiting: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    def wicket(self, ball: Delivery, card: InningsCard) -> None:
        self.waiting.put_nowait(wicket_alert(ball, card, self.match_id))

    async def run(self) -> None:
        while True:
            alert = await self.waiting.get()
            while not self.waiting.empty():
                alert = self.waiting.get_nowait()  # only the latest one is still news
            try:
                await self._send_to_all(alert)
            except Exception:
                log.exception("could not send wicket alerts")

    async def _send_to_all(self, alert: dict[str, Any]) -> None:
        now = datetime.now(UTC)
        async with self.sessionmaker() as session, session.begin():
            await session.execute(
                delete(PushSubscription).where(PushSubscription.created_at < now - ALERTS_LAST)
            )
            fans = list(
                await session.scalars(
                    select(PushSubscription).where(
                        PushSubscription.match_id == self.match_id,
                        or_(
                            PushSubscription.last_sent_at.is_(None),
                            PushSubscription.last_sent_at < now - QUIET_TIME,
                        ),
                    )
                )
            )
            # Noted before sending: after a crash, nobody gets the same alert twice
            await session.execute(
                update(PushSubscription)
                .where(PushSubscription.id.in_([fan.id for fan in fans]))
                .values(last_sent_at=now)
                .execution_options(synchronize_session=False)
            )
            session.expunge_all()
        if not fans:
            return

        limit = asyncio.Semaphore(AT_ONCE)

        async def send(fan: PushSubscription) -> int:
            async with limit:
                return await asyncio.to_thread(self._send, fan, alert)

        results = await asyncio.gather(*map(send, fans))
        gone = [fan.id for fan, status in zip(fans, results, strict=True) if status in GONE]
        if gone:
            async with self.sessionmaker() as session, session.begin():
                await session.execute(delete(PushSubscription).where(PushSubscription.id.in_(gone)))
        sent = sum(200 <= status < 300 for status in results)
        log.info("wicket alert: %d sent, %d gone, %d fans", sent, len(gone), len(fans))

    def _send(self, fan: PushSubscription, alert: dict[str, Any]) -> int:
        """One request to a push service. The library is not async, so this runs in a thread."""
        try:
            response = webpush(
                {"endpoint": fan.endpoint, "keys": {"p256dh": fan.p256dh, "auth": fan.auth}},
                json.dumps(alert),
                vapid_private_key=vapid(self.secret),
                vapid_claims={"sub": self.contact},
                ttl=STALE_AFTER,
                headers={"Urgency": "high"},
                timeout=TIMEOUT,
            )
            return response.status_code
        except WebPushException as error:
            status = error.response.status_code if error.response is not None else 0
            log.warning("a push service answered %s", status)
            return status
        except Exception as error:  # one bad subscription must not stop the others
            log.warning("could not reach a push service: %s", type(error).__name__)
            return 0
