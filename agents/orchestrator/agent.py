from typing import Any

from agents.match_analyst.agent import MatchAnalystAgent
from agents.match_analyst.schema import MatchAnalystInput
from agents.report_writer.agent import ReportWriterAgent
from agents.report_writer.schema import ReportWriterInput
from agents.shared.base_agent import BaseAgent
from agents.shared.context import AgentContext
from agents.shared.registry import AgentRegistry

from .schema import OrchestratorInput, OrchestratorOutput
from .selection import select_matches


class OrchestratorAgent(BaseAgent[OrchestratorInput, OrchestratorOutput]):
    """Main orchestrator agent that delegates tasks to specialized agents."""

    def __init__(self) -> None:
        super().__init__(name="AI Orchestrator")

    async def run(
        self, data: OrchestratorInput, context: AgentContext
    ) -> OrchestratorOutput:
        available_agents = AgentRegistry.list()
        requested = [name for name in available_agents if name != "orchestrator"]

        if data.game_name or data.matches:
            if not data.game_name or not data.tag_line:
                return OrchestratorOutput(
                    requested_agents=[],
                    reasoning="Player identity is incomplete; no report was generated.",
                    report=None,
                )
            selected, sample = select_matches(data.matches)
            observations: list[dict[str, Any]] = []
            analyst = MatchAnalystAgent()
            player_id = f"{data.game_name}#{data.tag_line}"
            for match, provenance in zip(selected, sample.matches, strict=True):
                result = await analyst.run(
                    MatchAnalystInput(
                        match_id=provenance.match_id,
                        player_id=player_id,
                        match_data=match,
                    ),
                    context,
                )
                kills = result.metrics["kills"]
                deaths = result.metrics["deaths"]
                observations.append(
                    {
                        "id": f"match.{provenance.match_id}.kd",
                        "kind": "calculated_metric",
                        "metric": "kd_ratio",
                        "value": round(kills / deaths, 2) if deaths else None,
                        "numerator": kills,
                        "denominator": deaths,
                        "provenance": [provenance.model_dump()],
                        "scope": "match",
                    }
                )
            final_report = await ReportWriterAgent().run_v2(
                ReportWriterInput(
                    player_name=data.game_name,
                    player_tag=data.tag_line,
                    rank=data.rank,
                ),
                sample,
                observations,
            )

            return OrchestratorOutput(
                requested_agents=["match_analyst", "report_writer"],
                reasoning=(
                    f"Analyzed {sample.analyzed_matches} eligible match summaries "
                    "with recorded player-level provenance."
                ),
                report=final_report.model_dump(),
            )

        return OrchestratorOutput(
            requested_agents=requested,
            reasoning=f"Orchestrator initialized. Found agents: {', '.join(requested)}",
        )


if "orchestrator" not in AgentRegistry.list():
    AgentRegistry.register("orchestrator", OrchestratorAgent)
