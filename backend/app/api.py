"""The claims API: create + analyze, list, detail, human review, metrics.

Every endpoint here requires a logged-in staff user (Supabase token). Roles:
    adjuster    own (assigned) claims only; new claims are assigned to them
    supervisor  all claims; can assign; can approve senior-review claims; /metrics
"""

from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import claims as claims_store
from app.api_models import (
    ClaimDetail,
    ClaimStatus,
    ClaimSummary,
    CreateClaimRequest,
    MeOut,
    MetricsOut,
    ReviewRequest,
)
from app.auth import AuthError, CurrentUser, load_user
from app.db import get_db
from app.pipeline import AnalysisServices, analyze_claim, create_claim
from app.telemetry import metrics

# auto_error=False: we return our own 401 with a clear message. It also adds the
# "Authorize" button to /docs, where you can paste a token to try the API.
_bearer = HTTPBearer(auto_error=False)

Db = Annotated[psycopg.Connection, Depends(get_db)]


def current_user(
    request: Request,
    conn: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    verifier = request.app.state.verifier
    if verifier is None:
        raise HTTPException(503, "Auth is not configured (SUPABASE_URL)")
    if credentials is None:
        raise HTTPException(401, "Not logged in", headers={"WWW-Authenticate": "Bearer"})
    try:
        return load_user(conn, verifier.verify(credentials.credentials))
    except AuthError as exc:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        raise HTTPException(exc.status_code, str(exc), headers=headers) from exc


User = Annotated[CurrentUser, Depends(current_user)]


def services(request: Request) -> AnalysisServices:
    return request.app.state.services


Services = Annotated[AnalysisServices, Depends(services)]

router = APIRouter(tags=["claims"])


@router.post("/claims", response_model=ClaimDetail, status_code=201)
def create_and_analyze(body: CreateClaimRequest, user: User, conn: Db, svc: Services):
    """Create a claim and run the full AI analysis. The AI drafts; it never approves.

    Returns 201 even when the analysis ends in needs_manual_review: that's a
    normal outcome, with the reason in `status_reason`.
    """
    if user.is_supervisor:
        assigned_to = body.assigned_to
    elif body.assigned_to not in (None, user.id):
        raise HTTPException(403, "Adjusters can only create claims assigned to themselves")
    else:
        assigned_to = user.id
    try:
        claim_id = create_claim(conn, body.text, body.channel, user, assigned_to)
    except psycopg.errors.ForeignKeyViolation as exc:
        raise HTTPException(422, "assigned_to is not a known staff user") from exc
    analyze_claim(conn, claim_id, svc, actor=user)
    conn.commit()
    return claims_store.get_claim_detail(conn, user, claim_id)


@router.post("/claims/{claim_id}/analyze", response_model=ClaimDetail)
def reanalyze(claim_id: UUID, user: User, conn: Db, svc: Services):
    """(Re)run the analysis, e.g. for a seeded claim or after an AI outage."""
    claim = claims_store.get_visible_claim(conn, user, claim_id)
    if claim["status"] == "approved":
        raise HTTPException(409, "Claim is already approved")
    analyze_claim(conn, claim_id, svc, actor=user)
    conn.commit()
    return claims_store.get_claim_detail(conn, user, claim_id)


@router.get("/claims", response_model=list[ClaimSummary])
def list_claims(
    user: User,
    conn: Db,
    status: ClaimStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    """Claims the user may see, newest first."""
    return claims_store.list_claims(conn, user, status=status, limit=limit)


@router.get("/claims/{claim_id}", response_model=ClaimDetail)
def get_claim(claim_id: UUID, user: User, conn: Db):
    """Everything about one claim: extraction, flags, cited policy wording, audit trail."""
    return claims_store.get_claim_detail(conn, user, claim_id)


@router.post("/claims/{claim_id}/review", response_model=ClaimDetail)
def review(claim_id: UUID, body: ReviewRequest, user: User, conn: Db, svc: Services):
    """The human decision step: correct fields ("edit") or "approve". Audit-logged."""
    claims_store.review_claim(conn, user, claim_id, body, svc)
    conn.commit()
    return claims_store.get_claim_detail(conn, user, claim_id)


@router.get("/me", response_model=MeOut, tags=["meta"])
def me(user: User) -> MeOut:
    """Who is logged in, and their role (the frontend uses it to show/hide supervisor pages)."""
    return MeOut(id=user.id, role=user.role, email=user.email)


@router.get("/metrics", response_model=MetricsOut, tags=["meta"])
def get_metrics(user: User, conn: Db) -> dict:
    """Latency, cost per claim, manual-review rate. Supervisors only."""
    if not user.is_supervisor:
        raise HTTPException(403, "Supervisors only")
    return metrics(conn)
