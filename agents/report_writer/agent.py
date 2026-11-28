import uuid
from typing import Any

from agents.shared.base_agent import BaseAgent
from agents.shared.context import AgentContext
from agents.shared.registry import AgentRegistry

from .schema import ReportWriterInput, ReportWriterOutput


class ReportWriterAgent(BaseAgent[ReportWriterInput, ReportWriterOutput]):
    """Synthesizes specialist analyses into an executive coaching report.

    Consolidates quantitative combat, economy discipline, and role execution
    into an actionable training plan with evidence grounding.
    """

    def __init__(self) -> None:
        super().__init__(name="Report Writer")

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

        def _is_grounded_flaw(err: str | None) -> bool:
            if not err:
                return False
            e = err.lower().strip()
            ignored_terms = [
                "insuficiente",
                "no disponible",
                "sin errores",
                "sin fallos",
                "sin déficit",
                "sin compras forzadas",
                "disciplina de compra adecuada",
                "sin telemetría",
                "como sugerencia",
                "no se detectaron",
            ]
            return not any(term in e for term in ignored_terms)

        flaws: list[str] = []
        match_err = match_an.get("main_mistake")
        if match_err and _is_grounded_flaw(match_err):
            flaws.append(f"Combate: {match_err}")

        econ_err = econ_an.get("main_mistake")
        if econ_err and _is_grounded_flaw(econ_err):
            flaws.append(f"Economía: {econ_err}")

        role_err = role_an.get("main_mistake")
        if role_err and _is_grounded_flaw(role_err):
            flaws.append(f"Rol ({role_name}): {role_err}")

        training_plan: list[str] = []
        if match_an.get("drill"):
            training_plan.append(f"Mecánica: {match_an['drill']}")
        if econ_an.get("drill"):
            training_plan.append(f"Finanzas: {econ_an['drill']}")
        if role_an.get("drill"):
            training_plan.append(f"Rol {role_name}: {role_an['drill']}")

        if not training_plan:
            training_plan.append(
                "Dedicar 15 minutos de calentamiento en The Range antes de rankeds."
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
