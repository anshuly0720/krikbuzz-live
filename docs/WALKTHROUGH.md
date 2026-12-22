# Walkthrough notes

Answers to the three walkthrough questions, filled in as the features are built.

## 1. How does a reconnecting fan get missed balls?
**Short answer:** every ball has a number. The fan's browser remembers the last number it has, and after a reconnect it asks for everything after it. The server first sends the missed balls from the database, in order, and then switches to live balls.

**The hard part** is the moment between "missed" and "live": a ball can be bowled while the server is still reading the database. We solve that with the order of the steps:
1. The worker saves a ball in Postgres before it publishes it to Redis.
2. The API puts the fan in the live queue before it reads the missed balls.

So a ball from that moment can arrive twice, but never zero times. The second copy has a number we already sent, so we drop it.

**Where it is in the code:** `realtime/connection.py` (`serve` and `_send`), `realtime/hub.py` (`Cursor`, `receive`), `web/lib/connection.ts`.

**How we know it works:** a unit test plays 200 random timings with a third of the Redis messages lost. A contract test reconnects to the live site. In the load test, 10 of 50 fans drop out and come back, and no ball was missing.

**Likely follow-up questions**
- *What if Redis loses a message?* The API sees a hole in the numbers and reads the missing balls from Postgres before it sends anything newer.
- *Does the fan have to come back to the same instance?* No. The replay comes from Postgres, which both instances share.
- *What if the fan was away for an hour?* Then that match is over and deleted. They get all balls of the current match.
- *Why not Redis Streams?* They would keep messages, so Redis could do the replay. We already store every ball in Postgres, so pub/sub was simpler. With far more fans, Streams would take that load off the database.

## 2. How do we stop the AI from inventing stats?
_Day 4._

## 3. What breaks first at 100,000 fans?
_Day 5, backed by load-test numbers._
