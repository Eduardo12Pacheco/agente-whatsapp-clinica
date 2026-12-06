"""Role matrix over every API route: 403 only where D24 forbids the role (D24)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration

_ALL = ("recepcion", "clinician", "admin")
_ADMIN = ("admin",)
_CLINICIAN = ("clinician",)


@dataclass(frozen=True)
class RouteCase:
    method: str
    path: str
    allowed: tuple[str, ...]
    body: dict[str, Any] | None = None
    acceptable: tuple[int, ...] = ()


async def test_roles_matrix(api_env: ApiEnv) -> None:
    clients: dict[str, httpx.AsyncClient] = {}
    conversations: dict[str, str] = {}
    try:
        for index, role in enumerate(_ALL):
            client = api_env.client()
            await api_env.login(client, role)
            clients[role] = client
            phone = f"+593 99 000 11{index:02d}"
            created = await client.post(
                "/api/v1/channels/simulator/messages",
                json={
                    "phone": phone,
                    "name": f"Paciente {role}",
                    "text": "Hola",
                    "scenario_id": "free",
                    "client_message_id": f"matrix-{role}",
                },
            )
            assert created.status_code == 200, created.text
            conversations[role] = created.json()["conversation_id"]

        users = await api_env.container.users.list()
        admin_user = next(item for item in users if item.role == "admin")
        appointment = (
            await api_env.container.deps.appointments.list_for_patient(
                "P0001", now=api_env.clock.now()
            )
        )[0]

        cases = [
            RouteCase("GET", "/api/v1/conversations", _ALL),
            RouteCase("GET", "/api/v1/conversations/{conv}", _ALL),
            RouteCase("GET", "/api/v1/conversations/{conv}/messages", _ALL),
            RouteCase("GET", "/api/v1/conversations/{conv}/agent-context", _ALL),
            RouteCase("POST", "/api/v1/conversations/{conv}/takeover", _ALL),
            RouteCase("POST", "/api/v1/conversations/{conv}/return", _ALL),
            RouteCase("POST", "/api/v1/conversations/{conv}/read", _ALL, acceptable=(204,)),
            RouteCase(
                "POST",
                "/api/v1/conversations/{conv}/messages",
                _ALL,
                body={"text": "Mensaje de matriz"},
                acceptable=(403,),
            ),
            RouteCase("POST", "/api/v1/conversations/{conv}/close", _ALL),
            RouteCase(
                "POST",
                "/api/v1/channels/simulator/messages",
                _ALL,
                body={
                    "phone": "+593 99 000 1199",
                    "text": "Hola",
                    "client_message_id": "matrix-sim",
                },
            ),
            RouteCase(
                "POST",
                "/api/v1/channels/simulator/reset",
                _ALL,
                body={"phone": "+593 99 000 1199"},
                acceptable=(204,),
            ),
            RouteCase("GET", "/api/v1/channels/simulator/personas", _ALL),
            RouteCase("GET", "/api/v1/channels/simulator/scenarios", _ALL),
            RouteCase("GET", "/api/v1/channels/simulator/media-presets", _ALL),
            RouteCase("GET", "/api/v1/approvals", _ALL),
            RouteCase("POST", "/api/v1/approvals/appr_missing/approve", _ALL, acceptable=(404,)),
            RouteCase(
                "POST",
                "/api/v1/approvals/appr_missing/reject",
                _ALL,
                body={"reason": "prueba"},
                acceptable=(404,),
            ),
            RouteCase("GET", "/api/v1/patients", _ALL),
            RouteCase("GET", "/api/v1/patients/P0001", _ALL),
            RouteCase("GET", "/api/v1/patients/P0001/clinical", _CLINICIAN),
            RouteCase(
                "POST",
                "/api/v1/patients/P0001/erase",
                _ADMIN,
                body={"confirm_id": "no-coincide"},
                acceptable=(400,),
            ),
            RouteCase("GET", "/api/v1/agenda", _ALL),
            RouteCase("GET", f"/api/v1/appointments/{appointment.id}", _ALL),
            RouteCase("GET", "/api/v1/clinic", _ALL),
            RouteCase("GET", "/api/v1/policy", _ALL),
            RouteCase("GET", "/api/v1/audit", _ALL),
            RouteCase("GET", "/api/v1/audit/verify", _ADMIN),
            RouteCase("GET", "/api/v1/audit/export.csv", _ADMIN),
            RouteCase("GET", "/api/v1/traces", _ALL),
            RouteCase("GET", "/api/v1/traces/run_missing", _ALL, acceptable=(404,)),
            RouteCase("GET", "/api/v1/eval/scenarios", _ALL),
            RouteCase("GET", "/api/v1/eval/reports", _ALL),
            RouteCase("GET", "/api/v1/eval/reports/fake-latest", _ALL),
            RouteCase(
                "POST",
                "/api/v1/eval/run",
                _ADMIN,
                body={"mode": "fake", "group": "nope"},
                acceptable=(400,),
            ),
            RouteCase("GET", "/api/v1/settings", _ADMIN),
            RouteCase("PUT", "/api/v1/settings/model", _ADMIN, body={}, acceptable=(400,)),
            RouteCase(
                "PUT",
                "/api/v1/settings/openai-key",
                _ADMIN,
                body={"api_key": "short"},
                acceptable=(422,),
            ),
            RouteCase("POST", "/api/v1/settings/model/test", _ADMIN),
            RouteCase("POST", "/api/v1/settings/data/seed", _ADMIN, body={"reset": False}),
            RouteCase("POST", "/api/v1/settings/data/export", _ADMIN),
            RouteCase("GET", "/api/v1/clock", _ALL),
            RouteCase("POST", "/api/v1/clock/advance", _ADMIN, body={"minutes": 0}),
            RouteCase("POST", "/api/v1/clock/reset", _ADMIN, acceptable=(400,)),
            RouteCase("GET", "/api/v1/users", _ADMIN),
            RouteCase(
                "POST",
                "/api/v1/users",
                _ADMIN,
                body={"username": "admin", "role": "admin", "password": "otra-clave-123"},
                acceptable=(409,),
            ),
            RouteCase(
                "PATCH",
                f"/api/v1/users/{admin_user.id}",
                _ADMIN,
                body={"disabled": admin_user.disabled},
                acceptable=(200,),
            ),
            RouteCase(
                "POST",
                "/api/v1/knowledge/search",
                _ALL,
                body={"scope": "operator", "q": "horarios"},
            ),
            RouteCase("GET", "/api/v1/reminders", _ALL),
            RouteCase("POST", "/api/v1/reminders/run-due", _ADMIN),
            RouteCase("GET", "/api/v1/health", _ALL),
            RouteCase("GET", "/api/v1/ready", _ALL),
            RouteCase("GET", "/api/v1/auth/me", _ALL),
            RouteCase("POST", "/api/v1/auth/logout", _ALL, acceptable=(204,)),
        ]

        for case in cases:
            for role in _ALL:
                path = case.path.format(conv=conversations.get(role, "conv_missing"))
                if role not in case.allowed:
                    response = await clients[role].request(case.method, path, json=case.body)
                    assert response.status_code == 403, (
                        f"{role} should be forbidden from {case.method} {path}: "
                        f"{response.status_code} {response.text}"
                    )
                    assert response.json()["error"]["code"] == "forbidden"
                elif case.acceptable:
                    response = await clients[role].request(case.method, path, json=case.body)
                    assert response.status_code in case.acceptable, (
                        f"{role} {case.method} {path}: {response.status_code} {response.text}"
                    )
                else:
                    response = await clients[role].request(case.method, path, json=case.body)
                    assert response.status_code < 500, (
                        f"{role} {case.method} {path}: {response.status_code} {response.text}"
                    )
                    if case.method != "GET":
                        assert response.status_code != 403, (
                            f"{role} should be allowed on {case.method} {path}: {response.text}"
                        )
    finally:
        for client in clients.values():
            await client.aclose()
