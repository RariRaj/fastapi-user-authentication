from math import ceil
from threading import Lock
from time import monotonic


class LoginLimiter:

    def __init__(self):

        # Maximum login attempts
        self.limit = 5

        # Sliding window duration in seconds
        self.window = 60

        # Store timestamps for each client IP
        self.attempts: dict[str, list[float]] = {}

        # Protect shared data
        self.lock = Lock()

    def check(self, ip: str) -> int:

        with self.lock:

            # Current monotonic timestamp
            now = monotonic()

            # Oldest timestamp allowed
            cutoff = now - self.window

            # Remove completely expired IP records
            for address, times in list(
                self.attempts.items()
            ):

                if times[-1] <= cutoff:
                    del self.attempts[address]

            # Keep only recent login attempts
            recent = [
                timestamp
                for timestamp in self.attempts.get(ip, [])
                if timestamp > cutoff
            ]

            # Check whether the limit is reached
            if len(recent) >= self.limit:

                retry_after = ceil(
                    recent[0] + self.window - now
                )

                return retry_after

            # Record the allowed request
            recent.append(now)

            self.attempts[ip] = recent

            return 0

