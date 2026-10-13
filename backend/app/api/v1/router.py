from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.api.v1 import assessments, assets, auth, dashboard, evidence, findings, graph, notes, relationships, reports

api_router = APIRouter()
api_router.include_router(auth.router)

protected = APIRouter(dependencies=[Depends(get_current_user)])
for module in (assessments, assets, findings, evidence, notes, relationships, graph, reports, dashboard):
    protected.include_router(module.router)
api_router.include_router(protected)
