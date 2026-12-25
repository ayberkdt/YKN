# ADR-0023: Oracle bağımsızlığı, ortak nedenler ve varsayım bakımı

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

SSS-TST-002 oracle'ın sınanan koddan bağımsız olmasını ve ikisinin paylaştığı bağımlılıkların `shared_dependencies` alanına yazılmasını zorunlu tutar. Denetim bu alanı hiç okumuyordu. b19c44a üzerinde `release` politikasıyla yeniden üretilen üç durum:

| Kod | Kayıt (`independent_numerical_test`) | b19c44a |
|---|---|---|
| B01 | Oracle türü `none` | `supported`, tanı yok |
| B02 | Oracle sınanan kodla aynı LAPACK yordamını kullanıyor, kayıt bunu yazıyor | `supported`, tanı yok, bağımlılık raporda görünmüyor |
| B03 | Paylaşılan bağımlılık hakkında hiçbir şey yazmıyor | `supported`, tanı yok |

Paylaşılan bağımlılıktaki bir hata hem yöntemde hem oracle'da bulunur; ikisi uyuşur ve test geçer. SA-WP01 bu riski, SA-WP10 ise desteğin dayandığı varsayımlardan biri düştüğünde ne kaldığını sorar. İkisinin hesabı aynıdır.

## Kaynaklar ve okunma derecesi

Okunan yerler ve okuma biçimi [literatür notunun](../research/04_literature_2026-12.md) "Yedinci tur" bölümünde; çoğu bir metin çıkarma aracının aktarımından okundu.

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| NUREG-0492, Fault Tree Handbook | Bölüm VII-4, s. VII-15, VII-16, VII-19; s. IX-8 | Minimal kesme kümesi, üst olayın minimal kesme kümelerinin birleşimi olması, tek bileşenli küme, minimal yol kümesi; özdeş üç zamanlayıcının ortak nedenle tek arızaya inmesi |
| Knight ve Leveson, IEEE TSE SE-12(1), 1986 | Tablo 1–2, model ve test istatistiği | Ayrı geliştirilen sürümlerin birlikte yanılması ve bağımsızlık sınaması |
| Kim, Garg, Peng ve Garg, arXiv:2506.07962 | Bölüm 1–5 | Dil modellerinin birlikte yanılması |
| de Kleer, "Extending the ATMS"; Keppens ve Shen, JAIR 21 | Arama özeti | Bir verinin etiketi: onu türeten en küçük varsayım kümeleri |

Dil modelleri üzerine bulgu, aynı modelin iki örneğini bağımsız saymayan SSS-AGT-004'ü destekler: iki model de yanıldığında bir veri kümesinde ortalama %60 oranında aynı yanlışta birleşiyorlar.

## Karar

1. **Varsayımlar** (`ykn.evidence.assumptions`, yeni saf modül). Destekleyen her kayıt, dayandığı varsayımların kümesiyle temsil edilir. Varsayım, oracle'ın sınanan kodla paylaştığı bağımlılıktır; yöntemin bildirdiği koşullar da iddianın varsayımlarıdır. Kanıt gereksinimi türler üzerinde monoton bir formül olduğundan iki eş soru yanıtlanır:
   - **Ortamlar:** gereksinimi karşılayan en küçük varsayım kümeleri.
   - **Minimal kesme kümeleri:** hepsi birden yanlışsa gereksinimi karşılamaz bırakan en küçük kümeler. Tek elemanlı küme tek hata noktasıdır.

   Tek hata noktaları formülün kendisinden hesaplanır ve kesindir. Listeler en çok 64 küme tutar; kesilen liste bunu `truncated` ile bildirir ve verdiği her küme formülle yeniden denetlenir.

2. **`SE4017`.** Geçen bir `independent_numerical_test` kaydı bir oracle adı ve `shared_dependencies` listesi taşımalıdır; boş liste de bir beyandır. Taşımayan kayıt `development`'ta uyarı alır ve sayılır, `release`'te hata alır ve sayılmaz.

3. **`SE4018`.** Tek bir paylaşılan bağımlılık yanlış olduğunda `independent_numerical_test` kayıtları düşüyor ve gereksinim karşılanmıyorsa tanı verilir: `development`'ta uyarı, `release`'te hata. Oradaki bir hatayı sayılan hiçbir kayıt göstermezdi. Tanıyı kaldırmanın iki yolu vardır: o bağımlılığı kullanmayan bir oracle'la ikinci bir kayıt, ya da sahibin `[tool.ykn] accepted-common-causes` listesindeki açık kabulü. Kabul edilen bağımlılık raporda `accepted` olarak kalır.

   Başka türden kayıtların bildirdiği paylaşılan bağımlılıklar listelenir ama tanı vermez. Bu türlerde susmak kabul edildiği için bildiren kaydı cezalandırmak beyanı caydırırdı.

4. **Denetimin bulduğu ortak kaynak.** Yöntemin atıf verdiği bir `REF-…` kimliği oracle'ın `revision` metninde geçiyorsa denetim onu paylaşılan bağımlılık sayar ve satırda `found_dependencies` altında yazar: aynı makaledeki yanlış bir denklem ikisinde de bulunur.

5. **Geri çekilen varsayım.** `[tool.ykn] withdrawn-assumptions` bir bağımlılığın ya da koşulun artık tutmadığını yazar. Ona dayanan geçen kayıtlar sayılmaz; koşul geri çekildiyse yöntemin bütün iddiaları desteksiz kalır. Kalan kayıtlar sayılmayı sürdürür. Hiçbir kaydın dayanmadığı bir ad raporun notlarında gösterilir, çünkü yazım hatası geri çekmeyi etkisiz bırakır.

6. **`ykn verification assumptions`.** İddia başına koşulları, paylaşılan bağımlılıkları ve birlikte yanıldığında desteği düşüren kümeleri listeler. `--without AD` o varsayım olmadan hangi iddiaların desteğini yitirdiğini verir; kayıtlara dokunmaz. Hiçbir iddianın dayanmadığı ad kullanım hatasıdır. `verification plan`, `SE4018` alan iddiaya `separate_oracle` adımını önerir.

7. **`diversity` çalışması** (`observe_study("diversity", ...)`). İki ya da daha çok uygulama aynı girdilerde gerçeğe karşı koşulur ve test, her birinin kaldığı girdileri bildirir. Denetim en az ikisinin birlikte kaldığı girdi sayısını bulur; oranın tek yanlı Clopper–Pearson üst sınırı beyan edilen `max_coincident` değerini aşmıyorsa hüküm `verified` olur. Girdilerin bağımsız çekildiği (`inputs: "independent"`) beyan edilmediyse hüküm `conditional`dır. Bağımsızlık altında beklenen sayı ve Knight–Leveson'ın `z` değeri raporlanır, hükme girmez: yazarlar sonucun kendi uygulamalarına koşullu olduğunu söylüyor.

Bağımlılık adları büyük-küçük harf ve boşluk farkı gözetilmeden karşılaştırılır.

## Reddedilen seçenekler

- **Tek hata noktasında `support`u düşürmek:** kayıtlar geçti ve gereksinim karşılandı; eksik olan, hatayı gösterecek bir kayıttır. Destek durumunu değiştirmek bu ikisini karıştırırdı. `release` denetimi zaten hatayla biter ve yanıt kapısı izin vermez.
- **`numpy`, `libm` gibi bağımlılıkları varsayılan olarak kabul etmek:** hangi bağımlılığın sonucu taşıdığı yönteme bağlıdır. Kabul proje sahibinindir ve depoda görünür.
- **Paylaşımı içe aktarmalardan bulmak:** ortak bir paketin içe aktarılması aynı yordamın kullanıldığını göstermez; oracle'ın kodu da kayıtta yoktur.
- **Kesme kümelerine olasılık vermek:** bağımlılıkların hata olasılığı için veri yok. NUREG-0492'nin nicel yarısı bu yüzden kullanılmadı.

## Kapsam dışı ve açık kalanlar (`pending`)

- Knight–Leveson'ın Tablo 1'i ve formülü `z = 100,21` verir; makale 100,51 yazıyor. Sayılar raporun sayfa görüntüsüyle karşılaştırıldı (TR-85-11, s. 12, 15 ve 16) ve aynı çıktı: fark aktarımdan gelmiyor, makalenin kendi değeri kendi tablosundan çıkmıyor. Nedeni bilinmiyor. Tek duyarlıkta yapılan hesap toplama sırasına göre 100,22 ile 100,31 arasında değiştiği için yuvarlama olasıdır.
- Rust çekirdeği `SE4017`'nin karşılığını uygular: `release` altında beyansız bağımsız test `undeclared_dependencies` olur ve sayılmaz (23 Aralık 2026'da eklendi). Tek paylaşılan bağımlılığa dayanan iddiayı (`SE4018`), kabul edilen ve geri çekilen varsayımları okumaz.
- Bağımlılığın kaydın kapsamına göre değişmesi (yalnızca `n > 100` için LAPACK) ifade edilemez.
- Bağımlılığın hangi sürümünün yanlış olduğu yalnızca adın içinde yazılabilir.

## Geri alma

`SE4017` ve `SE4018` satırlarının ve iki yapılandırma anahtarının silinmesi önceki davranışa döner; kayıt biçimi değişmediği için günlük etkilenmez.

## Sonuçlar

- **Davranış değişikliği.** `shared_dependencies` yazmayan ya da oracle'ı `none` olan `independent_numerical_test` kayıtları `release` altında sayılmaz. Uncertis'in tam kaydında bu, desteklenen 9.173 iddianın 4.304'ünü etkiler ([deneme](../adoption/uncertis_full_audit.md)). Var olan testlerden biri beyan alanıyla güncellendi; sayı ve tolerans değişmedi.
- Yeni bağımlılık ve şema değişikliği yoktur.
- Kanıt: `tests/unit/test_assumptions.py` (NUREG'in `T = A + B·C` örneği; 400 rastgele formülde alt küme sayımı ve iki yanıtın eşlenikliği), `tests/unit/test_evidence_audit.py` "what the support rests on" bölümü, `tests/integration/test_assumptions_command.py`, `tests/unit/test_diversity.py`.
