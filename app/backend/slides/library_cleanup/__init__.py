"""Library Cleanup category — tidy up saved songs and playlists.

Add a slide: drop a module here with category="library_cleanup" and import it below.
"""
from . import favorites             # noqa: F401
from . import forgotten_favorites   # noqa: F401
from . import liked_but_skip        # noqa: F401
from . import gathering_dust        # noqa: F401
from . import should_be_liked       # noqa: F401
from . import artists_barely_saved  # noqa: F401
from . import playlist_perfection   # noqa: F401
