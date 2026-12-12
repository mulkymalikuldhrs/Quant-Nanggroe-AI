import json
from pathlib import Path

ROOT=Path(r"C:\qna_main")

def replace_once(path, old, new):
    p=ROOT/path
    s=p.read_text(encoding="utf-8")
    n=s.count(old)
    if n != 1:
        raise RuntimeError(f"{path}: expected one match, got {n}: {old[:100]!r}")
    p.write_text(s.replace(old,new,1),encoding="utf-8",newline="")

replace_once("qna.py",
"""import argparse
import json""",
"""import argparse
import ipaddress
import json""")

replace_once("qna.py",
"""def run_api(args: argparse.Namespace) -> int:
    \"\"\"Start the FastAPI server.\"\"\"
    port = args.port or 8000
    host = args.host or "0.0.0.0"

    print(BANNER)""",
"""def run_api(args: argparse.Namespace) -> int:
    \"\"\"Start the FastAPI server with a loopback-only local-auth boundary.\"\"\"
    port = args.port or 8000
    local_auth = os.environ.get("QNA_AUTH_MODE", "").strip().lower() == "local"
    host = args.host or ("127.0.0.1" if local_auth else "0.0.0.0")
    if local_auth:
        try:
            loopback = host.lower() == "localhost" or ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = False
        if not loopback:
            print(
                "Refusing to bind QNA_AUTH_MODE=local to a non-loopback address. "
                "Use 127.0.0.1/::1 or configure authenticated mode.",
                file=sys.stderr,
            )
            return 2

    print(BANNER)""")

replace_once("qna.py",
"""        help="Host address (default: 0.0.0.0)",""",
"""        help="Host address (default: 127.0.0.1 in local auth mode, otherwise 0.0.0.0)",""")

pkg_path=ROOT/"dashboard/package.json"
pkg=json.loads(pkg_path.read_text(encoding="utf-8"))
pkg["scripts"]["dev"]="next dev --hostname 127.0.0.1"
pkg["scripts"]["start"]="next start --hostname 127.0.0.1"
pkg_path.write_text(json.dumps(pkg,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="")

replace_once("rust/app/src/main.rs",
"""use std::net::SocketAddr;""",
"""use std::net::{IpAddr, SocketAddr};""")

replace_once("rust/app/src/main.rs",
"""#[tokio::main]
async fn main() {""",
"""fn resolve_bind_addr(
    configured_host: Option<&str>,
    auth_mode: Option<&str>,
    port: u16,
) -> Result<SocketAddr, String> {
    let host = configured_host.unwrap_or("127.0.0.1");
    let ip = host
        .parse::<IpAddr>()
        .map_err(|_| format!("QNA_BIND_HOST must be an IP address, got {host:?}"))?;
    if auth_mode.is_some_and(|mode| mode.eq_ignore_ascii_case("local")) && !ip.is_loopback() {
        return Err(
            "QNA_AUTH_MODE=local requires a loopback QNA_BIND_HOST; refusing network exposure"
                .to_string(),
        );
    }
    Ok(SocketAddr::new(ip, port))
}

#[tokio::main]
async fn main() {""")

replace_once("rust/app/src/main.rs",
"""    let listener = tokio::net::TcpListener::bind(SocketAddr::from(([0, 0, 0, 0], port)))
        .await
        .expect("binding the port");""",
"""    let configured_host = std::env::var("QNA_BIND_HOST").ok();
    let auth_mode = std::env::var("QNA_AUTH_MODE").ok();
    let bind_addr = match resolve_bind_addr(configured_host.as_deref(), auth_mode.as_deref(), port) {
        Ok(addr) => addr,
        Err(error) => {
            eprintln!("{error}");
            std::process::exit(2);
        }
    };
    let listener = tokio::net::TcpListener::bind(bind_addr)
        .await
        .expect("binding the port");""")

replace_once("rust/app/src/main.rs",
"""    original.stop();
}""",
"""    original.stop();
}

#[cfg(test)]
mod tests {
    use super::resolve_bind_addr;
    use std::net::{IpAddr, Ipv4Addr};

    #[test]
    fn front_door_defaults_to_loopback() {
        let addr = resolve_bind_addr(None, Some("local"), 8080).expect("safe default");
        assert!(addr.ip().is_loopback());
        assert_eq!(addr.port(), 8080);
    }

    #[test]
    fn local_auth_refuses_network_bind() {
        assert!(resolve_bind_addr(Some("0.0.0.0"), Some("local"), 8080).is_err());
        assert!(resolve_bind_addr(Some("::"), Some("LOCAL"), 8080).is_err());
    }

    #[test]
    fn authenticated_mode_can_explicitly_bind_network_interface() {
        let addr = resolve_bind_addr(Some("0.0.0.0"), Some("api-key"), 8080)
            .expect("explicit authenticated mode");
        assert_eq!(addr.ip(), IpAddr::V4(Ipv4Addr::UNSPECIFIED));
    }
}""")

# Add regression coverage for API/dashboard local binding.
test_path=ROOT/"tests/test_local_auth_bindings.py"
test_path.write_text("""from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import qna


ROOT = Path(__file__).resolve().parents[1]


def _run_api_with_stub(monkeypatch, *, auth_mode: str, host: str | None):
    captured: dict[str, object] = {}
    fake_uvicorn = SimpleNamespace(run=lambda app, **kwargs: captured.update(kwargs))
    monkeypatch.setenv("QNA_AUTH_MODE", auth_mode)
    monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)
    from quant_nanggroe.api import app as api_module

    monkeypatch.setattr(api_module, "create_app", lambda: object())
    args = SimpleNamespace(port=8000, host=host, reload=False)
    return qna.run_api(args), captured


def test_local_auth_defaults_api_to_loopback(monkeypatch):
    code, captured = _run_api_with_stub(monkeypatch, auth_mode="local", host=None)
    assert code == 0
    assert captured["host"] == "127.0.0.1"


def test_local_auth_refuses_non_loopback_api_bind(monkeypatch):
    code, captured = _run_api_with_stub(monkeypatch, auth_mode="local", host="0.0.0.0")
    assert code == 2
    assert captured == {}


def test_authenticated_api_mode_keeps_explicit_network_bind(monkeypatch):
    code, captured = _run_api_with_stub(monkeypatch, auth_mode="api-key", host=None)
    assert code == 0
    assert captured["host"] == "0.0.0.0"


def test_dashboard_dev_and_start_default_to_loopback():
    package = json.loads((ROOT / "dashboard/package.json").read_text(encoding="utf-8"))
    assert "--hostname 127.0.0.1" in package["scripts"]["dev"]
    assert "--hostname 127.0.0.1" in package["scripts"]["start"]
""",encoding="utf-8",newline="")

print("LOCAL_AUTH_BINDING_PATCH_OK")
