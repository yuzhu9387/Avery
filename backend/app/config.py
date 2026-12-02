from pathlib import Path
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
# Vite's build output. Present in a container image (the Dockerfile copies the
# built frontend here, as a sibling of backend/) and absent in local dev,
# where Vite's own dev server serves the UI on :5173 instead.
FRONTEND_DIST_DIR = PROJECT_DIR / "frontend" / "dist"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///data/avery.db"
    enable_scheduler: bool = True
    week_roll_hour: int = 20  # Sunday 20:00 local

    # Shared secret for the HTTP job endpoints (app/routers/jobs.py), which
    # Cloud Scheduler calls on Cloud Run instead of relying on an in-process
    # APScheduler cron (see that router's module docstring). Empty means "not
    # configured" and the endpoints must refuse to run — see verify_jobs_token
    # in app/deps.py.
    jobs_token: str = ""

    # OAuth (empty = provider not configured; /oauth/{provider}/start answers 501).
    google_client_id: str = ""
    google_client_secret: str = ""
    lark_app_id: str = ""
    lark_app_secret: str = ""
    # Where the browser lands after an OAuth round-trip — the frontend origin.
    # The provider-facing redirect_uri is derived from it too
    # ({base}/api/auth/oauth/{provider}/callback), which works because the
    # frontend dev server proxies /api to this backend.
    oauth_redirect_base: str = "http://localhost:5173"

    # Remote MCP server + OAuth authorization server (app/mcp_http.py). Empty
    # means off: /mcp, /oauth/* and /.well-known/* all answer 404. Production
    # sets the public origin, e.g. https://avery.dodofamily.com (no trailing
    # slash) -- it is the OAuth issuer verbatim, and clients compare it exactly.
    public_base_url: str = ""
    # Comma-separated Host values /mcp accepts. Empty = the host of
    # public_base_url (plus localhost:* / 127.0.0.1:* when that is local). Only
    # needs setting if a proxy rewrites Host on its way here.
    mcp_allowed_hosts: str = ""
    # Comma-separated hosts a client-ID metadata document may live on. Empty =
    # any public host.
    mcp_client_metadata_hosts: str = ""
    mcp_access_token_ttl_seconds: int = 3600

    def mcp_enabled(self) -> bool:
        return bool(self.public_base_url.strip())

    def mcp_issuer(self) -> str:
        return self.public_base_url.strip().rstrip("/")

    def mcp_resource(self) -> str:
        return f"{self.mcp_issuer()}/mcp"

    def mcp_base_is_local(self) -> bool:
        return urlsplit(self.mcp_issuer()).hostname in {"localhost", "127.0.0.1"}

    def mcp_allowed_host_list(self) -> list[str]:
        explicit = _split_csv(self.mcp_allowed_hosts)
        if explicit:
            return explicit
        netloc = urlsplit(self.mcp_issuer()).netloc
        hosts = [netloc] if netloc else []
        if self.mcp_base_is_local():
            hosts += ["localhost:*", "127.0.0.1:*"]
        return hosts

    def mcp_client_metadata_host_list(self) -> list[str]:
        return _split_csv(self.mcp_client_metadata_hosts)

    def resolved_database_url(self) -> str:
        """Rewrite a relative sqlite path to an absolute one under the project dir."""
        prefix = "sqlite+aiosqlite:///"
        if not self.database_url.startswith(prefix):
            return self.database_url
        raw = self.database_url[len(prefix) :]
        if raw == ":memory:" or raw.startswith("/"):
            return self.database_url
        target = (PROJECT_DIR / raw).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        return f"{prefix}{target}"


def _split_csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


settings = Settings()
