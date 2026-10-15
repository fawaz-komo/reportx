from fastapi import APIRouter, Depends

from app.api.deps import demo_read_only_guard, get_current_user
from app.api.v1 import assessments, assets, auth, dashboard, evidence, findings, graph, imports, meta, notes, oauth, relationships, reports

api_router = APIRouter(dependencies=[Depends(demo_read_only_guard)])
api_router.include_router(meta.router)
api_router.include_router(auth.router)
api_router.include_router(oauth.router)

protected = APIRouter(dependencies=[Depends(get_current_user)])
for module in (assessments, assets, findings, evidence, notes, relationships, graph, reports, dashboard, imports):
    protected.include_router(module.router)
api_router.include_router(protected)
