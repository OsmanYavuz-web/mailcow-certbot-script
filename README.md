# Mailcow SSL Sertifika Yenileme Scripti

Mailcow sunucusu için Let's Encrypt SSL sertifikasını Cloudflare DNS-01 challenge yöntemiyle otomatik olarak yenileyen Python scripti.

## Özellikler

- ✅ Cloudflare DNS API ile otomatik DNS doğrulaması
- ✅ Sertifikayı Mailcow'a otomatik kopyalama
- ✅ Mailcow servislerini otomatik yeniden başlatma
- ✅ Sertifika kodlarını e-posta ile gönderme (CloudPanel için hazır format)
- ✅ E-posta hatasında sertifikayı terminale basma ve `ssl_backups/` altına tarihli klasöre yedekleme
- ✅ Süresi dolmamış sertifikaları zorla yenileme desteği (`--force`)
- ✅ Environment variable desteği (.env dosyası)

## Gereksinimler

- Python 3.x
- Certbot ve Cloudflare DNS eklentisi
- Mailcow kurulumu
- Cloudflare API Token (Edit Zone DNS yetkisi)

## Kurulum

### 0. Script'i İndir

**Git ile Clone Etme:**
```bash
git clone https://github.com/OsmanYavuz-web/mailcow-certbot-script.git
cd mailcow-certbot-script
```

### 1. Certbot Cloudflare Eklentisini Kur

```bash
sudo apt update
sudo apt install python3-certbot-dns-cloudflare -y
```

### 2. Cloudflare API Token Oluştur

1. Cloudflare Dashboard > API Tokens > Create Token
2. "Edit Zone DNS" yetkisi ver
3. Token'ı kopyala

### 3. Script'i Yapılandır

```bash
# .env dosyasını oluştur
cp .env.example .env

# Ayarları düzenle
nano .env
```

**Zorunlu Ayarlar:**
- `MAILCOW_DOMAIN`: Mailcow domain adresi (örn: mail.example.com)
- `CLOUDFLARE_API_TOKEN`: Cloudflare API token
- `TO_EMAIL`: Bildirim alacak e-posta adresi
- `CERTBOT_EMAIL`: Let's Encrypt için e-posta adresi

**Opsiyonel Ayarlar:**
- `MAILCOW_PATH`: Mailcow kurulum yolu (varsayılan: `/opt/mailcow-dockerized`)
- `SMTP_SERVER`: SMTP sunucu adresi (varsayılan: `127.0.0.1`)
- `SMTP_PORT`: SMTP port (varsayılan: `25`, TLS için `587`, SSL için `465`)
- `SMTP_USER`: SMTP kullanıcı adı (dış SMTP için gerekli, gönderen adres olarak kullanılır)
- `SMTP_PASSWORD`: SMTP şifresi (dış SMTP için gerekli)
- `SMTP_USE_TLS`: TLS kullan (varsayılan: `false`, port 587 için `true` yapın)
- `FORCE_RENEWAL`: Süresi dolmamış sertifikayı zorla yenile (varsayılan: `false`)

**Not:** `SMTP_USER` ayarlandığında gönderen adres (`FROM`) olarak kullanılır. Ayarlanmazsa `TO_EMAIL` kullanılır.

### 4. Script'i Çalıştırma İzni Ver

```bash
chmod +x mailcow-certbot-script.py
```

## Kullanım

### Normal Çalıştırma

Sadece süresi dolmak üzere olan sertifikayı yeniler:

```bash
python3 mailcow-certbot-script.py
```

### Zorla Yenileme (--force)

Sertifika süresi henüz dolmamış olsa bile yeniden oluşturmak için:

```bash
python3 mailcow-certbot-script.py --force
```

*(veya `.env` dosyasında `FORCE_RENEWAL=true` yapabilirsiniz)*

### Otomatik Çalıştırma (Cron)

Script varsayılan olarak `--keep-until-expiring` parametresi kullandığı için gereksiz yenileme yapmaz. Aşağıdaki seçeneklerden birini kullan:

**Önerilen: Her gün gece kontrol** (En güvenli)

```bash
crontab -e
```

Şu satırı ekle:

```bash
0 3 * * * /usr/bin/python3 /root/mailcow-certbot-script.py >> /var/log/ssl_renew.log 2>&1
```

**Alternatif: Haftada bir (Pazar gecesi)**

```bash
0 3 * * 0 /usr/bin/python3 /root/mailcow-certbot-script.py >> /var/log/ssl_renew.log 2>&1
```

**Not:** Script yolu ve Python yolu kendi sistemine göre düzenle. Script sadece gerektiğinde sertifikayı yeniler.

## Çalışma Mantığı

1. Script başlangıçta `.env` dosyasından ayarları okur
2. Zorunlu environment variable'ları kontrol eder
3. Cloudflare API ile DNS TXT kaydı oluşturur
4. Certbot ile SSL sertifikasını alır/yeniler
5. Sertifikayı Mailcow dizinine kopyalar
6. Mailcow servislerini yeniden başlatır
7. Sertifika kodlarını e-posta ile gönderir
8. E-posta gönderilemezse sertifika bilgilerini terminale basar ve `ssl_backups/` altında tarihli bir klasöre kopyalar

## Sorun Giderme

### "Eksik environment variable'lar" Hatası

`.env` dosyasını kontrol et ve tüm zorunlu değişkenlerin doldurulduğundan emin ol.

### "Cloudflare Token Bulunamadı" Hatası

Cloudflare API token'ının doğru olduğundan ve "Edit Zone DNS" yetkisine sahip olduğundan emin ol.

### "Certificate not yet due for renewal"

Bu normal bir mesajdır. Sertifika süresi henüz dolmamışsa işlem yapılmaz. Yenilemeye zorlamak için `--force` parametresini kullanın.

### "Recipient address rejected" veya E-posta Gönderme Hatası

Mailcow'un yerel SMTP sunucusu kullanıyorsanız, `TO_EMAIL` adresinin Mailcow'da kayıtlı olması gerekir. E-posta gitmese bile sertifikalar ekrana basılır ve `ssl_backups/<tarih>/` altına yedeklenir.

Dış SMTP kullanmak için `.env` dosyasına şunları ekleyin:

```bash
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_USE_TLS=true
```

**Gmail için:** Uygulama şifresi kullanın (2FA aktifse gerekli)
**Port 587:** TLS kullanır (`SMTP_USE_TLS=true`)
**Port 465:** SSL kullanır (otomatik algılanır)

## Notlar

- Sertifikalar 90 gün geçerlidir
- Normal modda script sadece süresi dolmak üzere olan sertifikaları yeniler
