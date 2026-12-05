# Supplier Management System frontend

The frontend is a React and Vite application. It contains the initial responsive
workspace shell and reads backend availability from `GET /api/health/`.

## Run locally

1. Configure and start Django from the project root:

   ```powershell
   cd backend
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   if (-not (Test-Path .venv)) { py -m venv .venv }
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe manage.py migrate
   .\.venv\Scripts\python.exe manage.py runserver
   ```

   Keep any existing `.env` file. Set its `DB_PASSWORD` locally to the password
   for the configured PostgreSQL role; do not put credentials in source control.

2. In a separate terminal, start Vite from the project root:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

Vite proxies `/api` requests to `http://127.0.0.1:8000` by default. To use a
different local API server, set `VITE_API_PROXY_TARGET` before starting Vite.
To use a direct API origin instead of the proxy, set `VITE_API_BASE_URL`.

The dashboard reports backend connection errors and does not display placeholder
business metrics. Django database tables are maintained through migrations.

## Production deployment (Render and Vercel)

The repository includes a Render Blueprint at `../render.yaml` and Vercel
rewrites in `vercel.json`. The Vercel rewrites proxy `/api` and `/media` through
the frontend's origin so Django session cookies work without relying on browser
third-party-cookie support. In Vercel, set `VITE_API_BASE_URL=/api` (or remove
it to use the default) so API requests use these rewrites. The rewrites target
`https://supplier-management-system-1-sw4a.onrender.com`; update that hostname
if the Render API URL changes.

1. Push the project to a private GitHub repository. The root `.gitignore`
   excludes local environment files; never commit `.env` files or credentials.
2. In Render, create a Blueprint from the repository and review its paid web,
   PostgreSQL, and persistent-media resources before applying it. The Blueprint
   runs migrations before deploys and collects Django static files.
3. Configure the Render service's `FRONTEND_BASE_URL`,
   `CORS_ALLOWED_ORIGINS`, and `CSRF_TRUSTED_ORIGINS` with
   `https://supplier-management-system-jade.vercel.app`. Set
   `CSRF_COOKIE_SAMESITE=None`, `CSRF_COOKIE_SECURE=True`,
   `SESSION_COOKIE_SAMESITE=None`, and `SESSION_COOKIE_SECURE=True` for direct
   cross-origin requests. The Vercel proxy keeps browser requests same-origin,
   which avoids third-party-cookie blocking. Set the email SMTP variables in
   Render's environment settings so verification and password-reset messages
   can be sent. Add Chapa keys and callback URLs there only if online payments
   are enabled. Do not put secret values in Git.
4. Import the same repository into Vercel and set the project root to
   `frontend`. Deploy after the Render service exists; if Render assigns a
   different hostname, update both rewrites in `vercel.json` to that hostname
   and redeploy Vercel.
5. The production PostgreSQL database is separate from the local database.
   After deployment, open the Render service Shell and run
   `python manage.py create_main_supplier_admin --email <admin-email>` to
   provision the initial Main Supplier Admin in production. Use the secure
   terminal password prompt if a new account is created, and ensure the
   production email service is configured first.

The Render media disk stores product and promotion uploads but is not a
replacement for backups. Configure and test backups for the production database
and uploaded media before relying on the service for business records.

## Authentication

Supplier accounts are invitation-only. Public supplier registration is disabled.
The initial Main Supplier Admin is provisioned with the management command from
the `backend` directory:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py create_main_supplier_admin --email admin@example.com
```

The command prompts for a password with hidden terminal input only when creating
a new account. It preserves an existing matching account, does not reset its
password, and asks for explicit terminal confirmation before promoting an
existing non-Main account. It sends an email verification code when
verification is still required. Configure Django's email backend before
provisioning the account.
Run the command again safely if needed; it will not create a duplicate account
or a second Main Supplier Admin.

Only the Main Supplier Admin can invite supplier staff. Staff accept a
time-limited invitation, set their own password, and must verify their email
before signing in. Invitations assign the existing `supplier_staff` role; the
role-specific application permissions continue to be enforced by Django API
permissions. Supplier administrators can still manage existing supplier
accounts but cannot assign the Main Supplier Admin role.

The dashboard and user-management route require an authenticated session.
Session-changing requests use Django CSRF protection.

Password reset uses Django's configured email backend. The default development
backend writes the reset link to the Django terminal; production deployments
should configure a real email backend and set `FRONTEND_BASE_URL` to the deployed
frontend origin.

## Wholesale checkout payments

Set `CHAPA_SECRET_KEY` and a publicly reachable HTTPS `CHAPA_CALLBACK_URL` in
`backend/.env`. The callback endpoint is
`https://<your-api-host>/api/payments/chapa/callback/`. Apply Django migrations
before accepting orders. To receive asynchronous payment updates, configure
`https://<your-api-host>/api/payments/chapa/webhook/` in the Chapa dashboard and
set the matching dashboard secret hash as `CHAPA_WEBHOOK_SECRET`. Use Chapa test
credentials before switching to live credentials; keep all keys out of source
control. Checkout redirects to `CHAPA_RETURN_URL`, which defaults to the local
buyer order-history page.
