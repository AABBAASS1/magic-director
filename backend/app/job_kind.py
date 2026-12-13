"""JobKind lives on its own so both sides of the provider seam can use it.

The provider interface (app.providers.base) and the database tables (app.runs.models)
both need it; keeping it here means providers never import the persistence layer.
"""

from enum import Enum


class JobKind(str, Enum):
    DRAFT = "DRAFT"
    FINAL = "FINAL"
