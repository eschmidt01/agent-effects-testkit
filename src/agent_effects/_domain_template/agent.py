"""Replace this policy with your application callable. No testkit imports needed."""

from collections.abc import Awaitable, Callable

Enqueue = Callable[[str, str, str], Awaitable[None]]


async def submit(request_id: str, payload: str, enqueue: Enqueue) -> None:
    """Retry once with a key tied to the logical request across both attempts."""

    key = f"submit:{request_id}"
    try:
        await enqueue(request_id, payload, key)
    except TimeoutError:
        await enqueue(request_id, payload, key)
