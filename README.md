# Network Health Platform — V0.1

پلتفرم On-Premise مانیتورینگ و سلامت شبکه، تمرکز نسخه اول روی MikroTik/RouterOS
با معماری Multi-Vendor برای توسعه بعدی (Cisco, FortiGate, Huawei, Aruba, ...).

این نسخه دقیقاً ۱۵ آیتم V0.1 طبق مستند اولیه پروژه را پیاده می‌کند:

1. نصب با Docker
2. Login / Auth (JWT + نقش‌ها)
3. اتصال به MikroTik (RouterOS API)
4. Device Discovery (ICMP + Port Scan)
5. Device Inventory
6. CPU / RAM / Uptime
7. Interface Monitoring
8. WAN Monitoring (فیلدهای پایه در مدل، آماده تکمیل با ping فعال)
9. DHCP Monitoring
10. Routing (Basic — از طریق provider، هنوز در API expose نشده)
11. VPN (Basic — WireGuard/IPsec/PPP از طریق provider)
12. Health Score
13. Alert Engine (قوانین ثابت + جلوگیری از تکرار هشدار)
14. Telegram Notification
15. Config Backup (رمزنگاری‌شده روی دیسک)

## نصب با یک دستور (پیشنهادی)

بعد از این‌که پروژه را روی GitHub آپلود کردی، روی سرور Ubuntu خودت (به‌عنوان
root یا کاربر sudo) فقط همین یک خط را اجرا کن:

```bash
curl -fsSL https://raw.githubusercontent.com/<user>/<repo>/main/scripts/install.sh | bash -s -- https://github.com/<user>/<repo>.git
```

این اسکریپت (`scripts/install.sh`) به‌صورت خودکار:

1. اگر Docker نصب نیست، نصبش می‌کند.
2. ریپازیتوری را در `/opt/network-platform` clone می‌کند.
3. یک `.env` با `SECRET_KEY` و رمز دیتابیس تصادفی و امن می‌سازد.
4. `docker compose up -d --build` را اجرا می‌کند.
5. صبر می‌کند تا backend آماده شود.
6. یک کاربر Administrator با رمز تصادفی می‌سازد و در انتها ایمیل/رمز و
   آدرس داشبورد را چاپ می‌کند — همان لحظه آن را جایی امن ذخیره کن.

اگر از قبل ریپازیتوری را clone کرده‌ای، کافی است داخل همان پوشه این را اجرا کنی:

```bash
bash scripts/install.sh
```

## اجرای دستی (Quick Start)

```bash
git clone <this-repo>
cd network-platform
cp .env.example .env
# مقادیر SECRET_KEY، POSTGRES_PASSWORD و TELEGRAM_* را در .env عوض کن

docker compose up -d --build
```

بعد از بالا آمدن سرویس‌ها:

1. مرورگر را باز کن: `http://<server-ip>:8080`
2. چون هنوز کاربری وجود ندارد، اول ادمین را با API بساز (یک‌بار، بعدش این endpoint قفل می‌شود):

```bash
curl -X POST http://<server-ip>:8000/api/auth/bootstrap \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@company.local","password":"change-me","full_name":"Admin"}'
```

3. با همان ایمیل/رمز وارد داشبورد `http://<server-ip>:8080` شو.
4. یک MikroTik اضافه کن:

```bash
curl -X POST http://<server-ip>:8000/api/devices \
  -H "Authorization: Bearer <TOKEN>" -H "Content-Type: application/json" \
  -d '{
    "name": "Router-Core",
    "ip_address": "192.168.10.1",
    "vendor": "mikrotik",
    "api_username": "admin",
    "api_password": "mikrotik-password",
    "api_port": 8728
  }'
```

> نکته: روی خود RouterOS باید API سرویس فعال باشد (`/ip service enable api`).

5. Worker به‌صورت خودکار هر ۱ دقیقه دستگاه‌های مدیریت‌شده را Poll می‌کند، Alert Engine را اجرا
   می‌کند، و هر شب ساعت ۲ بامداد Backup می‌گیرد (`app/workers/celery_app.py`).

## ساختار پروژه

```
backend/
  app/
    api/routes/       # FastAPI endpoints
    core/              # امنیت، JWT، رمزنگاری، دسترسی‌ها
    models/            # مدل‌های SQLAlchemy (Device, Alert, Incident, ...)
    providers/         # معماری Multi-Vendor
      base/            # Interface مشترک همه Vendorها
      mikrotik/        # پیاده‌سازی RouterOS API
    schemas/           # Pydantic I/O
    services/          # منطق کسب‌وکار: discovery, health, alert_engine, backup
    workers/           # Celery: polling دوره‌ای + alert evaluation + backup
frontend/
  static/index.html    # داشبورد سبک (بدون build step)، از طریق nginx سرو می‌شود
docker-compose.yml
.env.example
```

## معماری Multi-Vendor

هر Vendor باید `NetworkDeviceProvider` (در `providers/base/provider.py`) را پیاده‌سازی کند:
`connect`, `get_system_info`, `get_interfaces`, `get_dhcp_pools`, `get_routes`,
`get_vpn_tunnels`, `export_config`. اضافه کردن Cisco/FortiGate یعنی فقط یک پوشه
جدید کنار `mikrotik/` با همین قرارداد، بدون تغییر در باقی پلتفرم — دقیقاً طبق
بخش ۳۵ سند اولیه.

## چیزهایی که عمداً در V0.1 نیستند (نقشه راه V1 / V2)

طبق بخش ۳۶ سند اصلی، این‌ها هنوز پیاده نشده‌اند و قدم بعدی هستند:

- Config Diff، Network Map (Topology)، Security Audit
- BGP/OSPF کامل، Advanced VPN correlation
- Capacity Planning (پیش‌بینی رشد DHCP/WAN — ستون‌های لازم در DB از الان هست)
- Network Doctor (تشخیص مرحله‌به‌مرحله علت قطعی)
- Automation، Multi-Tenant، License Server، سایر Vendorها

## هشدارهای امنیتی مهم قبل از Production

- `SECRET_KEY` و `POSTGRES_PASSWORD` را در `.env` حتماً عوض کن.
- در V0.1 از `Base.metadata.create_all` برای ساخت جدول‌ها استفاده شده؛ قبل از
  Production واقعی، Alembic migration اضافه کن.
- رمز دستگاه‌ها (`api_password`) با کلید مشتق‌شده از `SECRET_KEY` رمزنگاری
  می‌شود (`app/core/crypto.py`) — تغییر `SECRET_KEY` بعد از اضافه‌کردن دستگاه‌ها
  یعنی رمزهای ذخیره‌شده دیگر decrypt نمی‌شوند.
- ارتباط با RouterOS API در V0.1 روی پورت ساده (8728) است؛ برای شبکه‌های
  حساس از API-SSL (8729) و گواهی معتبر استفاده کن.
