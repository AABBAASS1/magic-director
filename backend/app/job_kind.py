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


# Job.shot_id is required, and the anchor belongs to the run, not to a shot. Anchor jobs
# carry this marker instead, so they never count towards any shot's receipt.
ANCHOR_SHOT_ID = "anchor"
