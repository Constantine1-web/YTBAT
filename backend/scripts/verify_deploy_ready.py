"""Zero-network production deployment preflight verifier for Docker Compose + Caddy + Supabase + OAuth."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys


REQUIRED_PROD_ENV = (
    "STUDIO_DOMAIN",
    "APP_BASE_URL",
    "BACKEND_BASE_URL",
    "DATABASE_URL",
    "NEXT_PUBLIC_SUPABASE_URL",
    "NEXT_PUBLIC_SUPABASE_ANON_KEY",
    "SUPABASE_JWT_SECRET",
    "OWNER_USER_ID",
    "TOKEN_ENCRYPTION_KEY",
    "GOOGLE_API_KEY",
    "YOUTUBE_CLIENT_ID",
    "YOUTUBE_CLIENT_SECRET",
    "YOUTUBE_REDIRECT_URI",
)


def parse_env_file(path: Path) -> dict[str, str]:
    vals: dict[str, str] = {}
    if not path.exists():
        return vals
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        clean = line.strip()
        if not clean or clean.startswith("#") or "=" not in clean:
            continue
        k, v = clean.split("=", 1)
        vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def evaluate_deploy_readiness(root_dir: Path) -> dict:
    env = parse_env_file(root_dir / ".env")
    prod_compose = root_dir / "docker-compose.prod.yml"
    caddyfile = root_dir / "deploy" / "Caddyfile"
    migrations = sorted((root_dir / "supabase" / "migrations").glob("*.sql"))

    missing_keys = [k for k in REQUIRED_PROD_ENV if not env.get(k)]
    warnings: list[str] = []

    if env.get("DEV_AUTH_BYPASS", "").lower() == "true":
        warnings.append("DEV_AUTH_BYPASS is true locally; docker-compose.prod.yml forces DEV_AUTH_BYPASS=false in prod.")
    if "localhost" in env.get("APP_BASE_URL", ""):
        warnings.append("APP_BASE_URL still points to localhost; update to https://<STUDIO_DOMAIN> on the VPS.")
    if "localhost" in env.get("YOUTUBE_REDIRECT_URI", ""):
        warnings.append(
            "YOUTUBE_REDIRECT_URI points to localhost; add https://<STUDIO_DOMAIN>/api/youtube/callback in Google Cloud Console."
        )
    if not env.get("STUDIO_DOMAIN"):
        warnings.append("STUDIO_DOMAIN is empty; set STUDIO_DOMAIN=studio.yourdomain.com for automatic Let's Encrypt HTTPS.")
    if not env.get("CLOUDFLARE_AI_API_TOKEN"):
        warnings.append("Cloudflare Workers AI token is optional ($0 10k neurons/day FLUX); set in Settings or .env if desired.")

    return {
        "prod_compose_present": prod_compose.exists(),
        "caddyfile_present": caddyfile.exists(),
        "migration_count": len(migrations),
        "missing_required_for_vps": missing_keys,
        "warnings": warnings,
        "ready_for_local_docker": prod_compose.exists() and caddyfile.exists() and len(migrations) >= 4,
    }


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    report = evaluate_deploy_readiness(root)
    print("YTBAT Deployment Preflight Report:")
    print(f"  - docker-compose.prod.yml: {report['prod_compose_present']}")
    print(f"  - deploy/Caddyfile:        {report['caddyfile_present']}")
    print(f"  - Supabase migrations:     {report['migration_count']} file(s)")

    if shutil.which("docker"):
        res = subprocess.run(
            ["docker", "compose", "-f", str(root / "docker-compose.prod.yml"), "config", "-q"],
            cwd=str(root),
            capture_output=True,
            text=True,
        )
        print(f"  - prod compose syntax:     {'OK' if res.returncode == 0 else 'ERROR: ' + res.stderr.strip()}")
    if report["missing_required_for_vps"]:
        print("  - Missing keys needed on VPS .env:", ", ".join(report["missing_required_for_vps"]))
    for w in report["warnings"]:
        print(f"  - Note: {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
