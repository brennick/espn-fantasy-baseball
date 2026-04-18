from __future__ import annotations

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class FantasyModel(BaseModel):
    """Base model.

    ESPN ships new response fields without notice, so we keep `extra='allow'`
    — unknown fields survive via `model_extra`. ESPN JSON keys are camelCase;
    we define fields as snake_case and rely on an alias generator so Python
    callers get idiomatic attributes without a separate mapping layer.
    """

    model_config = ConfigDict(
        extra="allow",
        populate_by_name=True,
        arbitrary_types_allowed=True,
        alias_generator=to_camel,
    )
