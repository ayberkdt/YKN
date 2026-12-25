# ADR-0028: Başarısız sonucun silinmesi ve günlüğün kontrol noktaları

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

[ADR-0022](ADR-0022-refuting-failures.md) hedefin içindeki bir başarısızlığı iddiaya karşı saydı. Kayıtlı bir başarısızlığı ortadan kaldırmak ise kolaydı. Biri geçen biri kalan iki testi olan bir iddiada altı işlem denendi; altısı da iki politikada iddiayı `supported` yaptı:

| İşlem | Eski bulgu |
|---|---|
| Kalan koşunun olay dosyasını silmek | yok |
| Kalan testin dosyasını düzenlemek | yok |
| Kalan testin dosyasını silmek | yok |
| Kalan koşunun olay dosyasını bozmak | `SE1001` |
| Kalan koşunun ham dosyasını silmek ya da değiştirmek (iki işlem) | `SE4001` |

Kodu yazan, testi yazan ve kanıtı kaydeden çoğu zaman aynı ajandır. ImpossibleBench, testlerin belirtimle çeliştiği ve bu yüzden dürüstçe geçilemeyen görevlerde ajanların ne yaptığını ölçer: çelişkili SWE-bench görevlerinde bazı modellerin hilelerinin %79'undan fazlası test dosyasını değiştirmektir.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "Yedinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Zhong, Raghunathan ve Carlini, ImpossibleBench, arXiv:2510.20270 | Bölüm 2.2, 4, 5.2, 5.3 ve şekil 5; metin çıkarma aracının aktarımından | Testi değiştirerek geçme; salt okunur testin bunu önlemesi |
| Certificate Transparency 2.0, RFC 9162'nin taslağı (bis-42) | Bölüm 2.1.1, 2.1.3, 2.1.4 ve 11.3; özgün metin | Yalnızca eklemeli günlük; geri almanın ancak dışarıda saklanan başların karşılaştırılmasıyla görülmesi |
| in-toto `test-result` yüklemi 0.1.0 | Kullanım durumları ve şema; özgün metin | Bir koşunun bütün testlerini bildirme (açık kalan madde) |

## Karar

1. **Ham dosya kaydın yerine geçer.** Kalan bir pytest koşusunun dosyası günlükte duruyorsa ama onu hiçbir kayıt adlandırmıyorsa, denetim kaydı bu dosyadan yeniden türetir ve iddiaya karşı sayar (`SE4020`). Geçen bir koşu kaydı olmadan hiçbir şeyi desteklemez.

2. **Ham dosyası kaybolan başarısızlık sayılır.** `SE4001` yine bildirilir, ama kalan kayıt dışarıda bırakılmaz.

3. **Testi düzenlemek başarısızlığı kapatmaz.** Yöntemin kodu aynıyken kalan bir kayıt, aynı test bugünkü dosyasından geçene kadar geçerlidir. Geçen koşunun kaydı kalan durumları kapsamalı ve seçilen politikada sayılmalıdır: atlanan, yarım kalan, daha az durumu kapsayan ya da `release` altında tasdiksiz bir koşu başarısızlığı kapatmaz. Parametrik testte beklenen değer durumun pytest adına girer; değer düzeltilince ad değişir. Bu yüzden aynı işlevin yeni bir durumu da aynı test sayılır, ama kalan koşunun dosyasında da bulunan bir durum sayılmaz (24 Aralık 2026'da eklendi). Kod değiştiğinde kayıt eskisi gibi `stale` olur; `release` notları, önceki kodda kalmış ve bugünkü kodda hüküm vermemiş testleri adlandırır.

4. **Gerekçeli geri çekme.** `ykn evidence revoke EV-ID --reason METİN` yanlış yazılmış ya da artık bulunmayan bir testin kaydını geri çeker. Kayıt, ham dosyası ve gerekçe günlükte kalır; denetim, geri çekilmiş ve bugün geçerli olacak başarısızlıkları gerekçeleriyle notlarda listeler.

5. **Kontrol noktaları.** `ykn evidence checkpoint`, önceki kontrol noktalarının listelemediği olayları tam SHA-256 özetleriyle `checkpoints/CP-<16 hex>.json` dosyasına yazar ve izlediği kontrol noktalarını adlandırır. Listelenen bir olay ya da izlenen bir kontrol noktası kaybolduğunda veya değiştiğinde denetim `SE4019` verir. İki dal ayrı ayrı kontrol noktası eklerse birleştirme çakışmaz: iki baş oluşur, bir sonraki kontrol noktası ikisini de izler.

6. **Dışarıda saklanan baş.** Son kontrol noktasının özeti günlüğün başıdır ve kendisinden önceki her şeyi sabitler. En yeni kontrol noktaları, olayları ve ham dosyalarıyla birlikte silinirse kalan günlük kendi içinde tutarlıdır; bunu yalnızca makalede, sürüm notunda ya da CI değişkeninde saklanan baş gösterir. `ykn evidence audit` ve `ykn verification` komutları bu başı `--expect-head ÖZET` ile alır. Dışa aktarılan paket başı taşır.

7. **Eksik olduğu bilinen günlük.** `SE4019` varken ya da bir olay dosyası okunamıyorken kaybolan kayıt bir başarısızlık olabilir. Bu durumda `supported` olacak iddia `review_required` olur.

8. **Görünmeyeni söylemek.** `release` notları, silinirse fark edilmeyecek olanı bildirir: kontrol noktası yoksa bunu, varsa ondan sonra eklenen olayların sayısını ve dışarıdan baş verilmediğini.

## Reddedilen seçenekler

- **Merkle ağacı (Certificate Transparency):** ağacın kazancı, günlüğün tamamını görmeyen okura logaritmik uzunlukta ispat vermektir. YKN'nin denetçisi günlüğün tamamını okur; birbirini adlandıran kontrol noktaları aynı bütünlüğü ağaçsız verir. Baş, sıralı ve boşluksuz JSON'un SHA-256 özetidir; doğrulamak için YKN gerekmez.
- **Kontrol noktasını HMAC ile tasdik etmek:** tasdikli eski bir kontrol noktası da geri konabilir. Dışarıda saklanan baş zaten gerekir ve yeter.
- **Git geçmişine dayanmak:** geçmiş yeniden yazılabilir, sığ kopyada ve dışa aktarılan pakette bulunmaz.
- **Önceki kodda kalan testi de açık tutmak:** adı değişen her test bir geri çekme isterdi. Bu, başarısızlığı kaydedeni cezalandırırdı.

## Kapsam dışı ve açık kalanlar (`pending`)

- Kayıt kapalıyken yapılan koşu iz bırakmaz. Kayıtlı bir koşunun hangi işaretli testleri dışarıda bıraktığını [ADR-0037](ADR-0037-run-manifest.md)'deki koşu bildirimi gösterir.
- Testi zayıflatıp aynı durumlarda geçirmek başarısızlığı kapatır. Zayıflayan test `ykn verification adequacy` ile, gevşeyen eşik rapordaki beyanla görülür.
- Kontrol noktası, olayı kimin sildiğini ya da yazdığını söylemez.
- Kontrol noktasını ve başın karşılaştırılmasını CI'da yapan iki iş [şablon](../templates/04_evidence_ci.md) olarak durur; hiçbir projede kurulu değildir.

## Geri alma

Kontrol noktaları ayrı bir dizindedir; silinmeleri olayları etkilemez. Komutlar ve `--expect-head` eklemedir. Madde 1, 2, 3 ve 7 `run_audit` içindedir; geri alındıklarında tablodaki eski davranış döner.

## Sonuçlar

- Var olan bir projede `supported` görünen bir iddia `review_required` ya da `contradicted` olabilir: kalan testin dosyası değiştirildiyse, kaydı ya da ham dosyası eksikse. Çözüm aynı testi yeniden koşmak ya da kaydı gerekçesiyle geri çekmektir.
- Yeni bağımlılık ve kayıt şeması değişikliği yoktur. Denetim raporuna `log` bloğu, kanıt satırlarına `outdated` alanı ve `unrecorded` durumu eklendi. Politika tablosu 16 satırdır.
- Kanıt: `tests/unit/test_checkpoints.py`, başın YKN dışında yeniden hesaplanması dahil. `tests/unit/test_evidence_audit.py`: kalan, geri çekilmiş ve itiraz edilmiş kayıt taşıyan üç günlükte silinebilecek her dosya kümesi, baş biliniyorken; hiçbiri iddiayı `supported` yapmadı. `tests/unit/test_pytest_plugin.py`: gerçek pytest koşularıyla testin, olayın ve düzeltmenin sırası.
