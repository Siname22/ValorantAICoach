import uuid
from typing import Any

from backend.app.domain.coaching_metrics import is_low_kd

from agents.shared.base_agent import BaseAgent
from agents.shared.context import AgentContext
from agents.shared.registry import AgentRegistry

from .schema import (
    GroundedPriorityItem,
    PriorityEvidenceItem,
    ReportSampleMetadata,
    ReportWriterInput,
    ReportWriterOutput,
    V2ReportOutput,
)


class ReportWriterAgent(BaseAgent[ReportWriterInput, ReportWriterOutput]):
    """Synthesizes specialist analyses into an executive coaching report.

    Consolidates quantitative combat, economy discipline, and role execution
    into an actionable training plan with evidence grounding.
    """

    def __init__(self) -> None:
        super().__init__(name="Report Writer")

    async def run_v2(
        self,
        data: ReportWriterInput,
        sample: ReportSampleMetadata,
        match_observations: list[dict[str, Any]],
    ) -> V2ReportOutput:
        """Synthesize only claims supported by the selected player sample."""
        kills = sum(match.kills for match in sample.matches)
        deaths = sum(match.deaths for match in sample.matches)
        assists = sum(match.assists for match in sample.matches)
        kd = round(kills / deaths, 2) if deaths else None
        aggregate = {
            "kills": kills,
            "deaths": deaths,
            "assists": assists,
            "kd_ratio": kd,
        }
        evidence = list(match_observations)
        if sample.matches:
            evidence.insert(
                0,
                PriorityEvidenceItem(
                    id="sample.aggregate_kd",
                    kind="calculated_metric",
                    metric="kd_ratio",
                    value=kd,
                    numerator=kills,
                    denominator=deaths,
                    provenance=sample.matches,
                    scope="player_sample",
                ).model_dump(),
            )
        else:
            evidence.append(
                {
                    "status": "insufficient_data",
                    "reason": sample.abstention_reason,
                }
            )
        evidence.append(
            {
                "status": "insufficient_data",
                "area": "economy",
                "reason": "round_data_unavailable",
            }
        )
        priorities: list[GroundedPriorityItem] = []
        below_threshold = is_low_kd(kills, deaths)
        precise_note = (
            f" ({kills}/{deaths} = {kills / deaths:.4f} sin redondear)"
            if below_threshold and kd is not None and kd >= 0.9
            else ""
        )
        if below_threshold:
            priorities.append(
                GroundedPriorityItem(
                    id="combat.low_kd",
                    area="combat",
                    conclusion=(
                        f"K/D agregado {kd:.2f}{precise_note} "
                        f"en {sample.analyzed_matches} partidas seleccionadas."
                    ),
                    evidence=[
                        PriorityEvidenceItem(
                            id="combat.aggregate_kd",
                            kind="calculated_metric",
                            metric="kd_ratio",
                            value=kd,
                            numerator=kills,
                            denominator=deaths,
                            benchmark=0.9,
                            provenance=sample.matches,
                            scope="player_sample",
                        )
                    ],
                    recommendation=(
                        "Orientación general: revisa las partidas seleccionadas para "
                        "identificar situaciones concretas antes de cambiar tu juego."
                    ),
                    exercise=(
                        "Anota en una revisión de partidas las bajas y muertes y el "
                        "contexto de cada enfrentamiento."
                    ),
                    limitations=[
                        "El marcador no demuestra puntería, posicionamiento, "
                        "tradeos ni uso de habilidades.",
                        "El umbral K/D 0,90 es una heurística, "
                        "no un diagnóstico universal.",
                    ],
                    scope="player_sample",
                    heuristic="kd_below_0.90",
                )
            )
        if sample.matches and not priorities:
            sample = sample.model_copy(
                update={
                    "abstention_reason": (
                        "aggregate_kd_undefined"
                        if kd is None
                        else "no_priority_threshold_met"
                    )
                }
            )
        if not sample.matches:
            summary = (
                "No hay partidas disponibles para analizar."
                if sample.fetched_matches == 0
                else (
                    "No hay partidas elegibles para emitir "
                    "conclusiones personalizadas."
                )
            )
        elif kd is None:
            summary = (
                f"Se analizaron {sample.analyzed_matches} partidas. "
                "El K/D agregado es indefinido porque no se registraron muertes."
            )
        else:
            summary = (
                f"Se analizaron {sample.analyzed_matches} partidas "
                f"con K/D agregado {kd}{precise_note} "
                f"({kills} bajas y {deaths} muertes). "
                "No hay telemetría de rondas para evaluar la economía."
            )
        return V2ReportOutput(
            report_id=str(uuid.uuid4()),
            title=f"Informe de rendimiento: {data.player_name}#{data.player_tag}",
            executive_summary=summary,
            critical_flaws=[item.conclusion for item in priorities],
            training_plan=[item.exercise for item in priorities if item.exercise],
            evidence=evidence,
            grounded_priorities=priorities,
            sample_matches=sample.analyzed_matches,
            sample_metadata=sample,
            aggregate_metrics=aggregate,
        )

    async def run(
        self, data: ReportWriterInput, context: AgentContext
    ) -> ReportWriterOutput:
        player_name = data.player_name
        player_tag = data.player_tag
        rank = data.rank or "Unranked"

        match_an = data.match_analysis or {}
        econ_an = data.economy_analysis or {}
        role_an = data.role_analysis or {}

        report_id = str(uuid.uuid4())
        title = f"Informe de Rendimiento Táctico: {player_name}#{player_tag} ({rank})"

        match_metrics = match_an.get("metrics") or {}
        kd: float | None = None
        if "kd_ratio" in match_metrics and match_metrics["kd_ratio"] is not None:
            kd = float(match_metrics["kd_ratio"])
        elif "kd_ratio" in match_an and match_an["kd_ratio"] is not None:
            kd = float(match_an["kd_ratio"])
        else:
            for ev in match_an.get("evidence", []):
                if ev.get("metric") == "kd_ratio" and ev.get("value") is not None:
                    kd = float(ev["value"])
                    break

        econ_raw = econ_an.get("economy_rating")
        econ_rating = float(econ_raw) if econ_raw is not None else None

        role_name = role_an.get("role", "Flex")
        role_raw = role_an.get("role_score")
        role_score = float(role_raw) if role_raw is not None else None

        # Executive summary
        if kd is not None:
            kd_phrase = f"un ratio K/D de {kd}"
        else:
            kd_phrase = "rendimiento táctico sin ratio K/D registrado"

        econ_phrase = (
            f"una valoración económica de {econ_rating}/100"
            if econ_rating is not None
            else "sin datos económicos suficientes"
        )
        role_phrase = (
            f"una efectividad en su rol de {role_name} de {role_score}/100"
            if role_score is not None
            else f"desempeño de rol ({role_name}) sin métricas detalladas"
        )

        summary = (
            f"Análisis de rendimiento para {player_name}#{player_tag} en rango {rank}. "
            f"El jugador muestra {kd_phrase}, con {econ_phrase} y {role_phrase}."
        )

        strengths: list[str] = []
        if kd is not None and kd >= 1.0:
            strengths.append(f"Solvencia en duelos individuales con K/D de {kd}.")
        else:
            assists_val = match_metrics.get("assists")
            if assists_val is None:
                for ev in match_an.get("evidence", []):
                    if ev.get("metric") == "assists" and ev.get("value") is not None:
                        assists_val = ev["value"]
                        break
            if assists_val is not None and int(assists_val) >= 3:
                strengths.append(
                    "Capacidad para generar asistencias y apoyo al equipo "
                    f"({assists_val} asistencias)."
                )

        if econ_rating is not None:
            if econ_rating >= 70.0:
                strengths.append("Buena disciplina en rondas de compra completa y eco.")
            elif econ_rating >= 50.0:
                strengths.append("Conciencia del valor de la utilidad en rondas clave.")

        if role_score is not None and role_score >= 70.0:
            strengths.append(
                f"Alineación efectiva con las funciones del rol de {role_name}."
            )

        if not strengths:
            strengths.append(
                "Sin fortalezas estadísticas destacadas en la muestra analizada; "
                "se recomienda consolidar fundamentos."
            )

        # Consolidate evidence
        evidence: list[dict[str, Any]] = []
        if "evidence" in match_an and isinstance(match_an["evidence"], list):
            evidence.extend(match_an["evidence"])
        if "evidence" in econ_an and isinstance(econ_an["evidence"], list):
            evidence.extend(econ_an["evidence"])
        if "evidence" in role_an and isinstance(role_an["evidence"], list):
            evidence.extend(role_an["evidence"])

        # Only expose priorities with an explicit source observation. Broad
        # agent-area similarity cannot establish that a metric proves a flaw.
        grounded_priorities: list[dict[str, Any]] = []
        combat_evidence = next(
            (
                ev
                for ev in match_an.get("evidence", [])
                if isinstance(ev, dict)
                and ev.get("metric") == "kd_ratio"
                and isinstance(ev.get("value"), (int, float))
                and 0 <= ev["value"] < 0.9
            ),
            None,
        )
        if combat_evidence is not None:
            grounded_priorities.append(
                {
                    "area": "combat",
                    "conclusion": (
                        f"Balance de bajas y muertes: K/D {combat_evidence['value']} "
                        "en la partida analizada."
                    ),
                    "evidence": [combat_evidence],
                    "exercise": match_an.get("drill"),
                }
            )
        force_risk = next(
            (
                ev
                for ev in econ_an.get("evidence", [])
                if isinstance(ev, dict)
                and ev.get("type") == "force_buy_risk"
                and isinstance(ev.get("remaining"), (int, float))
                and 0 <= ev["remaining"] < 500
            ),
            None,
        )
        if force_risk is not None:
            grounded_priorities.append(
                {
                    "area": "economy",
                    "conclusion": (
                        "Compra forzada con menos de 500 créditos restantes registrada."
                    ),
                    "evidence": [force_risk],
                    "exercise": econ_an.get("drill"),
                }
            )

        flaws = [item["conclusion"] for item in grounded_priorities]
        training_plan = [
            item["exercise"] for item in grounded_priorities if item.get("exercise")
        ]
        if flaws:
            summary += " Prioridades respaldadas: " + " ".join(flaws)

        return ReportWriterOutput(
            report_id=report_id,
            title=title,
            executive_summary=summary,
            key_strengths=strengths,
            critical_flaws=flaws,
            training_plan=training_plan,
            evidence=evidence,
            grounded_priorities=grounded_priorities,
        )


if "report_writer" not in AgentRegistry.list():
    AgentRegistry.register("report_writer", ReportWriterAgent)
