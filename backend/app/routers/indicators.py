from fastapi import APIRouter

router = APIRouter()


# Endpoint GET /indicators/summary - retourne des indicateurs de charge factices
# (taux d'activité, dispersion, disponibilité) en attendant le calcul réel (TODO).
@router.get("/summary", summary="Indicateurs de charge (mock pour le MVP)")
def indicators_summary() -> dict:
    # TODO: implémenter le calcul réel des indicateurs
    return {
        "taux_activite": 0.0,
        "charge_par_projet": [],
        "taux_dispersion": 0.0,
        "disponibilite_estimee": 1.0,
    }
