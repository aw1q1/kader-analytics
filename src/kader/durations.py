"""Parse YouTube ISO 8601 durations such as PT1H2M3S or P1DT2H."""
from __future__ import annotations

import re

_PATTERN = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def iso_duration_seconds(value: str | None) -> int | None:
    if not value:
        return None
    m = _PATTERN.match(value)
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s
