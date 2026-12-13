# SMART GESTION — Cloud Owner Platform Deployment Guide

## 1. VPS Requirements
- Ubuntu 24.04 / Debian 12 VPS with Docker & Docker Compose, custom domain DNS (`A` record pointing to VPS IP), and ports `80`/`443` open.

## 2. Environment Configuration (`.env` in `cloud-admin/deploy/`)
Never commit `.env` or private keys:
```env
CLOUD_DOMAIN=admin.yourdomain.com
POSTGRES_USER=sg_cloud
POSTGRES_PASSWORD=<STRONG_DB_PASSWORD>
CLOUD_JWT_SECRET=<64_HEX_SECRET>
CLOUD_OWNER_PASSWORD=<STRONG_OWNER_PASSWORD>
OWNER_ED25519_PRIVATE_KEY_PEM="-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----"
```

## 3. Launch & Automated Backups
```bash
cd cloud-admin/deploy
docker compose up -d
```
- **Daily PostgreSQL Backup (cron):**
  ```bash
  0 2 * * * docker exec deploy-postgres-1 pg_dump -U sg_cloud sg_cloud | gzip > /backups/sg_cloud_$(date +\%F).sql.gz
  ```
- **Offline Customer Independence:** Customer SMART GESTION installations never require this cloud server for daily POS/accounting/LAN/Bluetooth operation; they verify `.sglic` signatures offline using the embedded Ed25519 public key.
