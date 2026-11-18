from django.conf import settings


def public_base_url() -> str:
    domain = (getattr(settings, 'DOMAIN', None) or '').strip()
    if not domain or domain in ('localhost', '127.0.0.1'):
        return 'http://localhost:5173' if settings.DEBUG else 'http://localhost'
    scheme = 'http' if settings.DEBUG else 'https'
    return f'{scheme}://{domain}'


def backend_base_url() -> str:
    domain = (getattr(settings, 'DOMAIN', None) or '').strip()
    if not domain or domain in ('localhost', '127.0.0.1'):
        return 'http://127.0.0.1:8000' if settings.DEBUG else 'http://localhost'
    scheme = 'http' if settings.DEBUG else 'https'
    return f'{scheme}://{domain}'


def spa_url(path: str) -> str:
    base = public_base_url().rstrip('/')
    if not path.startswith('/'):
        path = f'/{path}'
    return f'{base}{path}'


def admin_url(path: str) -> str:
    base = backend_base_url().rstrip('/')
    if not path.startswith('/'):
        path = f'/{path}'
    return f'{base}{path}'
