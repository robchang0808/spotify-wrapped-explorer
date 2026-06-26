"""Music in Motion category — how your taste evolves over your past year.

Gated to a one-year window — Past 12 months or a specific calendar year (see
categories.py allowed_windows). The listening_anniversary slide deliberately
ignores the window (all-time milestone).
"""
from . import year_in_motion          # noqa: F401
from . import busiest_quietest_month  # noqa: F401
from . import top_artist_monthly      # noqa: F401
from . import your_eras               # noqa: F401
from . import artists_stuck_faded     # noqa: F401
from . import seasonal_soundtrack     # noqa: F401
from . import listening_anniversary   # noqa: F401
