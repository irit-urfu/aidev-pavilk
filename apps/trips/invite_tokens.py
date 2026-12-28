from re import fullmatch


def valid_invite_token(token: str) -> bool:
    return fullmatch(r"[A-Za-z0-9_-]{43}", token) is not None
