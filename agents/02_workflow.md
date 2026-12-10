# Ajan iş akışı: roller, görev döngüsü, izinler

## Roller

| Rol | Sorumluluk | Yapamadığı |
|---|---|---|
| Bakımcı | Mimari ve politika | — |
| Uygulayıcı | Kod ve açık testler | Gizli değerlendirme verisine erişmek |
| Kaynak inceleyici | Kaynağı okumak, konumu ve eşlemeyi doğrulamak | Okumadığı kaynağı okunmuş göstermek |
| Sayısal inceleyici | Bağımsız türetim, kararlılık, test niteliği | Beklenen değeri uygulamadan almak |
| Değerlendirici | Gizli oracle ve kıyaslama | Altın yanıtı uygulayıcıya vermek |
| Sürüm inceleyici | Çıktı, güvenlik ve kanıt denetimi | Kendi ürettiği kanıtı onaylamak |

Roller insan ya da ajan olabilir. Bağımsızlık ajan sayısının değil sürecin özelliğidir: ayrı bilgi, ayrı izin ve ayrı çıktı gerektirir. Aynı modelin iki örneği ortak hata taşıyabilir; bu risk inceleme kaydına yazılır ve tek başına `independently_reviewed` güven düzeyini karşılamaz ([SSS-AGT-004](../AGENTS.md)).

## Görev döngüsü

1. **Kabul.** Görev kimliği, istenen sonuç, kapsam, depo sürümü, ilgili kayıtlar ve ADR'ler.
2. **Keşif.** Katalog sorgusu ve kod doğrulaması; var olan yöntemlerin ve kaynakların envanteri; alternatiflerin kaydı ([SSS-AGT-002](../AGENTS.md)).
3. **Bilimsel tasarım.** Türetim, varsayımlar, sayısal riskler, dış oracle. Kabul eşikleri bu adımda, ayar yapılmadan önce yazılır.
4. **Plan.** Küçük commit'ler, dosyalar, testler, geçiş, bağımlılık etkisi. Belirsiz araştırma işinde hipotez ve aranacak karşı örnekler önceden kaydedilir.
5. **Uygulama.** Saf çekirdek, API sözleşmesi, üstveri, docstring, bağımsız birim testleri.
6. **Doğrulama.** Gerçek test çıktısı, lint, tip, mimari, paket ve kaynak politikası. Atlanan testten iddia çıkarılmaz.
7. **İnceleme.** Kaynak eşlemesi, varsayımlar, kod davranışı, oracle bağımsızlığı ve kanıt durumu üretenden ayrı biri tarafından denetlenir; kusur düzeltilir ya da iddia küçültülür.
8. **Teslim.** Rapor ([SSS-AGT-003](../AGENTS.md)); yetki verilmişse commit listesi. Otomatik sürüm ya da `push` yok.

## Bağlam disiplini

Başlangıç bağlamı [AGENTS.md](../AGENTS.md), geçerli faz, göreve karşılık gelen belgeler, görev sözleşmesi ve sıkıştırılmış katalog yanıtından oluşur. Bağlam kesin commit'i ve kapsamı içerir; deponun tamamı isteme dökülmez.

- Ajan kendi önceki açıklamasına değil, test kaydına ve kaynak kaydına başvurur.
- Kıyaslama görüldükten sonra kabul ölçütü değiştirilirse bu bir protokol revizyonudur: belgelenir ve yeni bir değerlendirme koşusu gerektirir.
- Arama ve okuma gibi dar işler daha küçük bir modele, tasarım ve inceleme işleri daha güçlü modele verilebilir; hangi modelin hangi adımı yaptığı görev kaydına yazılır.

## İzin sınırları

| Kaynak | Varsayılan izin |
|---|---|
| Atanmış çalışma ağacı | Okuma ve yazma |
| Katalog ve üstveri | Salt okuma |
| Ağ | Kapalı; DOI çözümlemesi izinli alan adlarıyla ve açık istekle |
| Kimlik bilgileri | İstemde ve kayıtta bulunmaz |
| Gizli veri ve değerlendirme hizmeti | Ayrı dosya sistemi ya da korumalı ortam; yalnızca değerlendirici |
| LLM'in önerdiği kod | Korumalı ortam ya da inceleme olmadan çalıştırılmaz |

Değerlendirici yalnızca toplu ölçütleri ve izin verilen tanıları döndürür. Uygulayıcı gizli yanıtı okumaz, çıktı ve kayıtlardan çıkarmaya çalışmaz ve kilitli görevlerle ayar yapmaz. Güvenilmeyen dosya karantinaya alınır.

## Tamamlanma tanımı

| Tür | Tamamlanmış sayılması için |
|---|---|
| Kod özelliği | Kabul testi geçer; üstveri ve belge uyuşur; yeni mimari ihlali yok; paketleme değiştiyse temiz kurulum geçer; bilinen riskler yazılı |
| Bilimsel iddia | Bildirilen kapsamda gereken kanıt `supported` üretir |
| Araştırma iddiası | Bağımsız deney ve literatür karşılaştırması |

Her görev izlenebilir bir inceleme kaydı bırakır. Durum bildirimi için dört sözcük kullanılır: `implemented`, `verified in scope`, `not validated`, `pending`.
