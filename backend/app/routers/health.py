from fastapi import APIRouter

router = APIRouter()


# Endpoint GET /health/ - simple ping de disponibilité de l'API (utilisé pour le
# monitoring/health check, ne dépend d'aucun autre service).
@router.get("/", summary="Vérifie que l'API est en ligne")
def health_check() -> dict:
    return {"status": "ok"}
