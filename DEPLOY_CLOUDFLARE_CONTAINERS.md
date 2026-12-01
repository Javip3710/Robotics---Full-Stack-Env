# Deploy on Cloudflare Containers

The `cloudflare/` Worker starts the Flask container (built from the root `Dockerfile`) and forwards every request to it. Container disk is ephemeral, so data lives outside it: a hosted MySQL/Postgres database and a Cloudflare R2 bucket.

## Requirements
- Cloudflare account on a plan that includes Containers (Workers Paid)
- Docker running locally, and Node 22.12 or newer
- A hosted database: MySQL or Postgres (Neon, Supabase, PlanetScale, TiDB Cloud, Aiven...). SQLite and D1 do not work.

## Steps
1. Create the database and copy its connection URL. `postgres://`, `postgresql://` and `mysql://` URLs are accepted as given.
2. Create an R2 bucket (Dashboard, R2, Create bucket), then R2, Manage API tokens, create a token with Object Read and Write on that bucket. Note the account ID, access key ID and secret.
3. Install and log in:
   ```bash
   cd cloudflare
   npm install
   npx wrangler login
   ```
4. Set secrets (each command prompts for the value):
   ```bash
   npx wrangler secret put SECRET_KEY            # 32+ random characters
   npx wrangler secret put DATABASE_URL
   npx wrangler secret put R2_BUCKET
   npx wrangler secret put R2_ACCOUNT_ID
   npx wrangler secret put R2_ACCESS_KEY_ID
   npx wrangler secret put R2_SECRET_ACCESS_KEY
   ```
   Secrets need a Worker to exist. If wrangler asks, accept creating it, or run step 5 first and then set the secrets and redeploy.
5. Deploy (Docker must be running):
   ```bash
   npx wrangler deploy
   ```
   Wait a few minutes for provisioning, then check `npx wrangler containers list`.
6. Create the first account from your computer, using the same database:
   ```bash
   pip install -r requirements.txt
   APP_ENV=development DATABASE_URL='<your url>' python application.py create-user
   ```
   Tables are created automatically on first start. Never run `seed` or `delete-all` against production.
7. Add your domain: uncomment `routes` in `cloudflare/wrangler.jsonc` with your hostname, and redeploy.
8. Open `/api/health`, then sign in.

## Notes
- All traffic goes to one container, which sleeps after 10 idle minutes. The first request after that takes longer.
- Changing `SECRET_KEY` logs everyone out.
- Add a WAF rate-limit rule for `/api/auth/login` and `/api/auth/register`.
- Redeploy after code changes with `npx wrangler deploy`.
- The older single-server guide is in `DEPLOY_CLOUDFLARE.md`.

## Using Aiven
- Aiven's free plan is PostgreSQL only; the MySQL free tier is retired and MySQL starts at the $5/month Developer plan. Pick PostgreSQL for $0.
- Free PostgreSQL powers off when idle and allows 20 connections. The app keeps its pool small. If the site shows errors after a quiet period, restart the service in the Aiven console (or move to Developer, which is always on).
- In the Aiven console open the service, Overview, and copy the Service URI. Use it as `DATABASE_URL` without changes: PostgreSQL URIs end in `?sslmode=require` and MySQL URIs in `?ssl-mode=REQUIRED`; both are handled and the connection is encrypted.
- Free plans have one backup for disaster recovery only. Export the data yourself before big changes.
