"""Register an API key for the QNA API server.
Usage: python scripts/register_api_key.py <api_key> [role]
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quant_nanggroe.security.auth import APIKeyAuth, UserRole


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scripts/register_api_key.py <api_key> [role]")
        sys.exit(1)

    api_key = sys.argv[1]
    role_str = (sys.argv[2] if len(sys.argv) > 2 else "admin").lower()
    role_map = {
        "admin": UserRole.ADMIN,
        "trader": UserRole.TRADER,
        "analyst": UserRole.ANALYST,
        "viewer": UserRole.VIEWER,
    }
    role = role_map.get(role_str, UserRole.VIEWER)

    auth = APIKeyAuth()
    auth.add_key(api_key, "founder", role)
    print(f"Registered API key for role={role.value}")


if __name__ == "__main__":
    main()