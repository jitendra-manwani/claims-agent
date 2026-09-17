import logging
import time
import uuid


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("claims-agent")


def create_request_id():
    return str(uuid.uuid4())


class RequestTimer:
    def __init__(self):
        self.start_time = time.time()

    def elapsed_seconds(self):
        return round(
            time.time() - self.start_time,
            3
        )