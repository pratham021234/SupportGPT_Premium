"""API v1 router registry."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.contact import router as contact_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.customers import router as customers_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.health import router as health_router
from app.api.v1.invitations import router as invitations_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.onboarding import router as onboarding_router
from app.api.v1.platform import router as platform_router
from app.api.v1.rbac import router as rbac_router
from app.api.v1.realtime import router as realtime_router
from app.api.v1.sla import router as sla_router
from app.api.v1.tickets import router as tickets_router
from app.api.v1.widget import router as widget_router

v1_router = APIRouter()
v1_router.include_router(health_router, tags=["Health"])
v1_router.include_router(contact_router, tags=["Contact"])
v1_router.include_router(auth_router, tags=["Authentication"])
v1_router.include_router(rbac_router, tags=["RBAC"])
v1_router.include_router(onboarding_router, tags=["Onboarding"])
v1_router.include_router(invitations_router, tags=["Invitations"])
v1_router.include_router(knowledge_router, tags=["Knowledge & RAG"])
v1_router.include_router(conversations_router, tags=["Conversations & Inbox"])
v1_router.include_router(customers_router, tags=["Customer CRM"])
v1_router.include_router(tickets_router, tags=["Tickets & Lifecycle"])
v1_router.include_router(sla_router, tags=["SLAs, Calendars & Escalations"])
v1_router.include_router(realtime_router, tags=["Real-Time Events"])
v1_router.include_router(dashboard_router, tags=["Dashboard"])
v1_router.include_router(analytics_router, tags=["Enterprise Analytics"])
v1_router.include_router(platform_router, tags=["Platform Administration"])
v1_router.include_router(widget_router, tags=["Support Widget"])
