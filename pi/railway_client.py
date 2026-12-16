"""Poll the Railway queue and hand received animations to the playback server."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_PATTERN_URL = "https://api.chrimbus.rosygraph.com/pattern"
POLL_INTERVAL_SECONDS = 5
REQUEST_TIMEOUT_SECONDS = 15


def poll_forever(api_key, should_poll, receive_animation, queue_empty, shutdown_event):
    """Poll while playback is idle, passing each received animation to a callback."""
    pattern_url = os.environ.get("CHRIMBUS_RAILWAY_PATTERN_URL", DEFAULT_PATTERN_URL)

    while not shutdown_event.is_set():
        if should_poll():
            request = Request(
                pattern_url,
                headers={"Authorization": f"Bearer {api_key}"},
            )
            try:
                with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                    if response.status == 200:
                        animation = json.loads(response.read())
                        receive_animation(animation)
                    elif response.status == 204:
                        queue_empty()
            except HTTPError as error:
                if error.code != 204:
                    print(f"Railway pattern poll failed with HTTP {error.code}", flush=True)
                queue_empty()
            except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as error:
                print(f"Railway pattern poll failed: {error}", flush=True)
                queue_empty()

        shutdown_event.wait(POLL_INTERVAL_SECONDS)
