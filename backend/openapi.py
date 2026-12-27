"""OpenAPI 3.0 specification generator for mobile and external client integration."""

from __future__ import annotations

from typing import Any


def build_openapi_spec() -> dict[str, Any]:
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Rasa Corporate Credit Platform API",
            "version": "1.0.0",
            "description": "REST API for web portals and mobile applications (supports HttpOnly session cookie + CSRF or Bearer token auth).",
        },
        "servers": [{"url": "/api/v1"}],
        "components": {
            "securitySchemes": {
                "BearerAuth": {"type": "http", "scheme": "bearer"},
                "CookieAuth": {"type": "apiKey", "in": "cookie", "name": "rasa_sid"},
                "HmacSignature": {"type": "apiKey", "in": "header", "name": "X-Signature"},
            }
        },
        "paths": {
            "/health": {"get": {"tags": ["System"], "summary": "Service health check"}},
            "/public/overview": {"get": {"tags": ["Public"], "summary": "Public providers and summary counts"}},
            "/public/today": {"get": {"tags": ["Public"], "summary": "Live Jalali/Gregorian date, live clock, nearest event, and daily hadith"}},
            "/public/org-units": {"get": {"tags": ["Public"], "summary": "Active organizational chart units for synced dropdowns"}},
            "/auth/employee/register": {"post": {"tags": ["Auth"], "summary": "Submit employee membership request (rate-limited)"}},
            "/auth/employee/request-otp": {"post": {"tags": ["Auth"], "summary": "Request 6-digit OTP challenge"}},
            "/auth/employee/verify-otp": {"post": {"tags": ["Auth"], "summary": "Verify OTP and issue session + bearer token"}},
            "/auth/employee/token-login": {"post": {"tags": ["Mobile Auth"], "summary": "Verify OTP and return mobile Bearer token"}},
            "/auth/admin/login": {"post": {"tags": ["Auth"], "summary": "Admin password + TOTP MFA login"}},
            "/auth/admin/forgot-password": {"post": {"tags": ["Auth"], "summary": "Request password reset token (non-enumerating)"}},
            "/auth/admin/reset-password": {"post": {"tags": ["Auth"], "summary": "Reset password and revoke prior sessions"}},
            "/auth/logout": {"post": {"tags": ["Auth"], "summary": "Revoke current session"}},
            "/auth/me": {"get": {"tags": ["Auth"], "summary": "Get authenticated principal and permissions"}},
            "/employee/overview": {"get": {"tags": ["Employee"], "summary": "Credit limits, debt, upcoming installments, shares, transactions"}},
            "/employee/purchase/initiate": {"post": {"tags": ["Employee"], "summary": "Reserve credit and issue provider ticket/barcode"}},
            "/employee/purchase/verify": {"post": {"tags": ["Employee"], "summary": "Verify purchase and capture ledger entry"}},
            "/employee/purchase/deliver": {"post": {"tags": ["Employee"], "summary": "Confirm delivery (DigiPay settlement requirement)"}},
            "/employee/purchase/refund": {"post": {"tags": ["Employee"], "summary": "Reverse/refund or release reservation"}},
            "/employee/aliases/{provider_id}/rotate": {"post": {"tags": ["Employee"], "summary": "Revoke and regenerate provider alias"}},
            "/employee/tickets": {
                "get": {"tags": ["Employee Tickets"], "summary": "List own support ticket history and replies"},
                "post": {"tags": ["Employee Tickets"], "summary": "Create new support ticket"},
            },
            "/employee/tickets/{ticket_id}/reply": {"post": {"tags": ["Employee Tickets"], "summary": "Reply on own ticket"}},
            "/employee/disputes": {"post": {"tags": ["Employee"], "summary": "Submit reconciliation dispute"}},
            "/employee/sessions": {"get": {"tags": ["Employee"], "summary": "List active sessions"}},
            "/employee/sessions/{session_id}/revoke": {"post": {"tags": ["Employee"], "summary": "Revoke specific session"}},
            "/notifications": {"get": {"tags": ["Notifications"], "summary": "List visible notifications and unread count"}},
            "/notifications/{id}/read": {"post": {"tags": ["Notifications"], "summary": "Mark notification as read"}},
            "/notifications/read-all": {"post": {"tags": ["Notifications"], "summary": "Mark all notifications as read"}},
            "/support/public-config": {"get": {"tags": ["Support"], "summary": "Widget settings and quick public FAQs"}},
            "/support/chat": {"post": {"tags": ["Support"], "summary": "Public knowledge base responder"}},
            "/support/tickets": {"post": {"tags": ["Support"], "summary": "Escalate conversation to human support"}},
            "/provider/credit/inquiry": {"post": {"tags": ["Provider S2S"], "summary": "HMAC-signed zero-PII credit inquiry"}},
            "/webhooks/{provider_id}": {"post": {"tags": ["Provider S2S"], "summary": "HMAC-signed provider event webhook"}},
            "/admin/dashboard": {"get": {"tags": ["Admin"], "summary": "Dashboard totals, charts, and metrics"}},
            "/admin/employees": {"get": {"tags": ["Admin"], "summary": "List employees"}, "post": {"tags": ["Admin"], "summary": "Create employee"}},
            "/admin/employees/{id}": {"put": {"tags": ["Admin"], "summary": "Edit employee"}, "delete": {"tags": ["Admin"], "summary": "Archive employee"}},
            "/admin/employees/{id}/allocations": {"put": {"tags": ["Admin"], "summary": "Update per-provider credit allocations"}},
            "/admin/policies": {"get": {"tags": ["Admin"], "summary": "List policies"}, "post": {"tags": ["Admin"], "summary": "Create policy"}},
            "/admin/ledger": {"get": {"tags": ["Admin"], "summary": "Read append-only central credit ledger"}},
            "/admin/providers": {"get": {"tags": ["Admin"], "summary": "List provider adapters"}, "post": {"tags": ["Admin"], "summary": "Add provider adapter"}},
            "/admin/reconciliations": {"get": {"tags": ["Admin"], "summary": "List discrepancies"}, "post": {"tags": ["Admin"], "summary": "Create manual case"}},
            "/admin/payroll": {"get": {"tags": ["Admin"], "summary": "Pending payroll deductions and settled batches"}},
            "/admin/financial-appendix": {"get": {"tags": ["Admin"], "summary": "Budget estimation items"}},
            "/admin/reports/{report_key}": {"get": {"tags": ["Admin Reports"], "summary": "Generate JSON or CSV report"}},
            "/admin/sms/settings": {"get": {"tags": ["Admin SMS"], "summary": "Get Kavenegar/Melipayamak settings"}, "put": {"tags": ["Admin SMS"], "summary": "Save settings"}},
            "/admin/sms/test": {"post": {"tags": ["Admin SMS"], "summary": "Test dispatch SMS"}},
            "/admin/reminders": {"get": {"tags": ["Admin SMS"], "summary": "List reminder rules"}, "post": {"tags": ["Admin SMS"], "summary": "Create rule"}},
            "/admin/email/settings": {"get": {"tags": ["Admin Email"], "summary": "SMTP settings, templates, campaigns"}},
            "/admin/support/overview": {"get": {"tags": ["Admin Support"], "summary": "Tickets, FAQs, and settings"}},
            "/admin/org-chart": {"get": {"tags": ["Admin Org Chart"], "summary": "Dynamic org tree with direct and rolled-up employee counts"}},
            "/admin/org-units": {"post": {"tags": ["Admin Org Chart"], "summary": "Create organizational unit"}},
            "/admin/org-units/{id}": {
                "put": {"tags": ["Admin Org Chart"], "summary": "Edit unit and sync department name site-wide"},
                "delete": {"tags": ["Admin Org Chart"], "summary": "Delete empty leaf unit"},
            },
            "/admin/calendar": {"get": {"tags": ["Admin Calendar"], "summary": "List Jalali events and hadith bank"}},
            "/admin/calendar/events": {"post": {"tags": ["Admin Calendar"], "summary": "Create calendar event"}},
            "/admin/calendar/hadiths": {"post": {"tags": ["Admin Calendar"], "summary": "Create hadith entry"}},
            "/admin/roles": {"get": {"tags": ["Admin RBAC"], "summary": "List dynamic roles, permissions, and admin users"}},
            "/admin/audit": {"get": {"tags": ["Admin Security"], "summary": "Read append-only audit log"}},
            "/admin/audit/verify": {"get": {"tags": ["Admin Security"], "summary": "Verify SHA-256 audit hash chain"}},
        },
    }
