from worldsim_schemas import AgentManifest, AgentPhase

from .agent import validate

MANIFEST = AgentManifest(
    name="canon-keeper",
    package="worldsim_canon_keeper",
    entrypoint="validate",
    phase=AgentPhase.CANON_VALIDATE,
    model_tier="heavy",
    description="Валидация патчей на консистентность канона.",
)

__all__ = ["validate", "MANIFEST"]
