"""JobKind lives on its own so both sides of the provider seam can use it.

The provider interface (app.providers.base) and the database tables (app.runs.models)
both need it; keeping it here means providers never import the persistence layer.
"""

from enum import Enum


class JobKind(str, Enum):
    DRAFT = "DRAFT"
    FINAL = "FINAL"
    # The one still image every shot renders from. Priced and charged like a clip.
    ANCHOR = "ANCHOR"
    # A picture of one shot, made from the chosen anchor; the shot's clips start from it.
    STILL = "STILL"
    # A clip bought again after the video was finished, because the user asked for a change.
    REMAKE = "REMAKE"


# These jobs end as an image, not as a clip.
IMAGE_KINDS = (JobKind.ANCHOR, JobKind.STILL)


# Job.shot_id is NOT NULL and can't be relaxed on existing SQLite databases, so the run's
# anchor job (it belongs to the run, not to a shot) carries this marker instead of a shot id.
# It never counts towards any shot's receipt.
ANCHOR_SHOT_ID = "anchor"
