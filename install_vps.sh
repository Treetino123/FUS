#!/bin/bash
# ==============================================================================
# AUTOMATICKÝ INSTALÁTOR PRO SERVER (VPS Ubuntu / Debian) - wattino.cz
# Spustí bota 24/7/365 v Dockeru a nastaví HTTPS certifikát pro wattino.cz
# ==============================================================================
set -e

DOMAIN="wattino.cz"
EMAIL="info@wattino.eu"

echo "🚀 1/4: Aktualizace systému a instalace Dockeru + Nginx..."
apt-get update -y
apt-get install -y docker.io docker-compose nginx certbot python3-certbot-nginx

systemctl enable --now docker
systemctl enable --now nginx

echo "🐳 2/4: Sestavení a spuštění kontejneru Wattino & Treetino Lead Bot..."
docker-compose up -d --build

echo "🌐 3/4: Konfigurace Nginx reverzní proxy pro $DOMAIN..."
cat > /etc/nginx/sites-available/$DOMAIN <<EOF
server {
    listen 80;
    server_name $DOMAIN;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF

ln -sf /etc/nginx/sites-available/$DOMAIN /etc/nginx/sites-enabled/$DOMAIN
nginx -t && systemctl reload nginx

echo "🔒 4/4: Získání bezplatného SSL/HTTPS certifikátu (Let's Encrypt)..."
certbot --nginx -d $DOMAIN --non-interactive --agree-tos -m $EMAIL --redirect || echo "⚠️ Poznámka: Pro vystavení SSL certifikátu musí být DNS záznam A pro $DOMAIN již nasměrován na IP tohoto serveru."

echo "=============================================================================="
echo "✅ HOTOVO! Systém běží 24/7/365 na adrese: https://$DOMAIN"
echo "=============================================================================="
