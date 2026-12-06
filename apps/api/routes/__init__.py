"""HTTP routes, one module per area. apps/api/main.py includes them in this order."""
from apps.api.routes import admin, ads, auth, payments, reports, site, telegram

ROUTERS = (auth.router, ads.router, payments.router, telegram.router, reports.router, admin.router, site.router)
