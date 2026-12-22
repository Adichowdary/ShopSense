"""Container entrypoint for the ShopSense FastAPI service."""

import os

import uvicorn


def main() -> None:
    """Start Uvicorn bound to the runtime PORT environment variable."""
    port = int(os.environ.get("PORT", "8001"))
    uvicorn.run("api.main:app", host="0.0.0.0", port=port, workers=1)


if __name__ == "__main__":
    main()
