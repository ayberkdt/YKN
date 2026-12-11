# Güvenlik

Bu depo bir tasarım paketidir; yayımlanmış bir paket ya da çalışan bir hizmet içermez. Yine de `src/` ve `tools/` altındaki kodda ya da [tehdit modelinde](architecture/04_threat_model.md) bir açık görürseniz bildirin.

## Bildirim

Güvenlik açığını herkese açık issue olarak yazmayın. Deponun **Security** sekmesindeki "Report a vulnerability" bağlantısını kullanın. Bu bağlantı görünmüyorsa ayrıntı vermeden bir issue açıp özel iletişim isteyin.

Bildirimde etkilenen dosyayı, yeniden üretme adımlarını ve beklenen etkiyi yazın.

## Kapsam

| Kapsamda | Kapsam dışında |
|---|---|
| `src/` ve `tools/` kodu | Bu standardı uygulayan başka depolar |
| Şemaların kabul ettiği tehlikeli girdi | SDK'nın henüz yazılmamış bölümleri |
| Tehdit modelindeki eksik ya da yanlış önlem | Üçüncü taraf bağımlılıkların kendi açıkları |
