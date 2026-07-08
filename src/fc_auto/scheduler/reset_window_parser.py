from __future__ import annotations

import re

from fc_auto.domain.errors import ResetExpressionError
from fc_auto.domain.value_objects import ResetExpression
from fc_auto.scheduler.reset_expression import hour_type_from_code

RESET_EXPRESSION_RE = re.compile(r"^(?P<code>[LC])-(?P<minute>[0-5][0-9])$")


class ResetWindowParser:
    def parse(self, raw: str) -> ResetExpression:
        match = RESET_EXPRESSION_RE.match(raw)
        if not match:
            raise ResetExpressionError("Invalid reset expression. Use format L-40 or C-15.")
        return ResetExpression(
            hour_type=hour_type_from_code(match.group("code")),
            minute=int(match.group("minute")),
            raw=raw,
        )
