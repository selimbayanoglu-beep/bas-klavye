# Proje Talimatları — Bas Akor Yürüyüşü (`sarki-sozu-bul`)

## Mimari
- `index.html`: Tek dosyalık ön yüz (HTML + CSS + JS).
- `server.py`: Yerel geliştirme ve API sunucusu (varsayılan `http://127.0.0.1:8765`).
- GitHub deposu: `origin` (`https://github.com/selimbayanoglu-beep/bas-klavye.git`), ana dal `main`.
- İlişkili canlı depo: `/Users/selim/Documents/bas-akor-yuruyusu` (`https://github.com/selimbayanoglu-beep/bas-akor-yuruyusu.git`).

## Değişiklik Sonrası Zorunlu Yayınlama ve Doğrulama Akışı
1. `index.html` içindeki `<script>` bloğunu `node --check` ile sözdizimi hatasına karşı kontrol et.
2. Değişiklikleri `main` dalına commit et ve `git push origin main` ile GitHub'a yükle.
3. Güncel dosyaları VPS'e yükle ve servisi yeniden başlat:
   - `scp index.html server.py root@srv2265372.tail4f3288.ts.net:/srv/bas-akor-yuruyusu/`
   - `ssh root@srv2265372.tail4f3288.ts.net "systemctl restart bas-akor-yuruyusu"`
4. Görsel doğrulamayı **Canlı Site URL'si** üzerinden yap.

## VPS Yayınlama Bilgileri
- **SSH Host:** `root@srv2265372.tail4f3288.ts.net`
- **Sunucudaki Proje Dizini:** `/srv/bas-akor-yuruyusu/`
- **Yeniden Başlatma Komutu:** `systemctl restart bas-akor-yuruyusu`
- **Canlı Site URL'si:** `https://srv2265372.tail4f3288.ts.net/bas-akor`
