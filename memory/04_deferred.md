# Ertelenenler ve açılma koşulları

12 Aralık 2026 güncellemesi. [ADR-0010](../decisions/ADR-0010-native-workspace.md) ile
[Rust çalışma alanı](../native/README.md) açıldı. Aşağıdaki dil koşulu yalnızca
mevcut Python not komutlarının yeniden yazılmasına uygulanır.

Aşağıdaki teknikler 10 Aralık 2026 tarihli "Scientific Memory Infrastructure" tasarım paketinde ayrıntılı anlatılmıştı. Hiçbiri reddedilmedi; her biri ölçülen bir ihtiyaca bağlandı. Bu belge neyin neden beklediğini ve hangi ölçümle açılacağını söyler. Koşulu sağlanmadan bunlardan biri için kod yazılmaz.

| Teknik | Açılma koşulu | Açılırsa ilk adım |
|---|---|---|
| Yerel dil çekirdeği (Rust ya da C++) | Gerçek notlarla ölçülen bir sorgu hedefini aşıyor ve darboğaz Python döngüsünde | Tek sıcak yol için bağlayıcı; geri kalanı Python |
| Sıkıştırılmış çizge (CSR) ve anlık görüntü | Dayanak sorgusu SQL dizinleriyle hedefi aşıyor | SQL sonucu başvuru alınarak fark testi |
| Yaklaşık en yakın komşu, gömme vektörleri | Tam metin araması gerçek sorularda adayı kaçırıyor | Küçük kesin tarama; yaklaşık dizin ancak ondan sonra |
| Kişiselleştirilmiş PageRank ve çizge etkinleştirme | Sınırlı genişlik taraması çok adımlı sorularda yetmiyor | Küçük çizgede kesin hesapla karşılaştırma |
| Artımlı Datalog ya da veri akışı | Etki hesabı tam yeniden hesaplamayla hedefi aşıyor | Tam yeniden hesaplama başvuru alınır |
| Yalıtılmış koşu işçileri, araç kaydı | Koşuların bellekten başlatılması isteniyor | Koşu bildirimi ve çıktı özeti; çalıştırma yok |
| Çok kullanıcılı yetkilendirme, paylaşımlı hizmet | İkinci bir kişi aynı belleğe yazıyor | Git'in kendi erişim denetimi |
| Biçimsel ispat (Lean) | Bir `result` notunun türetimi cebirin ötesine geçiyor ve makineyle denetlenmek isteniyor | Tek teorem; not ile teorem ifadesinin eşlemesi elle incelenir. Eşitlikler için `ykn theory lean` var ([ADR-0046](../decisions/ADR-0046-lean-export.md)) |
| PROV-O, RO-Crate dışa aktarımı | Belleğin başka bir araca verilmesi gerekiyor | [Birlikte çalışabilirlik](../provenance/08_interop.md) belgesindeki eşleme |
| Çift zamanlı kayıt (geçerlilik zamanı) | Bir ifadenin "ne zaman doğruydu" sorusu soruluyor | Not başlığına isteğe bağlı alan |

## Yerel dil çekirdeği neden bekliyor

Özgün paket "önce yerel dil" diyordu ve aynı pakette "ölçmeden taşıma" yazıyordu. İkincisi geçerlidir ([ADR-0009](../decisions/ADR-0009-python-first.md)). Paketin kendi referans koduyla 11 Aralık 2026'da bu makinede yapılan tek koşuluk ölçüm:

| Ölçüm | Sonuç | Paketin hedefi |
|---|---|---|
| 10.000 kayıtta kimlikle arama, ortanca | 0,14 ms | — |
| Aynı arama, yüzde 95'lik dilim | 1,3 ms | 20 ms'nin altı |
| 10.000 kaydın tek tek işlemle yazılması | 471 s | — |

Arama düz Python ve SQLite ile hedefin çok altındadır. Yavaş olan yazmadır ve nedeni her kaydın ayrı işlemle diske yazılmasıdır; çözümü toplu işlem ve yazma günlüğü ayarıdır, dil değişikliği değil. Ölçüm tek makinede tek koşudur, 2.000 arama örneği içinde 6 saniyelik bir aykırı değer görülmüştür ve nedeni araştırılmamıştır. Ortam: Windows 11, Python 3.12.1, SQLite 3.43.1.

## Bellek hesabı

Özgün paketteki iki hesap yeniden yapılmış ve doğru bulunmuştur. Bir milyon düğüm ve on milyon kenar için iki yönlü sıkıştırılmış çizge, kenar türü ve durum sütunları hariç `16·(V+1) + 16·E` = 176.000.016 bayt tutar. Bir milyon 384 boyutlu yarım duyarlıklı gömme 768 MB tutar. İkisi de 20–50 notla başlayan bir bellek için karar girdisi değildir; ölçek o noktaya gelirse yeniden okunur.

## Hazır araçlar

Bir teknik açıldığında önce hazır bir araç denenir. Seçimden önce bakım durumu denetlenir: özgün pakette gömülü çizge veritabanı adayı olarak anılan Kùzu'nun GitHub deposu, sayfasına göre 10 Ekim 2025'te arşivlenmiştir ve salt okunurdur. Sayfa 23 Aralık 2026'da açılıp görüldü (V-145).

## Özgün paketten alınmayanlar

- Sekiz crate'lik depo düzeni ve yerel dil öncelikli yol haritası.
- `ADR-001`–`ADR-014` numaraları; geçerli kararlar [decisions/](../decisions/README.md) altında dört haneli numarayla yeniden yazıldı.
- `method:fit` biçimindeki kimlikler, `0/2/3/4/5` çıkış kodları ve ayrı enum listeleri; hepsi [veri modeline](../architecture/03_data_model.md) bağlandı.
- Referans kod. Bağımlı kaydın bayatlamasını göstermiyordu ve kenarları sürüme bağlamıyordu; yerini `prototypes/notes.py` aldı (M1'den beri `src/ykn/memory/notes.py`).

Özgün paketin kaynak defterindeki 23 bağlantı bu depo için açılıp okunmamıştır ve [REFERENCES.md](../REFERENCES.md) içine alınmamıştır.
