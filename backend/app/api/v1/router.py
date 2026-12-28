"""Aggregated API router (mounted at both /api/v1 and /api for compatibility)."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai,
    audit,
    auth,
    cases,
    connectors,
    conversations,
    evidence,
    health,
    intelligence,
    reports,
    roles,
    system,
    users,
    websites,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(roles.roles_router)
api_v1_router.include_router(roles.permissions_router)
api_v1_router.include_router(audit.router)
api_v1_router.include_router(cases.router)
api_v1_router.include_router(conversations.router)
api_v1_router.include_router(evidence.router)
api_v1_router.include_router(ai.router)
api_v1_router.include_router(intelligence.router)
api_v1_router.include_router(connectors.router)
api_v1_router.include_router(websites.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(system.router)
