from typing import Any, Literal

from pydantic import Field

from agents.shared.models import AgentModel


class ReportWriterInput(AgentModel):
    """Input for synthesizing all specialist outputs into a final report."""

    player_name: str
    player_tag: str
    rank: str | None = None
    match_analysis: dict[str, Any] | None = None
    economy_analysis: dict[str, Any] | None = None
    role_analysis: dict[str, Any] | None = None


class ReportWriterOutput(AgentModel):
    """Structured comprehensive coaching report ready for persistence."""

    report_id: str
    title: str
    executive_summary: str
    key_strengths: list[str]
    critical_flaws: list[str]
    training_plan: list[str]
    evidence: list[dict[str, Any]]
    grounded_priorities: list[dict[str, Any]] = Field(default_factory=list)


class PriorityProvenance(AgentModel):
    match_id: str
    agent_name: str
    mode: str
    timestamp: int | str
    map_name: str
    provider: str | None = None
    role: str | None = None
    kills: int
    deaths: int
    assists: int


class ExcludedMatch(AgentModel):
    match_id: str | None = None
    reason: str


class ReportSampleMetadata(AgentModel):
    fetched_matches: int
    eligible_matches: int
    analyzed_matches: int
    excluded_matches: list[ExcludedMatch] = Field(default_factory=list)
    modes_included: list[str] = Field(default_factory=list)
    window_start: str | None = None
    window_end: str | None = None
    matches: list[PriorityProvenance] = Field(default_factory=list)
    abstention_reason: str | None = None


class PriorityEvidenceItem(AgentModel):
    id: str
    kind: Literal["observed_fact", "calculated_metric"]
    metric: str
    value: float | None = None
    numerator: int | None = None
    denominator: int | None = None
    benchmark: float | None = None
    provenance: list[PriorityProvenance] = Field(default_factory=list)
    scope: Literal["player_sample", "match", "agent", "role", "round"]


class GroundedPriorityItem(AgentModel):
    id: str
    area: Literal["combat", "economy", "role"]
    conclusion: str
    evidence: list[PriorityEvidenceItem]
    recommendation: str
    exercise: str | None = None
    limitations: list[str] = Field(default_factory=list)
    scope: Literal["player_sample", "match", "agent", "role", "round"]
    heuristic: str | None = None


class V2ReportOutput(AgentModel):
    schema_version: Literal[2] = 2
    report_id: str
    title: str
    executive_summary: str
    key_strengths: list[str] = Field(default_factory=list)
    critical_flaws: list[str] = Field(default_factory=list)
    training_plan: list[str] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    grounded_priorities: list[GroundedPriorityItem] = Field(
        default_factory=list, max_length=2
    )
    sample_matches: int
    sample_metadata: ReportSampleMetadata
    aggregate_metrics: dict[str, Any]
    economy_status: Literal["insufficient_data"] = "insufficient_data"
    role_status: Literal["not_evaluable"] = "not_evaluable"
