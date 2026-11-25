"""Optional shared-password login for a hosted copy.

When APP_PASSWORD is unset nothing here is installed and local use is unchanged.
When it is set, every page, static file and API route needs either the login cookie
(set by the /login form) or HTTP Basic auth with that password (any username), which
scripts and curl can use. Only the login page and the link-preview images are public.
"""
import asyncio
import base64
import hashlib
import hmac
import html
from urllib.parse import parse_qs, quote

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

COOKIE = 'common_ground_login'
MAX_AGE = 30 * 24 * 3600
# Link previews (Slack, iMessage, email) fetch these without logging in.
PUBLIC = {'/login', '/static/og.png', '/static/favicon.svg', '/static/favicon-32.png',
          '/static/apple-touch-icon.png', '/apple-touch-icon.png', '/favicon.ico'}


def token(password):
    # Changing APP_PASSWORD signs everyone out, since old cookies no longer match.
    return hmac.new(password.encode(), b'common-ground-login-v1', hashlib.sha256).hexdigest()


def safe_next(value):
    # Only same-site paths, so the login form cannot redirect to another site.
    if not value or not value.startswith('/') or value.startswith('//') or '\\' in value:
        return '/'
    return value


def page(origin, next_path, error=False):
    message = '<p class="error" role="alert">That password is not right. Try again.</p>' if error else ''
    o = html.escape(origin, quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Sign in · Common Ground</title>
<meta name="description" content="Common Ground keeps a running list of every point each of you raises, so nothing gets lost on the way to an agreement.">
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/static/favicon-32.png" sizes="32x32" type="image/png">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Common Ground">
<meta property="og:title" content="Common Ground">
<meta property="og:description" content="Common Ground keeps a running list of every point each of you raises, so nothing gets lost on the way to an agreement.">
<meta property="og:url" content="{o}/">
<meta property="og:image" content="{o}/static/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<style>
:root{{--bg:#EDEFF3;--card:#fff;--ink:#1d2129;--muted:#5b6270;--line:#d5d9e0;--accent:#1d2129;--accent-ink:#fff;--err:#a3261b}}
@media (prefers-color-scheme: dark){{:root{{--bg:#15171c;--card:#1f2229;--ink:#eef0f4;--muted:#a3a9b5;--line:#343843;--accent:#eef0f4;--accent-ink:#15171c;--err:#ff8a7a}}}}
*{{box-sizing:border-box}}
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;padding:16px}}
main{{width:100%;max-width:360px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:28px}}
h1{{font-size:22px;margin:12px 0 4px}}
p{{margin:0 0 20px;color:var(--muted)}}
label{{display:block;font-weight:600;margin-bottom:6px}}
input{{width:100%;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:transparent;color:inherit}}
button{{margin-top:14px;width:100%;font:inherit;font-weight:600;padding:10px 12px;border:0;border-radius:8px;background:var(--accent);color:var(--accent-ink);cursor:pointer}}
.error{{color:var(--err);margin:0 0 14px}}
</style>
</head>
<body>
<main>
<img src="/static/favicon.svg" width="40" height="40" alt="">
<h1>Common Ground</h1>
<p>Enter the shared password to open the demo.</p>
{message}
<form method="post" action="/login">
<input type="hidden" name="next" value="{html.escape(next_path, quote=True)}">
<label for="password">Password</label>
<input id="password" name="password" type="password" autocomplete="current-password" required autofocus>
<button type="submit">Sign in</button>
</form>
</main>
</body>
</html>"""


def install(app, password):
    expected = token(password)

    def origin(request):
        scheme = request.headers.get('x-forwarded-proto', request.url.scheme).split(',')[0].strip()
        return f"{scheme}://{request.headers.get('host', request.url.netloc)}", scheme == 'https'

    def signed_in(request):
        if hmac.compare_digest(request.cookies.get(COOKIE, ''), expected):
            return True
        kind, _, value = request.headers.get('authorization', '').partition(' ')
        if kind.lower() == 'basic':
            try:
                supplied = base64.b64decode(value, validate=True).decode().partition(':')[2]
            except (ValueError, UnicodeDecodeError):
                return False
            return hmac.compare_digest(supplied.encode(), password.encode())
        return False

    @app.middleware('http')
    async def require_login(request, call_next):
        path = request.url.path
        if path in PUBLIC or signed_in(request):
            if path == '/login' and request.method in ('GET', 'HEAD') and signed_in(request):
                return RedirectResponse(safe_next(request.query_params.get('next')), status_code=303)
            return await call_next(request)
        if path.startswith('/api/'):
            return JSONResponse({'detail': 'Sign in again: reload the page.'}, status_code=401,
                                headers={'WWW-Authenticate': 'Basic realm="Common Ground"'})
        target = path + (f'?{request.url.query}' if request.url.query else '')
        return RedirectResponse('/login?next=' + quote(target, safe=''), status_code=303)

    @app.get('/login', include_in_schema=False)
    def login_page(request: Request):
        return HTMLResponse(page(origin(request)[0], safe_next(request.query_params.get('next'))),
                            headers={'Cache-Control': 'no-store'})

    @app.post('/login', include_in_schema=False)
    async def login(request: Request):
        form = parse_qs((await request.body()).decode('utf-8', 'replace'))
        supplied = form.get('password', [''])[0]
        next_path = safe_next(form.get('next', ['/'])[0])
        site, secure = origin(request)
        if not hmac.compare_digest(supplied.encode(), password.encode()):
            await asyncio.sleep(1)  # Slow down guessing.
            return HTMLResponse(page(site, next_path, error=True), status_code=401, headers={'Cache-Control': 'no-store'})
        response = RedirectResponse(next_path, status_code=303)
        response.set_cookie(COOKIE, expected, max_age=MAX_AGE, httponly=True, samesite='lax', secure=secure)
        return response

