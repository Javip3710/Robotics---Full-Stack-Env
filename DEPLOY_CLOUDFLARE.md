# Deploying behind Cloudflare

Architecture: one Docker container (gunicorn serves the Flask API and the built React app), reached through Cloudflare. Flask with SQLAlchemy does not run on Cloudflare Workers, so Cloudflare sits in front as DNS, TLS, CDN and WAF.

## 1. Run the container (any host: VPS, Fly.io, Railway, home server)

```bash
cp .env.example .env     # set SECRET_KEY (32+ chars)
docker build -t frc-portal .
docker run -d --name portal --restart unless-stopped \
  --env-file .env -v portal-data:/data -p 127.0.0.1:8000:8000 frc-portal
docker exec -it portal python application.py create-user   # first mentor account
```

Do not run `seed`/`delete-all` on production. Back up the `portal-data` volume (database, uploads, documents).

## 2. Connect Cloudflare

Recommended: Cloudflare Tunnel (no open inbound ports).
1. Zero Trust, Networks, Tunnels, create a tunnel, run `cloudflared` on the host.
2. Add a public hostname (e.g. `portal.example.com`) pointing to `http://localhost:8000`.

Alternative: proxied DNS A record (orange cloud) to the server, with a Cloudflare Origin Certificate and SSL/TLS mode Full (strict).

## 3. Cloudflare settings
- SSL/TLS: Full (strict); Always Use HTTPS on; Minimum TLS 1.2.
- Caching: `/assets/*` is cache-friendly (immutable). Add a Cache Rule to bypass cache for `/api/*` (the API already sends `no-store`).
- WAF rate limiting rule for `POST /api/auth/login` and `/api/auth/register` (e.g. 10 requests/minute per IP). The app has no built-in rate limiting.
- Optional: Cloudflare Access in front of the portal if only team members should reach it.

## 4. Alternative: frontend on Cloudflare Pages
Build command `npm run build`, root `frontend`, output `dist`, env `VITE_API_BASE_URL=https://api.example.com`, and set `FLASK_CORS_ORIGINS=https://portal.example.com` on the backend. Add `frontend/public/_redirects` with `/* /index.html 200` for SPA routing.

## Notes
- `SECRET_KEY` is required when `APP_ENV=production`; changing it logs everyone out.
- Keep a single gunicorn worker with SQLite. Move to MySQL/Postgres (`DATABASE_URL`, plus the driver in requirements) before scaling.
- Health check: `GET /api/health`.
