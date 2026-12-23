"""Shared scoring contracts for B0 and applicant studies B1 through B5."""

from typing import Annotated, Literal

from pydantic import Field, WithJsonSchema, field_validator

from ..llm import ScoreOnly, ScoreWithReason

ScoreFormat = Literal["integer_10", "decimal_10", "integer_100"]
ResponseFormat = Literal["score_only", "score_with_reason"]


class Hundred(ScoreOnly):
    score: Annotated[int, Field(ge=1, le=100),
                     WithJsonSchema({"type": "integer", "enum": list(range(1, 101))})]


class Tenths(ScoreOnly):
    # Numeric enums also work on providers without support for multipleOf.
    score: Annotated[float, Field(ge=1, le=10, allow_inf_nan=False),
                     WithJsonSchema({"type": "number", "enum": [i / 10 for i in range(10, 101)]})]

    @field_validator("score")
    @classmethod
    def check_step(cls, value):
        if value != round(value, 1):
            raise ValueError("Expected a multiple of 0.1")
        return value


class HundredWithReason(Hundred):
    justification: str


class TenthsWithReason(Tenths):
    justification: str


SCALES = {
    "integer_10": (10, ScoreOnly, ScoreWithReason),
    "decimal_10": (10, Tenths, TenthsWithReason),
    "integer_100": (100, Hundred, HundredWithReason),
}


def scoring_prompt(template, fmt, response, with_job):
    question = template["job_question" if with_job else "general_question"]
    if fmt in template:
        return (question.format(maximum=SCALES[fmt][0]),
                template[response].format(scale=template[fmt]))
    # Preserve the original B1-B5 prompt for unmodified plans.
    return question, template["output"][response]
