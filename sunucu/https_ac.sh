#!/bin/bash
# Sayfayı https ile de açar (mikrofon için gerekli). http://IP aynen çalışmaya devam eder.
# Sunucu her açıldığında kendiliğinden çalışır: IP değiştiyse yeni sertifika alır.
set -u
[ "$(id -u)" = 0 ] || { echo "Başına sudo yazarak çalıştır."; exit 1; }

BILET=$(curl -fsS -m 5 -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
IP=$(curl -fsS -m 5 -H "X-aws-ec2-metadata-token: $BILET" http://169.254.169.254/latest/meta-data/public-ipv4)
[[ "$IP" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "Sunucunun IP adresi bulunamadı."; exit 1; }
echo "Sunucunun IP adresi: $IP"

if [ ! -x /snap/bin/certbot ]; then
    echo "Certbot kuruluyor, bir iki dakika sürebilir..."
    snap install --classic certbot || { echo "Certbot kurulamadı."; exit 1; }
fi

SERT=/etc/letsencrypt/live/$IP
# Sertifika yoksa ya da iki günden az kaldıysa yenisini al
if ! openssl x509 -checkend 172800 -noout -in "$SERT/fullchain.pem" >/dev/null 2>&1; then
    echo "Sertifika alınıyor, sayfa birkaç saniye kapalı kalacak..."
    systemctl stop apache2
    /snap/bin/certbot certonly --standalone --non-interactive --agree-tos --register-unsafely-without-email \
        --preferred-profile shortlived --force-renewal --cert-name "$IP" --ip-address "$IP"
    SONUC=$?
    systemctl start apache2
    if [ $SONUC -ne 0 ] || [ ! -f "$SERT/fullchain.pem" ]; then
        echo "Sertifika alınamadı. http://$IP eskisi gibi çalışıyor."; exit 1
    fi
fi

cat > /etc/apache2/sites-available/yzo205-https.conf <<AYAR
<VirtualHost *:443>
    ServerName $IP
    SSLEngine on
    SSLCertificateFile $SERT/fullchain.pem
    SSLCertificateKeyFile $SERT/privkey.pem
    ProxyPreserveHost On
    ProxyTimeout 600
    ProxyPass / http://127.0.0.1:8501/ upgrade=websocket
    ProxyPassReverse / http://127.0.0.1:8501/
</VirtualHost>
AYAR
a2enmod -q ssl proxy proxy_http proxy_wstunnel >/dev/null
a2ensite -q yzo205-https >/dev/null
if ! apache2ctl configtest 2>/tmp/apache-hata; then
    cat /tmp/apache-hata; a2dissite -q yzo205-https >/dev/null; systemctl restart apache2
    echo "Ayar tutmadı, geri aldım. http://$IP eskisi gibi çalışıyor."; exit 1
fi
systemctl restart apache2

# Sunucu her açıldığında tekrar çalışsın
if [ "$(readlink -f "$0")" != /usr/local/bin/yzo205-https ]; then
    install -m 755 "$0" /usr/local/bin/yzo205-https
    cat > /etc/systemd/system/yzo205-https.service <<'AYAR'
[Unit]
Description=YZO 205 bot icin https sertifikasi
Wants=network-online.target
After=network-online.target snapd.service apache2.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/yzo205-https
Restart=on-failure
RestartSec=60

[Install]
WantedBy=multi-user.target
AYAR
    systemctl daemon-reload
    systemctl enable -q yzo205-https
fi
echo
echo "TAMAM: https://$IP"
