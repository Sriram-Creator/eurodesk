"""Run the desk: python -m eurodesk"""

from __future__ import annotations

import os


def main() -> None:
    import uvicorn

    port = int(os.environ.get("EURODESK_PORT", "8741"))
    uvicorn.run("eurodesk.app:app", host="0.0.0.0", port=port, log_level="info")


if __name__ == "__main__":
    main()
