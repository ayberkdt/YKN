# ADR-0011 Bağlı projeler, ortak not biçimi ve doğrulama sınırı

Durum · Yerel uygulama. [ADR-0010](ADR-0010-native-workspace.md) üzerindeki
genişletme SQLite şema 1 ve mevcut arşivlerin özetlerini korur.

Kimlikler çalışma alanında tekildir. Farklı projelerde aynı kısa ada ihtiyaç
varsa proje önekli kimlik seçilir. Başka bir projeye giden bağlantıda hedef
proje ve sabit revizyon açıkça verilir. Kabul işlemi gerçek hedefi denetler.
Bilimsel destek ve karşı kanıt aynı projede kalır. Sorgu kökü yereldir.
Ek projeler çağrı başına seçilir. Bu filtre tek sahipli depoda veri yönetimi
içindir. Farklı yetki alanları ayrı depolarda tutulur.

Markdown notlarının ayrıştırıcısı ve doğrulayıcısı Python SDK'dır. Native
pakette SDK notlarını okumak için SDK kurulu olmalıdır. Rust yalnızca
notun kayıpsız başlığıyla bağlantılarını saklar. Dosya tabanlı notlar için
yetkili Git geçmişi değişmez. Kabul edilmiş kayıtlar aynı not sözleşmesinin
belirli bir işlemdeki görünümüdür.

Bilimsel kanıt biçimleri ayrı ayrı denetlenir. Okuma sırasında bir dosyadan
komut üretilmez. Lean işi güvenilen depo kaynağını sabitlenmiş araç zinciriyle
derler. Makbuzların kapsamı yerel beyandır. Üretim güveni kazandırmaz.

Model bütçesi için çağıran sayım işlevini veya yerel tokenizer JSON dosyasını
sağlar. İkinci yol için isteğe bağlı Hugging Face tokenizers kullanılır.
Model ve dosya indirilmez. Sınır yalnızca döndürülen metnin kendisini kapsar.
Model sohbet şablonu ve sistem iletilerinin bütçesi çağırana aittir.
