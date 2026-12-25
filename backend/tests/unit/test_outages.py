"""What still works when something is down, and what an unexpected error looks like."""

from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.main import create_app
from app.realtime.viewers import note_polling


async def test_the_ball_feed_does_not_need_redis() -> None:
    class RedisIsDown:
        async def set(self, *args, **options) -> None:
            raise RedisConnectionError("nobody is there")

    await note_polling(RedisIsDown(), "demo")  # used to turn GET /balls into an error


def test_an_unexpected_error_has_our_format_and_tells_no_details() -> None:
    app = create_app()

    @app.get("/api/broken")
    async def broken() -> None:
        raise RuntimeError("the password is ...")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/broken")
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "server_error"
    assert "password" not in response.text
    assert "x-instance-id" in response.headers
