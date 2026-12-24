# Güvenlik

Bu depo ön alfa aşamasında bir Python paketi ve isteğe bağlı bir Rust çekirdeği içerir. PyPI'da yayımlanmış bir sürümü yoktur ve çalışan bir hizmet değildir. `src/`, `native/` ve `tools/` altındaki kodda ya da [tehdit modelinde](architecture/04_threat_model.md) bir açık görürseniz bildirin.

## Bildirim

Güvenlik açığını herkese açık issue olarak yazmayın. Deponun **Security** sekmesindeki "Report a vulnerability" bağlantısını kullanın. Bu bağlantı görünmüyorsa ayrıntı vermeden bir issue açıp özel iletişim isteyin.

Bildirimde etkilenen dosyayı, yeniden üretme adımlarını ve beklenen etkiyi yazın.

## Kapsam

| Kapsamda | Kapsam dışında |
|---|---|
| `src/`, `native/` ve `tools/` kodu | Bu standardı uygulayan başka depolar |
| Şemaların kabul ettiği tehlikeli girdi | SDK'nın henüz yazılmamış bölümleri |
| Tehdit modelindeki eksik ya da yanlış önlem | Üçüncü taraf bağımlılıkların kendi açıkları |

Python paketinin zorunlu bağımlılığı yoktur. Rust çekirdeğinin kilitlediği sürümler, kilit dosyası değiştiğinde ve haftada bir [RustSec](https://rustsec.org/) veritabanıyla karşılaştırılır ([iş akışı](.github/workflows/advisories.yml)). Bilinen açığın bulunmaması çekirdeğin güvenli olduğunu göstermez.
