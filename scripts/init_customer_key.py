"""Create a private local HMAC key once, without displaying it."""

import secrets
import sys

from datarefine.config import PROJECT_ROOT


def main() -> int:
    """Create .env exclusively; never overwrite an existing configuration."""

    target = PROJECT_ROOT / ".env"
    try:
        with target.open("x", encoding="utf-8") as handle:
            handle.write("# Local secret. Never commit this file.\n")
            handle.write(f"CUSTOMER_HMAC_KEY={secrets.token_hex(32)}\n")
    except FileExistsError:
        print("Local .env already exists; no key was changed.", file=sys.stderr)
        return 1
    print("Created a local .env with a 32-byte random HMAC key. The key was not displayed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
