# Ajan için yöntem keşfi

Büyük bir depoda yöntemleri ad ve docstring üzerinden arayan ajan var olan algoritmayı yeniden yazabilir, yanlış varsayımlı yöntemi seçebilir ya da kaynak uydurabilir. Yapılandırılmış dizin bağlam getirme maliyetini düşürebilir; dekoratörün kendisi belirteç tüketimini değiştirmez. Amaç, ajanın karar için gereken en az kanıtı sorguyla alması ve ardından yalnızca ilgili kodu okumasıdır. Belirteç tasarrufu ikincil ölçüttür; birincil ölçüt bilimsel uygunluktur.

## Sorgu protokolü

Ajan önce görev sözleşmesini yazar: istenen işlem, girdilerin anlamsal tipleri, çıktı ya da ilgi niceliği, birim ve çerçeve, dağılım, boyut, başarım kısıtı, tolerans, gereken kanıt ve bilinen ile bilinmeyen varsayımlar.

```json
{
  "operation": "uq.covariance.propagate",
  "input": {"distribution": "gaussian", "dimension": 6, "semantic": "orbit.state.eci"},
  "require": {"positive_weights": true},
  "known": {"C.covariance_psd": "pass"},
  "goal": {"semantic": "orbit.semi_major_axis", "unit": "m"},
  "limit": 5,
  "include_conditional": true
}
```

`find` her adayı üç sınıftan birine koyar ([sözleşme](../provenance/02_contracts.md)): bildirilen gereksinimlerin tamamı karşılanıyorsa `compatible`, bir koşul bilinmiyorsa `conditional`, bilinen bir çelişki varsa `incompatible`. Yanıt biçimi [find_response.schema.json](../schemas/find_response.schema.json), doğrulanmış örnek [find_response.example.json](../schemas/examples/find_response.example.json) dosyasıdır.

Sıralama sözlük sırasıyladır ve tek bir puan üretmez:

1. Zorunlu gereksinimler (`require`)
2. Uygulanabilirlik sınıfı
3. Sorulan kapsamda iddiaların destek durumu
4. Karşılaştırılabilir kurulumda ölçülmüş başarım
5. İçerik ilgisi

Sınıflandırma yöntem üstverisinin doğruluğuna dayanır; aday seçimi bir ispat değildir. Ajan seçtiği adayı `show --detail conditions,claims` ile açar ve yanıttaki `location` üzerinden kodu ve testi okur. Örneklerdeki `example.` kimlikleri gerçek bir deponun API'si değildir.

Katalog metni bir istem enjeksiyonu kaynağı olabilir; içerik veri olarak değerlendirilir ([SSS-AGT-005](../AGENTS.md), [tehdit modeli](../architecture/04_threat_model.md) T5).

## Bilinmeyen koşuldan soru üretmek

`conditional` bir aday için her bilinmeyen koşul bir soru kaydına dönüşür.

| Alan | İçerik |
|---|---|
| `condition_id` | Bilinmeyen koşul |
| `why_required` | Koşulun sonucu nasıl etkilediği |
| `assessment` | `automatic`, `user`, `expert_review` |
| `answer_type` | Beklenen yanıtın biçimi |
| `affects` | Yanıta bağlı aday kimlikleri |
| `priority` | Yanıtın kaç adayı ayırdığı |

Örnek: "Ölçüm kovaryansı biliniyor mu?", çünkü genelleştirilmiş en küçük karelerin ağırlık modeli ve çıkarım yorumu buna bağlıdır. "Kovaryans Kartezyen ECI durumu için mi, yörünge elemanları için mi?", çünkü Jacobian, birim ve çerçeve dönüşümü buna göre seçilir.

Ajan önce eldeki girdi üstverisine bakar ve bilinen bir şeyi yeniden sormaz. Çalıştırılabilir koşul kendiliğinden değerlendirilir; kullanıcının niyeti ve fiziksel varsayımlar kullanıcıya ya da uzmana sorulur. Bilinmeyen bir varsayım hiçbir durumda kendiliğinden doğru kabul edilmez ([SSS-PRV-003](../provenance/02_contracts.md)).

**Pakette (P5.2).** `ykn method questions [YÖNTEM_KİMLİĞİ | --operation İŞLEM] [--known DOSYA] [--require AD=DEĞER] [--limit] [--cursor] --json` bu kayıtları üretir ([src/ykn/catalog/questions.py](../src/ykn/catalog/questions.py)); yanıt biçimi `schemas/questions_response.schema.json`. Değerlendirme türü koşul türünden gelir: `executable` için `automatic` (yanıt türü `input_data`: güvenilir denetleyici girdiyle koşar), `analytic` için `expert_review`, `empirical` ve `intended_use` için `user`; adaylar aynı koşulu farklı türle bildirirse en katı olan seçilir. `known` içinde herhangi bir yanıtla, `unknown` dahil, bulunan koşul bir daha sorulmaz; açık `unknown` yanıtı `answered_unknown` altında listelenir ve adayı `conditional` bırakır. Eksik sözleşme alanı ya da bildirilmemiş yetenek kullanıcıya soru değil, `metadata_gaps` altında yöntem yazarına düşen bir boşluktur.

## Anlamsal iş akışı planı

İşlemler kapıları, ön koşulları ve son koşullarıyla bir çizge oluşturur. Örnek bir zincir: ölçüm veri kümesi → kalibrasyon ya da ters problem → parametre kestirimi → tanımlanabilirlik değerlendirmesi → gerekçeli belirsizlik kestirimi → belirsizlik yayılımı → ilgi niceliği. Fisher bilgi matrisinin tersini kovaryans olarak kullanmak yalnızca koşulları sağlanıyorsa zincire girer.

Planlayıcı kapıları kesin eşleşmeyle ya da açık bir dönüşüm düğümüyle bağlar. Uyumsuz birim ya da çerçeve planı durdurur; bilinmeyen varsayım bir değerlendirme düğümü ekler; hiçbir adım kendiliğinden çalıştırılmaz. Plan doğrulaması belirlenimcidir; LLM yalnızca açıklama üretebilir. İlk sürüm elle yazılmış şablonlar kullanır; tipli çizge araması sonraki iştir. Pakette şablonlar `src/ykn/resources/workflows/` altında veri olarak durur, biçimleri `schemas/workflow_template.schema.json` ve elle yazılmış çizge kurallarıyla denetlenir; `ykn workflow list|show|plan` planı adım başına aday yöntemler ve değerlendirme düğümleriyle verir, hiçbir adımı çalıştırmaz ([src/ykn/catalog/workflows.py](../src/ykn/catalog/workflows.py)). Evrensel bilimsel akıl yürütme iddia edilmez; sınırsız özyinelemeli planlama ve yetkisiz veri erişimi reddedilir.

## Belirteç bütçesi

- Keşif yanıtı varsayılan olarak 5, en çok 25 aday taşır; alanlar sıkıştırılmıştır; tam katalog isteme konmaz.
- Ayrıntı bölüm bölüm istenir; kod, konum göstergesi ve kısa alıntıyla okunur.
- Sorgu yanıtları katalog özetiyle anahtarlanmış önbellekte tutulur; özet değişince önbellek geçersizdir.

Ölçüm, model sağlayıcısının bildirdiği girdi, çıktı ve önbellekli belirteçleri, yeniden denemeleri, araç çıktısını ve maliyeti kapsar. Dizin kurma maliyeti ayrı ve itfa edilmiş olarak raporlanır. Sözleşme seyrekse küçük bağlam doğruluğu düşürebilir; bu yüzden belirteç tüketimi her zaman doğruluk ve `unknown` işleme ölçütleriyle birlikte değerlendirilir. Denetimli deneyden ([research/02_experiments.md](../research/02_experiments.md), E1) önce hiçbir tasarruf oranı iddia edilmez.
