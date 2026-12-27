<<<<<<< HEAD
# WMS Todo (Django + PostgreSQL + Dokploy Nixpacks)

A minimal Django To-Do application with image upload support, configured for **Python 3.12.3**, **PostgreSQL**, and **Nixpacks on Dokploy**.

## Local Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

## Dokploy Deployment (Nixpacks)

1. Push this repository to GitHub (`main` branch).
2. In Dokploy, deploy a **PostgreSQL** service inside your project and copy its **Internal Connection URL**.
3. Create an **Application** linked to your GitHub repo with **Build Type: Nixpacks**.
4. Add a **Persistent Volume** mounted at `/app/media` so uploaded images persist across redeploys.
5. Add these **Environment Variables**:
   ```env
   DEBUG=False
   SECRET_KEY=replace-with-a-long-random-string
   DATABASE_URL=postgresql://user:password@postgres-service:5432/wms_db
   ALLOWED_HOSTS=wms.yourdomain.com
   CSRF_TRUSTED_ORIGINS=https://wms.yourdomain.com
   MEDIA_ROOT=/app/media
   ```
6. Add your domain on container port `8000` with HTTPS / Let's Encrypt enabled, and click **Deploy**.
=======
# wms_django
Warehouse Management System
>>>>>>> c04479c37cd7aff2e0202801c7ea9c168c6b2899
