#!/usr/bin/env bash
#
# Network Health Platform — One-command installer
#
# Usage (on a fresh Ubuntu server, as root or a sudo user):
#
#   curl -fsSL https://raw.githubusercontent.com/<user>/<repo>/main/scripts/install.sh | bash -s -- https://github.com/<user>/<repo>.git
#
# or, if you already cloned the repo:
#
#   bash scripts/install.sh
#
set -euo pipefail

REPO_URL="${1:-}"
INSTALL_DIR="${INSTALL_DIR:-/opt/network-platform}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@company.local}"

log()  { echo -e "\033[1;34m[install]\033[0m $*"; }
warn() { echo -e "\033[1;33m[warn]\033[0m $*"; }
err()  { echo -e "\033[1;31m[error]\033[0m $*" >&2; }

require_root_or_sudo() {
  if [ "$(id -u)" -ne 0 ] && ! command -v sudo >/dev/null 2>&1; then
    err "این اسکریپت باید با root یا کاربری با دسترسی sudo اجرا شود."
    exit 1
  fi
}

as_root() {
  if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo "$@"; fi
}

install_docker_if_missing() {
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    log "Docker از قبل نصب است، رد شدن از این مرحله."
    return
  fi
  log "در حال نصب Docker..."
  as_root apt-get update -y
  as_root apt-get install -y ca-certificates curl gnupg
  as_root install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | as_root gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  as_root chmod a+r /etc/apt/keyrings/docker.gpg
  ARCH="$(dpkg --print-architecture)"
  CODENAME="$(. /etc/os-release && echo "$VERSION_CODENAME")"
  echo "deb [arch=${ARCH} signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu ${CODENAME} stable" \
    | as_root tee /etc/apt/sources.list.d/docker.list > /dev/null
  as_root apt-get update -y
  as_root apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  log "Docker نصب شد."
}

clone_or_update_repo() {
  if [ -d "$INSTALL_DIR/.git" ]; then
    log "پروژه از قبل در $INSTALL_DIR وجود دارد، در حال به‌روزرسانی..."
    (cd "$INSTALL_DIR" && as_root git pull)
  else
    if [ -z "$REPO_URL" ]; then
      if [ -f "./docker-compose.yml" ]; then
        log "اجرای محلی تشخیص داده شد، از دایرکتوری فعلی استفاده می‌شود."
        INSTALL_DIR="$(pwd)"
        return
      fi
      err "آدرس ریپازیتوری داده نشده. مثال: bash install.sh https://github.com/<user>/<repo>.git"
      exit 1
    fi
    log "در حال clone کردن $REPO_URL به $INSTALL_DIR ..."
    as_root git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
    as_root chown -R "$(id -u)":"$(id -g)" "$INSTALL_DIR" || true
  fi
}

random_secret() { openssl rand -hex 24; }

setup_env() {
  cd "$INSTALL_DIR"
  if [ -f ".env" ]; then
    log ".env از قبل وجود دارد، دست‌نخورده باقی می‌ماند."
    return
  fi
  log "در حال ساخت .env با مقادیر امن تصادفی..."
  cp .env.example .env
  local secret_key db_pass
  secret_key="$(random_secret)"
  db_pass="$(random_secret)"
  sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${secret_key}|" .env
  sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${db_pass}|" .env
  sed -i "s|^DATABASE_URL=.*|DATABASE_URL=postgresql://netplatform:${db_pass}@postgres:5432/netplatform|" .env
}

start_stack() {
  cd "$INSTALL_DIR"
  log "در حال build و اجرای سرویس‌ها (ممکن است چند دقیقه طول بکشد)..."
  if command -v sudo >/dev/null 2>&1 && [ "$(id -u)" -ne 0 ]; then
    sudo docker compose up -d --build
  else
    docker compose up -d --build
  fi
}

wait_for_backend() {
  log "در انتظار آماده شدن backend..."
  for _ in $(seq 1 60); do
    if curl -fsS "http://localhost:8000/api/health" >/dev/null 2>&1; then
      log "Backend آماده است."
      return 0
    fi
    sleep 3
  done
  err "Backend در زمان مورد انتظار بالا نیامد. لاگ‌ها را بررسی کنید: docker compose logs backend"
  exit 1
}

bootstrap_admin() {
  local admin_pass
  admin_pass="$(openssl rand -base64 12)"

  local http_code
  http_code=$(curl -s -o /tmp/bootstrap_response.json -w "%{http_code}" \
    -X POST "http://localhost:8000/api/auth/bootstrap" \
    -H "Content-Type: application/json" \
    -d "{\"email\":\"${ADMIN_EMAIL}\",\"password\":\"${admin_pass}\",\"full_name\":\"Admin\"}")

  if [ "$http_code" = "200" ]; then
    echo ""
    echo "=================================================================="
    echo " نصب با موفقیت انجام شد"
    echo "=================================================================="
    echo " داشبورد:      http://$(hostname -I | awk '{print $1}'):8080"
    echo " ایمیل ادمین:   ${ADMIN_EMAIL}"
    echo " رمز ادمین:     ${admin_pass}"
    echo ""
    echo " این رمز را همین حالا جایی امن ذخیره کن — دوباره نمایش داده نمی‌شود."
    echo "=================================================================="
  elif [ "$http_code" = "400" ]; then
    warn "به نظر می‌رسد ادمین قبلاً ساخته شده؛ از رمز قبلی خود استفاده کن."
  else
    err "ساخت کاربر ادمین ناموفق بود (HTTP ${http_code}). پاسخ سرور:"
    cat /tmp/bootstrap_response.json 2>/dev/null || true
    exit 1
  fi
}

main() {
  require_root_or_sudo
  install_docker_if_missing
  clone_or_update_repo
  setup_env
  start_stack
  wait_for_backend
  bootstrap_admin
}

main "$@"
