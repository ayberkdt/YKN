# Deney protokolü

## Ön kayıt

Sonuçlar görülmeden önce şunlar yazılır ve özeti zaman damgasıyla saklanır: hipotezler, birincil ve ikincil ölçütler, görev örneklemesi, taban çizgileri, model ve araç sürümleri, belirteç ve süre bütçesi, tohum sayısı, dışlama politikası, istatistiksel testler, başarısızlık tanımları, depo commit'leri.

Sıra şöyledir: fizibilite ve güç için pilot, ardından kilitli görev kümesinin dondurulması, ardından tam koşu. Eşikler kilitli küme görüldükten sonra seçilmez. Olumsuz sonuç geçerli bir sonuçtur; hiçbir tasarruf oranı önceden vaat edilmez.

## E1: ajanın yöntem keşfi (H2)

| Kol | Ajanın eriştiği |
|---|---|
| A | Olağan depo ve standart arama |
| B | A ve yalnızca doğrudan atıf dekoratörleri |
| C | Aynı olguları içeren statik yapılandırılmış katalog, olağan getirmeyle |
| D | Koşullar ve kanıt durumuyla tam sözleşme, hedefli sorguyla |
| E (isteğe bağlı) | Aynı olgular, elle derlenmiş düz belge ve RAG ile |

E kolu getirme etkisini yapılandırılmış anlamdan ayırır. Bütün kollarda model ve sürümü, istem hedefi, izinler, araçlar, deneme ve bağlam sınırı, görev kümesi ve değerlendirme aynıdır. Kollar rastgele sırayla, bağımsız yeni oturumlarda, eşlenmiş görevlerle ve birden çok tohumla koşar; kollar arası sızıntı engellenir. Var olan belgeler kasıtlı olarak zayıflatılmaz; kaynak koda erişim her kolda eşittir; araç belirteçleri aynı biçimde sayılır. Dizin kurma ve açıklama (annotation) maliyeti ayrı raporlanır.

**Görevler.** Var olan yöntemi bulmak; geçerli belirsizlik yayılım kuralını seçmek; geçersiz bağımsızlık ya da çerçeve varsayımını saptamak; kovaryans ile Cramér–Rao alt sınırı arasında karar vermek; bayat kanıtı saptamak; eksik ölçümü belirlemek; en küçük iş akışını önermek; doğru denklem konumunu göstermek; yöntemi yinelemeden genişletmek. Küme, doğru yanıtı "sor" ya da "bilinmiyor" olan eksik tanımlı görevleri, çözümsüz görevleri ve yanıltıcı üstveri içeren görevleri de içerir.

Görev sayısı pilottan hesaplanan güce göre belirlenir; 40–100 aralığı bir başlangıç tahminidir. Altın etiketleri bağımsız uzmanlar hazırlar (birden çok geçerli yöntem olabilir) ve anlaşmazlıkları kola kör olarak çözer. Gizli altın yanıta uygulayıcı erişemez. Depolar ve katalog özeti dondurulur.

**Ölçütler.**

| Ölçüt | Tanım |
|---|---|
| Bilimsel başarı (birincil) | Çalışan çözüm ve doğru varsayımlar; ikili, değerlendirme ölçeğiyle |
| Toplam belirteç (birincil) | Girdi, çıktı, önbellekli ve araç çıktısı; görev başına eşlenmiş oran |
| Yöntem seçimi | Kesinlik, duyarlılık, geçersiz yöntem seçme oranı |
| Varsayım saptama | Kesinlik, duyarlılık, gereksiz soru sayısı |
| Kaynak konumu doğruluğu | Gösterilen konumun altın etiketle uyumu |
| Yinelenen kod | Görev düzeyinde eşdeğerlik etiketi ve fark incelemesi |
| Maliyet | Araç çağrısı, gecikme, ücret |
| Uydurma oranı | Var olmayan kaynak, yöntem ya da sonuç bildirimi |

Belirteç tüketimi yalnızca başarılı görevler üzerinden değil, hem koşullu hem koşulsuz raporlanır. Belirteç oranı görev başına eşlenir ve güven aralığı özyükleme (bootstrap) ile verilir. İkili karşılaştırma için McNemar testi ya da yinelenen tohumlar için karma etkili model kullanılır; çoklu karşılaştırma düzeltmesi ön kayıttaki gibidir. Bağımsız birim görevdir, tohum değil. Ortanca, çeyrekler arası aralık ve başarısızlıklar raporlanır.

**Pilot (P2.7).** 8–12 görev, yalnızca A ve D kolları. Amaç etki büyüklüğünü kestirmek, değerlendirme ölçeğini sınamak ve yöntem başına açıklama süresini ölçmektir. Pilot görevleri tam deneyin kilitli kümesine girmez. Pilotun durdurma ölçütü [ROADMAP.md](../ROADMAP.md) içindedir.

## E2: atıf ve soy (H3)

Açık bir çizge üzerinde beş durum: kullanılmayan çağrı, ortak bağımlılık, çok çıktı, denetim dalı, opak yerel çağrı. Altın soy elle hesaplanır ve bağımsız olarak denetlenir.

Taban çizgileri: bütün statik başvurular, DueCredit tarzı yürütülen başvurular, olanak varsa noWorkflow ya da benzeri dinamik soy, açık çizge. Ölçütler: çıktı başına kaynak ve işlem kümesinin kesinliği ve duyarlılığı, eksik izin saptanması, süre ve bellek, izlemesiz koşuya göre ek yük.

Kaynakça ilgisi (insan yargısı) ile köken bağımlılığı (çizge) ayrı ölçülür. Altın etiketi belirsiz durumlar yalnızca protokole göre dışlanır ve raporlanır. Karşılaştırma gerçek dış yazılım sürümleriyle yapılır; yapılamıyorsa taban çizgisi "benzetim" olarak etiketlenir ve gerçek araç sonucu olarak sunulmaz.

## E3: kanıt ve mutasyon (H1)

Eklenen bağımsız hatalar: var olmayan DOI, yanlış konum, ters işaret, kovaryans devriği, 1000 birim çarpanı, çerçeve uyuşmazlığı, negatif varyans, yanlış yakınsama, bayat kaynak özeti, çelişen kanıt, geçersiz varsayım, değişen dal, eksik dış veri. Yanlış alarm oranını ölçmek için zararsız düzenlemeler de eklenir. Etkilenen iddia ve sonuçların altın eşlemesi bağımsız belirlenir.

Karşılaştırılan düzeyler: yapısal denetim, kapsamlı kanıt denetimi, tam denetim. Ölçütler: duyarlılık, özgüllük, kritik kaçırma, yanlış alarm, süre, insan inceleme yükü. Kaynak uyuşmazlığının DOI'den kendiliğinden saptanacağı varsayılmaz; inceleme gerektirir. Mutasyon puanı eşdeğer mutantlar ayrılarak hesaplanır ([SSS-TST-006](../standards/03_testing_vv.md)).

## E4: sertifikalı nicel güvence (H3)

Durumlar: küçük kesin doğrusal ve polinom çizgeler, aralık tanım kümeli doğrusal olmayan modeller, ortak terimin yok olması, sıfır gradyan, dal eşiği, tekile yakın durum. Altın değerler kapalı biçim, rasyonel aritmetik ya da doğrulanmış aralıklarla bağımsız üretilir.

Taban çizgileri: küresel en kötü durum toplamı, Lipschitz yayılımı, aralık ve afin aritmetik, eşlenik sezgisi (sertifikasız). Ölçütler: ihlal sayısı (tanım kümesindeki tek ihlal sınır iddiasını çürütür), başvuru sıfırdan farklıyken sınır genişliği oranı, `unknown` oranı, maliyet, ölçek. Sonlu örnekten evrensel sağlamlık çıkarılmaz; yuvarlama ve tanım kümesi kapsaması ayrı doğrulanır. Fizik vakası yalnızca geçerli yerel sertifikalar varsa eklenir.

## E5: yeniden doğrulama (H4)

Dondurulmuş test takımı ve mutasyon olayları. Taban çizgileri: zorunlu tam takım, statik ters bağımlılık, dinamik ize dayalı seçim, maliyete duyarlı kapsamlı plan. Etkilenen sonuçların gerçek etiketi gizlidir.

Ölçütler: kritik etkilenen iddiaların duyarlılığı, yanlış negatif, seçilen test sayısı, gerçek duvar saati ve CPU, insan maliyeti, eksik kanıt, bildirilen kapsamda tolerans doğrulaması. "Seçildi", "geçti" ve "sertifikalandı" ayrı durumlardır. Sürüm politikasının zorunlu kapıları bütün kollarda sabittir. Küçük örneklerde kesin çözücü, büyüklerde açgözlü seçim kullanılır; çözümsüz örnekler ve belirsiz maliyetler raporlanır. Adil karşılaştırma dizin kurma ve plan maliyetini içerir.

## Geçerlilik tehditleri

| Tehdit | Azaltma |
|---|---|
| Görev sızıntısı | Ayrı yetki; kilitli küme; kola kör değerlendirme |
| Kollar arası eşit olmayan istem ya da üstveri | Aynı olgular; E kolu |
| Model belirlenimsizliği | Çok tohum; sabit model kimliği |
| Ölçüt ayarı | Ön kayıt |
| Yalnızca kendi depoları | En az iki alan ve bir dış paket |
| Belirteç sayısı nitelik değildir | Başarı ve belirteç birlikte raporlanır |
| Açıklama maliyetinin gizlenmesi | Yöntem başına süre ölçülür ve net fayda hesabına girer |
| Yinelenen bağıntılı görevler | Görev bağımsız birimdir; karma etkili model |

## Tekrar üretim çıktısı

Bildirim şunları içerir: protokol özeti, açık ve gizli bölme kimlikleri, depo ve katalog özetleri, kıyaslama kodu, sürümler ve model kimlikleri, ortam, tohumlar, araç izinleri, izin verilen ham kayıtlar, anonimleştirilmiş görev kimlikleri, ölçütler, çözümleme betiği ve tablolar. Veri lisansları ve gizlilik belirtilir. Sürümlü sonuçlar başarısız koşular ve bağımsız inceleme notlarıyla arşivlenir. Ajan istemleri ve araç açıklamaları sabittir. Gizli altın yanıtlar kıyaslamanın yayımlanma kararına kadar açıklanmaz; olanak varsa yeniden üretilebilir açık bir değerlendirme bölmesi yayımlanır.

## Uncertis ajan deneyleri

**Durum** `verified in scope` yalnızca aşağıdaki [toplu ölçümlerin](../benchmarks/uncertis_agent_aggregates.json)
tutarlılığı ve fark hesabı için geçerlidir. İki yerel `results.json` raporu
ayrı tutuldu. `current` etiketi üç kollu deney tarihindeki sürüme aittir.
Yeni keşif ve ispat eşleme kodu bu oturumlarda sınanmadı.

| Deney | Bağlam | Tam doğru | Kalite puanı | Toplam belirteç | Medyan tur (s) |
|---|---|---:|---:|---:|---:|
| expanded-blind | Depo | 19/24 | 42 | 332.504 | 9,681 |
| expanded-blind | YKN | 15/24 | 36 | 308.516 | 9,080 |
| three-way-blind | Depo | 20/24 | 44 | 332.702 | 11,223 |
| three-way-blind | Önceki YKN | 14/24 | 33 | 308.411 | 10,954 |
| three-way-blind | Güncel YKN | 20/24 | 44 | 321.633 | 11,247 |

**Üç kollu deney.** Depoya göre güncel YKN 11.069 belirteç (%3,33)
tasarruf etti. Soru başına fark −461,2 ve raporlanan %95 aralık
[−612,7, −318,4]. İki kol 19 soruyu birlikte doğru yanıtladı. Her biri
bir başka soruda tek başına doğruydu. Tam doğru oranı farkının raporlanan
%95 aralığı −12,5 ile +12,5 yüzde puanıdır. Eşit toplamlar eşdeğerlik
göstermiyor. Medyan tur 0,024 s uzadı. Önceki YKN'ye göre altı ek tam doğru
yanıt için 13.222 ek belirteç kullanıldı. Raporlanan kesin McNemar p değeri
0,0703.

**İki kollu deney.** YKN 23.988 belirteç (%7,21) tasarruf etti ve medyan
tur 0,600 s kısaldı. Sadece depoyla beş, sadece YKN ile bir yanıt tam doğruydu.
Net kayıp dört tam doğru yanıttı. Daha düşük belirteç kullanımıyla birlikte
doğruluk kaybı da değerlendirilmelidir.

**Sınırlar.** Bunlar bilinen sorularla, araçsız ve ayrı oturumlarda
yürütülen pilotların önceki puanlama sonuçlarıdır. Tam doğru sayısı
yalnızca ilgili soru kümesindeki bilimsel yanıtları temsil eder.
Ham yanıtlar ve puanlama anahtarı yeniden değerlendirilmedi. Belirteç sayısı
girdi ve çıktının toplamıdır. Önbellekten karşılanan girdi ikinci kez
eklenmez. Süre farkı kol medyanlarının farkıdır. Tur süresine Codex
başlangıcı dahildir. Depo keşfi, dizin hazırlığı ve sonucun bağımsız
doğrulamasını içeren uçtan uca araştırma süresi `pending`.
Yeni bir değerlendirmede her kol için görev başlangıcından bağımsız kabul
anına kadar geçen süre, yeniden denemeler ve başarısızlıklar ayrıca tutulmalıdır.

**Yeniden üretim.** [Betik](../benchmarks/agent_comparison.py) her raporun
SHA-256 özetini ve yalnızca izin verilen toplu sayıları yazar. Eşleştirilmiş
doğru yanıt sayıları ile kol toplamlarını ve belirteç farklarını denetler.
Aralık ve p değerleri raporlardan alınır. Çıktı için yeni dosya adı kullanın.

```shell
python benchmarks/agent_comparison.py PILOT --output comparison.json
```

`PILOT` altında `expanded-blind/results.json` ve
`three-way-blind/results.json` olmalıdır. Ham raporlar depoya eklenmez.
