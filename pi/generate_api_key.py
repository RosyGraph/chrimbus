#!/usr/bin/env python3
"""Generate a random 256-bit token for the Chrimbus Pi control API."""

import secrets


if __name__ == "__main__":
    print(secrets.token_hex(32))
