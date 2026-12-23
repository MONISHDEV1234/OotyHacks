"""The trained models behind the dashboard: batch export and the live functions of backend/backendDocs/03."""

from ooty_models_stub import Detection, ModelError, ObservationResult, Perturbation, Probe, StageEvent


def __getattr__(name: str):  # the networks' libraries are only loaded when the models are used
    if name == "Models":
        from ooty_models.live import Models

        return Models
    raise AttributeError(name)


__all__ = ["Detection", "ModelError", "Models", "ObservationResult", "Perturbation", "Probe", "StageEvent"]
