"""Server-only MCP transport defaults; runtime policy is managed in /skydmin."""
ENABLED = True
PUBLIC_URL = 'https://skynet.dwashaga.ru/mcp'
TOKEN_DAYS = 7
ALLOWED_ORIGINS = ('https://skynet.dwashaga.ru',)


def enabled():
    from .model_keys import ensure_policy
    return ENABLED and ensure_policy().mcp_enabled


def token_days():
    from .model_keys import ensure_policy
    return ensure_policy().mcp_token_days
