# web-demo/web_demo/auth.py
import hmac

from web_demo import config
from web_demo.security import verify_password


def check_credentials(username: str, password: str) -> bool:
    """Valida usuario+contraseña contra las env vars, en tiempo constante."""
    user_ok = hmac.compare_digest(username or "", config.WEB_USER or "")
    pass_ok = verify_password(password or "", config.WEB_PASSWORD_HASH or "")
    return user_ok and pass_ok
