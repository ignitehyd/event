from typing import Optional
from fastapi import APIRouter, Depends, Query

from app.middleware.auth import require_roles
from app.schemas.support import CreateSupportRequest, UpdateSupportStatusRequest
from app.services.support_service import create_support_request, list_support_requests, update_support_request

router = APIRouter(tags=["Support"])


@router.post("/support")
def submit_support_request(req: CreateSupportRequest):
    return create_support_request(req)


@router.get("/admin/support")
def admin_list_support(
    status: Optional[str] = Query(default=None),
    staff: dict = Depends(require_roles("ADMIN")),
):
    return {"requests": list_support_requests(status_filter=status)}


@router.patch("/admin/support/{request_id}")
def admin_update_support(
    request_id: str,
    req: UpdateSupportStatusRequest,
    staff: dict = Depends(require_roles("ADMIN")),
):
    return update_support_request(request_id, req, actor_id=staff["id"])
