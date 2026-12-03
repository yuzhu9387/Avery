"""The MCPServer instance and the helpers every tool module shares.

Split out of server.py because tool modules must import the instance to
register onto it while server.py must import the tool modules to trigger that
registration -- importing both from here breaks the cycle.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time

from collections.abc import Callable

from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError

from mcp_server.client import AveryClient, AveryConfigError, AveryError

# Failures a tool raises on purpose, with a message written for the model:
# Avery's own API errors (including "reconnect Avery"), a missing or unusable
# credential, and argument checks. Anything else is a crash, and its text
# stays on the server.
_MESSAGES_FOR_THE_MODEL = (AveryError, AveryConfigError, ValueError)


class _AveryServer(MCPServer):
    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        """SDK 2 shows the model only ToolError messages and reports every other
        exception as a bare "Error executing tool <name>". Our tools raise
        plain exceptions whose messages are the useful part, so pass those
        through as ToolError, worded as SDK 1 did."""
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError as exc:
            cause = exc.__cause__
            if isinstance(cause, _MESSAGES_FOR_THE_MODEL):
                raise ToolError(f"Error executing tool {name}: {cause}") from cause
            raise


mcp = _AveryServer(
    name="avery",
    instructions=(
        "Avery is the user's personal calendar and to-do list. Each tool covers "
        "one entity and takes an `action` naming what to do with it. Start with "
        "avery_today for \"what's going on\"; use avery_events for anything with "
        "a time slot, avery_tasks for to-dos, and the remaining tools for "
        "categories, routines, rules, reminders and reports, and avery_plans / "
        "avery_plan_tasks for goals and multi-week plans. Tasks and events "
        "are peers: a task is a thing to do, an event is time on the calendar. "
        "Neither creates, renames or completes the other, and they are not linked. "
        "To put a to-do "
        "on the calendar, give it a planned_date (and planned_time for a slot) "
        "with avery_tasks. A reminder (avery_reminders) is about either an event "
        "or a to-do, and is delivered in-app only."
    ),
    # Avery publishes no change notifications: don't advertise any, and don't
    # hold open subscriptions/listen streams that would never carry one.
    subscriptions=False,
)

_SOURCE_AGENT = "agent"
_STATUS_DONE = "done"
_OPEN_TASK_STATUSES = {"todo", "doing"}

_client: AveryClient | None = None


def ensure_client_ready() -> AveryClient:
    """Construct (or return) the one AveryClient for this process.

    Called explicitly by __main__.py before mcp.run(), so a missing or blank
    AVERY_AGENT_TOKEN raises AveryConfigError -- and the process exits with a
    clear message -- at startup, rather than surfacing as a confusing failure
    on whatever tool call happens to run first.
    """
    global _client
    if _client is None:
        _client = AveryClient()
    return _client


_remote_factory: Callable[[str], AveryClient] | None = None


def configure_remote_client(factory: Callable[[str], AveryClient] | None) -> None:
    """Called by the Avery app when it serves these tools at /mcp: `factory`
    turns the caller's bearer token into a client that reaches Avery
    in-process as that caller. This module never imports the app (the stdio
    process must start without it), so the app hands the factory in."""
    global _remote_factory
    _remote_factory = factory


def _get_client() -> AveryClient:
    """The client for this tool call.

    Over HTTP (an authenticated /mcp request) it is built for this call from
    the caller's own token, and never stored: a module-level client would let
    one user's call run with another user's credential. Over stdio it is the
    process's env-configured singleton, as before.
    """
    access_token = get_access_token()
    if access_token is not None:
        if _remote_factory is None:
            # Fail closed: falling back to the stdio singleton would act as
            # whoever AVERY_AGENT_TOKEN belongs to, not as the caller.
            raise AveryConfigError("remote MCP client is not configured")
        return _remote_factory(access_token.token)
    if _remote_factory is not None:
        # This process serves /mcp, so every tool call comes from an
        # authenticated request. No caller token here means the request
        # context was lost on the way in; acting as the stdio identity
        # instead would be acting as the wrong person.
        raise AveryConfigError("no caller credential for this tool call")
    return ensure_client_ready()


def _require_naive_local(value: str, field_name: str) -> str:
    """Reject a date-time string that carries a timezone offset or 'Z'.

    Avery stores naive local datetimes and treats whatever string it's given
    as the user's own wall-clock time. A tz-suffixed string would still parse
    -- Python happily builds an aware datetime from it -- and Avery would then
    store that offset's clock time verbatim, silently shifting the event by
    whatever the offset was. Catching it here, before the request leaves this
    process, turns that into a clear error instead of a wrong-hour meeting.
    """
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"{field_name}={value!r} is not a valid date-time. Use naive local "
            f"time as \"YYYY-MM-DDTHH:MM:SS\", e.g. \"2026-08-13T14:30:00\"."
        ) from None
    if parsed.tzinfo is not None:
        raise ValueError(
            f"{field_name}={value!r} carries a timezone offset. Avery stores "
            f"naive local date-times only -- send \"YYYY-MM-DDTHH:MM:SS\" with "
            f"no \"Z\" and no \"+HH:MM\" suffix, or the event will silently "
            f"land on the wrong hour."
        )
    return value


_MONTH_KEY_RE = re.compile(r"[0-9]{4}-[0-9]{2}")
_HHMM_RE = re.compile(r"[0-9]{2}:[0-9]{2}")
_DIGITS_RE = re.compile(r"[0-9]+")


def _require_bare_day(value: str, field_name: str) -> str:
    """Reject anything that is not a real "YYYY-MM-DD" day.

    This value gets interpolated straight into a request path (e.g.
    "/api/weeks/{any_day}"), and httpx normalises "../" segments at URL-parse
    time -- so an unchecked string here does not stay under /api/weeks at
    all. It can walk the path to a different router entirely and take the
    Bearer token with it. Parsing with date.fromisoformat before the request
    is built turns that into a clear error instead of a leaked credential.
    """
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"{field_name}={value!r} is not a valid day. Use \"YYYY-MM-DD\", "
            f"e.g. \"2026-08-13\"."
        ) from None
    return value


def _require_hhmm(value: str, field_name: str) -> str:
    """Reject anything that is not a real "HH:MM" wall-clock time.

    Never part of a URL path, but a model that sends "8:00" or "08:00Z" should
    hear about it here, in its own terms, rather than as a 422 from Avery.
    """
    if not isinstance(value, str) or not _HHMM_RE.fullmatch(value):
        raise ValueError(f"{field_name}={value!r} is not a valid time. Use \"HH:MM\", e.g. \"08:15\".")
    try:
        time.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"{field_name}={value!r} is not a valid time. Use \"HH:MM\", e.g. \"08:15\"."
        ) from None
    return value


_CLOCK_RE = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9])?")


def _require_clock_time(value: str, field_name: str) -> str:
    """Accept "HH:MM" (or "HH:MM:SS") and return "HH:MM:SS" for Avery."""
    if not _CLOCK_RE.fullmatch(value):
        raise ValueError(
            f"{field_name}={value!r} is not a valid time. Use 24-hour \"HH:MM\", "
            f"e.g. \"14:30\"."
        )
    return value if len(value) == 8 else f"{value}:00"


def _require_month_key(value: str, field_name: str) -> str:
    """Reject anything that is not exactly "YYYY-MM".

    Same reason as _require_bare_day: this string is interpolated into a
    request path ("/api/months/{month}"), so anything other than a plain
    four-digit-year, two-digit-month key could redirect the request off
    /api/months and onto a router that was never meant to be reachable from
    here.
    """
    if not _MONTH_KEY_RE.fullmatch(value):
        raise ValueError(
            f"{field_name}={value!r} is not a valid month. Use \"YYYY-MM\", "
            f"e.g. \"2026-08\"."
        )
    return value


def _require_routine_ref(value: str, field_name: str) -> str:
    """Reject anything that is not the literal "active" or a bare integer id.

    This string is interpolated into a request path
    ("/api/routines/{routine_ref}/preview/..."), so anything else -- in
    particular a "../" segment -- could walk the request off /api/routines
    and onto a router this tool was never meant to reach.
    """
    if value != "active" and not _DIGITS_RE.fullmatch(value):
        raise ValueError(
            f"{field_name}={value!r} is not valid. Use a routine id (digits "
            f"only) or the literal \"active\"."
        )
    return value


def _omit_none(data: dict) -> dict:
    """Drop keys whose value is None.

    Avery's PATCH schemas treat "absent" as "leave alone" but reject an
    explicit null (every column behind them is NOT NULL), so a tool that
    forwarded its unset optional parameters verbatim would 422 on every
    partial update.
    """
    return {k: v for k, v in data.items() if v is not None}


def _check_action(action: str, valid: tuple[str, ...], tool: str) -> None:
    """Fail before the HTTP call, naming what this tool actually accepts.

    A model that guesses an action gets the list back and can retry in the
    same turn; letting it through would 404 or 405 against Avery and read as
    "Avery is broken" instead of "that action does not exist".
    """
    if action not in valid:
        raise ValueError(
            f"unknown action {action!r} for {tool}. "
            f"Valid actions: {', '.join(valid)}."
        )
