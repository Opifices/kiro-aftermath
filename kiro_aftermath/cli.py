import os
import uvicorn


def main() -> None:
    host = os.getenv("AFTERMATH_BIND", "127.0.0.1")
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise SystemExit("Reference service only permits loopback binding")
    uvicorn.run("kiro_aftermath.app:create_app", factory=True, host=host, port=int(os.getenv("AFTERMATH_PORT", "8765")))


if __name__ == "__main__":
    main()
