import os
import sys
import subprocess
import smtplib
import shutil
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

# .env dosyasını yükle (varsa)
def load_env_file(env_path=".env"):
    """Basit .env dosyası parser'ı"""
    if os.path.exists(env_path):
        with open(env_path, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    os.environ.setdefault(key, value)

# Script'in bulunduğu dizindeki .env dosyasını yükle
script_dir = os.path.dirname(os.path.abspath(__file__))
load_env_file(os.path.join(script_dir, ".env"))

# --- AYARLAR (Environment Variable'lardan okunur) ---
DOMAIN = os.environ.get("MAILCOW_DOMAIN", "")
MAILCOW_PATH = os.environ.get("MAILCOW_PATH", "/opt/mailcow-dockerized")
CLOUDFLARE_API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "")
SMTP_SERVER = os.environ.get("SMTP_SERVER", "127.0.0.1")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "25"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_USE_TLS = os.environ.get("SMTP_USE_TLS", "false").lower() == "true"
TO_EMAIL = os.environ.get("TO_EMAIL", "")
CERTBOT_EMAIL = os.environ.get("CERTBOT_EMAIL", "")

def run_command(command):
    """Kabuk komutlarını çalıştırır ve çıktıyı döner."""
    try:
        result = subprocess.run(command, shell=True, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        # stdout ve stderr'i birleştir
        combined_output = result.stdout + result.stderr
        return True, combined_output
    except subprocess.CalledProcessError as e:
        # Hata durumunda stdout ve stderr'i birleştir
        combined_error = (e.stdout or "") + (e.stderr or "")
        return False, combined_error

def split_fullchain(fullchain_path):
    """Fullchain dosyasını 'Certificate' ve 'Chain' olarak ayırır."""
    with open(fullchain_path, 'r') as f:
        content = f.read()
    
    # Sertifikalar "-----BEGIN CERTIFICATE-----" ile başlar.
    # İlk blok asıl sertifika, geri kalanlar zincirdir.
    parts = content.split("-----BEGIN CERTIFICATE-----")
    
    # parts[0] boştur çünkü dosya BEGIN ile başlar.
    # parts[1] -> Ana Sertifika (Başına header eklemeliyiz)
    # parts[2...] -> Zincir (Chain)
    
    cert_body = "-----BEGIN CERTIFICATE-----" + parts[1]
    
    chain_body = ""
    for p in parts[2:]:
        if p.strip():
            chain_body += "-----BEGIN CERTIFICATE-----" + p
            
    return cert_body, chain_body

def save_backup_and_print(subject, body, cert_dir=None):
    """Mail hatasında sertifikayı ekrana basar ve tarihli klasöre kaydeder."""
    print("\n" + "=" * 60)
    print("E-POSTA GÖNDERİLEMEDİ! İÇERİK EKRANA YAZDIRILIYOR:")
    print("=" * 60)
    print(body)
    print("=" * 60 + "\n")

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    backup_path = os.path.join(script_dir, "ssl_backups", timestamp)
    
    try:
        os.makedirs(backup_path, exist_ok=True)
        report_file = os.path.join(backup_path, "sertifika_raporu.txt")
        with open(report_file, "w", encoding="utf-8") as f:
            f.write(f"Konu: {subject}\nTarih: {datetime.now()}\n\n{body}\n")
        
        # Sertifika dosyaları varsa klasöre kopyala
        if cert_dir and os.path.exists(cert_dir):
            for file_name in os.listdir(cert_dir):
                src_file = os.path.join(cert_dir, file_name)
                if os.path.isfile(src_file):
                    shutil.copy2(src_file, backup_path)
        
        print(f"Yedek klasörü oluşturuldu ve kaydedildi: {backup_path}")
    except Exception as e:
        print(f"Yedek klasörü oluşturma hatası: {e}")

def send_email_report(subject, body, cert_dir=None):
    """Sonucu e-posta atar."""
    # Gönderen adres: SMTP_USER varsa onu kullan, yoksa TO_EMAIL kullan
    from_email = SMTP_USER if SMTP_USER else TO_EMAIL
    
    msg = MIMEMultipart()
    msg['From'] = from_email
    msg['To'] = TO_EMAIL
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))

    try:
        print(f"SMTP sunucusu: {SMTP_SERVER}:{SMTP_PORT}")
        # TLS/SSL portları için uygun bağlantı türü seç
        if SMTP_PORT == 465:
            # SSL portu
            server = smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT)
        else:
            # Standart SMTP
            server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
            # TLS kullanılıyorsa başlat
            if SMTP_USE_TLS or SMTP_PORT == 587:
                server.starttls()
        
        # Kullanıcı adı ve şifre varsa giriş yap (sunucu destekliyorsa)
        if SMTP_USER and SMTP_PASSWORD:
            try:
                server.login(SMTP_USER, SMTP_PASSWORD)
            except (smtplib.SMTPNotSupportedError, smtplib.SMTPAuthenticationError) as e:
                # Sunucu AUTH desteklemiyorsa veya kimlik doğrulama başarısızsa devam et
                print(f"SMTP AUTH uyarısı (devam ediliyor): {e}")
            except Exception as e:
                # Diğer login hatalarını da yakala
                if "AUTH" in str(e) or "authentication" in str(e).lower():
                    print(f"SMTP AUTH uyarısı (devam ediliyor): {e}")
                else:
                    raise
        
        server.sendmail(from_email, TO_EMAIL, msg.as_string())
        server.quit()
        print("E-posta gönderildi.")
    except Exception as e:
        error_msg = f"E-posta gönderme hatası: {e}"
        if SMTP_SERVER == "127.0.0.1" or SMTP_SERVER == "localhost":
            error_msg += "\n\nNOT: Yerel SMTP kullanıyorsunuz. Dış SMTP kullanmak için .env dosyasına SMTP_SERVER, SMTP_PORT, SMTP_USER, SMTP_PASSWORD ekleyin."
        print(error_msg)
        save_backup_and_print(subject, body, cert_dir)

def validate_env():
    """Zorunlu environment variable'ları kontrol eder."""
    required_vars = {
        "MAILCOW_DOMAIN": DOMAIN,
        "CLOUDFLARE_API_TOKEN": CLOUDFLARE_API_TOKEN,
        "TO_EMAIL": TO_EMAIL,
        "CERTBOT_EMAIL": CERTBOT_EMAIL
    }
    
    missing_vars = [var for var, value in required_vars.items() if not value]
    
    if missing_vars:
        error_msg = f"Eksik environment variable'lar:\n"
        error_msg += "\n".join([f"  - {var}" for var in missing_vars])
        error_msg += "\n\nLütfen .env dosyasına veya environment variable olarak ekleyin."
        error_msg += "\nÖrnek: cp .env.example .env"
        print(f"HATA: {error_msg}")
        return False, error_msg
    
    return True, None

def main():
    print(f"--- {datetime.now()} SSL Yenileme Başlıyor ---")
    
    force_renewal = "--force" in sys.argv or os.environ.get("FORCE_RENEWAL", "false").lower() == "true"
    if force_renewal:
        print("Zorla yenileme modu (--force) aktif.")
    
    # Environment variable kontrolü
    is_valid, error_msg = validate_env()
    if not is_valid:
        print("\nScript çalıştırılamadı. Lütfen eksik ayarları tamamlayın.")
        return
    
    # Geçici Cloudflare credentials dosyası oluştur
    tmp_credentials_path = "/tmp/cloudflare_credentials.ini"
    
    # Certbot için yazılabilir dizinler (root değilse)
    certbot_config_dir = os.environ.get("CERTBOT_CONFIG_DIR", "/etc/letsencrypt")
    certbot_work_dir = os.environ.get("CERTBOT_WORK_DIR", "/var/lib/letsencrypt")
    certbot_logs_dir = os.environ.get("CERTBOT_LOGS_DIR", "/var/log/letsencrypt")
    
    # Root değilse geçici dizinler kullan
    if os.geteuid() != 0:
        user_home = os.path.expanduser("~")
        certbot_config_dir = os.path.join(user_home, ".config/letsencrypt")
        certbot_work_dir = os.path.join(user_home, ".local/share/letsencrypt")
        certbot_logs_dir = os.path.join(user_home, ".local/log/letsencrypt")
        
        # Dizinleri oluştur
        for dir_path in [certbot_config_dir, certbot_work_dir, certbot_logs_dir]:
            os.makedirs(dir_path, exist_ok=True)
    
    try:
        with open(tmp_credentials_path, 'w') as f:
            f.write(f"dns_cloudflare_api_token = {CLOUDFLARE_API_TOKEN}\n")
        os.chmod(tmp_credentials_path, 0o600)
        
        # 1. Certbot ile Sertifikayı Al (DNS Challenge)
        renewal_flag = "--force-renewal" if force_renewal else "--keep-until-expiring"
        certbot_cmd = (
            f"certbot certonly --dns-cloudflare "
            f"--dns-cloudflare-credentials {tmp_credentials_path} "
            f"-d {DOMAIN} "
            f"--non-interactive --agree-tos --email {CERTBOT_EMAIL} "
            f"--config-dir {certbot_config_dir} "
            f"--work-dir {certbot_work_dir} "
            f"--logs-dir {certbot_logs_dir} "
            f"{renewal_flag}" 
        )
        
        success, output = run_command(certbot_cmd)
    finally:
        # Geçici dosyayı temizle
        if os.path.exists(tmp_credentials_path):
            os.unlink(tmp_credentials_path)
    
    if not success:
        print("Certbot hatası!")
        send_email_report(f"HATA: {DOMAIN} SSL Yenilenemedi", f"Log:\n{output}")
        return

    if not force_renewal and "Certificate not yet due for renewal" in output:
        print("Sertifika süresi henüz dolmamış, işlem yapılmadı.")
        return

    print("Sertifika başarıyla alındı/yenilendi.")

    # 2. Dosyaları Mailcow'a Kopyala
    # Certbot dizin yolunu belirle (root değilse özel dizin kullanılır)
    if os.geteuid() != 0:
        certbot_config_dir = os.path.join(os.path.expanduser("~"), ".config/letsencrypt")
    else:
        certbot_config_dir = "/etc/letsencrypt"
    
    le_path = f"{certbot_config_dir}/live/{DOMAIN}"
    mc_ssl_path = f"{MAILCOW_PATH}/data/assets/ssl"

    try:
        # Dosya varlığı kontrolü
        fullchain_path = f"{le_path}/fullchain.pem"
        privkey_path = f"{le_path}/privkey.pem"
        
        if not os.path.exists(fullchain_path):
            raise FileNotFoundError(f"Sertifika dosyası bulunamadı: {fullchain_path}")
        if not os.path.exists(privkey_path):
            raise FileNotFoundError(f"Özel anahtar dosyası bulunamadı: {privkey_path}")
        
        # Hedef dizin yoksa oluştur
        os.makedirs(mc_ssl_path, exist_ok=True)
        
        # Fullchain -> cert.pem
        with open(fullchain_path, 'r') as src, open(f"{mc_ssl_path}/cert.pem", 'w') as dst:
            dst.write(src.read())
        
        # Privkey -> key.pem
        with open(privkey_path, 'r') as src, open(f"{mc_ssl_path}/key.pem", 'w') as dst:
            dst.write(src.read())
            
        print("Dosyalar kopyalandı.")
        
        # 3. Mailcow Servislerini Yeniden Başlat
        restart_cmd = f"cd {MAILCOW_PATH} && docker compose restart nginx-mailcow postfix-mailcow dovecot-mailcow"
        restart_success, restart_output = run_command(restart_cmd)
        if not restart_success:
            raise Exception(f"Mailcow servisleri yeniden başlatılamadı: {restart_output}")
        print("Mailcow servisleri yeniden başlatıldı.")
        print("Servislerin hazır olması için 10 saniye bekleniyor...")
        time.sleep(10)

        # 4. Dosya İçeriklerini Oku ve Hazırla
        with open(f"{le_path}/privkey.pem", 'r') as f:
            private_key = f.read()
        
        cert_only, chain_only = split_fullchain(f"{le_path}/fullchain.pem")

        # 5. E-posta Hazırla
        email_body = f"""
Merhaba,

{DOMAIN} için SSL sertifikası başarıyla yenilendi ve Mailcow'a uygulandı.

Manuel yükleme yapman için gerekli kodlar aşağıdadır:

-------------------------------------------------------
1. KUTU: ÖZEL ANAHTAR (Private Key)
-------------------------------------------------------
{private_key}

-------------------------------------------------------
2. KUTU: SERTİFİKA (Certificate)
-------------------------------------------------------
{cert_only}

-------------------------------------------------------
3. KUTU: SERTİFİKA ZİNCİRİ (Certificate Chain)
-------------------------------------------------------
{chain_only}

-------------------------------------------------------
İşlem Tarihi: {datetime.now()}
"""
        send_email_report(f"BAŞARILI: {DOMAIN} SSL Kodları", email_body, cert_dir=le_path)

    except Exception as e:
        print(f"Dosya kopyalama veya mail hatası: {e}")
        send_email_report(f"HATA: {DOMAIN} Dosya İşlemleri", str(e))

if __name__ == "__main__":
    main()
