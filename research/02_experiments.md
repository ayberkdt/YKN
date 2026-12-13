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

**Ön kayıtlı koşucu.** [research/e1_preregistration.json](e1_preregistration.json)
kolları, nüfusları, üç tekrarı, iki birincil ölçütü, Holm düzeltmesini ve karar
kuralını sabitler. Dosya `proposed` durumundadır: eşikler depo sahibinin
kararıdır ve [benchmarks/e1_replay.py](../benchmarks/e1_replay.py) dosya
`approved` olmadan ve soru dosyalarının özetleri sabitlenmeden kayıt ya da koşu
başlatmaz. A kolu [benchmarks/repository_context.py](../benchmarks/repository_context.py)
ile aynı bağlam bütçesinde düz depo araması yapar; `.ykn` ve `.science`
dizinlerini aramaz. Hakem betiği depo dışında olmalıdır ve koşucu onu yalnızca
çalıştırır. Birincil nüfus, uygulayıcının görmediği 12 aktarım sorusudur;
geliştirme sırasında bilinen 24 soru ikincil sonuç olarak raporlanır.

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

## Uncertis sürüm karşılaştırması

13 Aralık 2026 · [Önceki sürüm](https://github.com/ayberkdt/YKN/commit/86a7c06795567ea081fb2bd7394b09f8272636b4)
ve [yeni sürüm](https://github.com/ayberkdt/YKN/commit/89d2aabb0e4d49d4976bcfe6202bcf971f951a89).

### Sonuçlar

**Yeni sürümde belirteç tasarrufu gözlenmedi.** [Toplu sayaçlara](../benchmarks/uncertis_replay_20261213.json)
göre 6.227 ek belirteç kullanıldı ve bir ek yanıt tam doğru sayıldı.
Süre ve doğruluk farkları bu deneyde belirsiz kaldı. 48 yanıt ve 48 kör
puanlama ilk çağrıda tamamlandı. Eksik sayaç veya dışlanan soru yok.

| Ölçüm | Önceki YKN | Yeni YKN | Yeni eksi önceki |
|---|---:|---:|---:|
| Tam doğru yanıt | 11/24 (%45,83) | 12/24 (%50,00) | +4,17 yüzde puanı |
| Yanıt ajanı belirteçleri | 334.189 | 340.416 | +6.227 (%1,86) |
| Puanlama dahil tüm belirteçler | 683.195 | 689.288 | +6.093 (%0,89) |
| Ortalama kaynak getirme | 0,470 s | 0,477 s | +0,008 s |
| Ortalama yanıta kadar süre | 10,204 s | 10,381 s | +0,178 s |
| Ortalama kör puanlama | 6,809 s | 7,280 s | +0,472 s |
| Ortalama uçtan uca görev süresi | 17,012 s | 17,662 s | +0,649 s (%3,82) |
| Medyan uçtan uca görev süresi | 16,626 s | 16,860 s | +0,234 s |

**Bilimsel yanıt doğruluğu.** İki sürüm 10 soruda birlikte tam doğru,
11 soruda birlikte eksik veya hatalıydı. Yalnız yeni sürüm iki, yalnız
önceki sürüm bir soruda tam doğru yanıt verdi. Eşlenmiş farkın %95
aralığı −8,33 ile +16,67 yüzde puanı arasında. Kesin McNemar p değeri 1,00.
Bir soruluk kazanç genel bir iyileşme göstermek için yetersiz.

**Belirteç maliyeti.** Soru başına ortalama 259,5 ek belirteç kullanıldı.
%95 aralık +192,9 ile +326,2 arasında. Artışın 6.060 belirteci girdiden,
167 belirteci çıktıdan geldi. İlişki adaylarını yalnızca gereken sorularda
getirmek ayrı bir deneyde sınanabilir.

**Süre.** Soru başına uçtan uca ortalama farkın %95 aralığı −1,345 ile
+2,822 saniye arasında. Gözlenen artışın yaklaşık 0,472 saniyesi puanlama
aşamasındaydı. Hazır katalogdan tek seferlik çalışma alanına aktarım
eskide 53,05 s ve yenide 32,05 s sürdü. Önce eski sürüm çalıştırıldı.
Önbellek etkisi ayrılmadığı için bu iki gözlemden kurulum hızlanması
sonucu çıkarılmamalıdır.

Buradaki iki kol YKN sürümleridir. Aşağıdaki daha eski depo karşılaştırmalarında
istemler, bağlam ve puanlama koşulları farklıdır. Bu koşuların doğru
sayılarını bir sürüm eğrisi olarak yorumlamayın.

### Deney düzeni

İki sürüm aynı [Uncertis kopyasını](../adoption/uncertis.md) ve aynı
24 açık regresyon sorusunu kullandı. Her sürüm kendi Python ve Rust
paketleriyle 47 kayıtlık bir çalışma alanı oluşturdu. Geliştirme
politikasında eski sürüm 10/11, yenisi 9/11 iddiayı destekledi.
Fark yarı büyük eksen gradyanında zorunlu hale gelen eşleme incelemesidir.
Bu sayılar yöntem denetimine aittir. Ajanların yanıt doğruluğu ayrıca ölçüldü.

[Kaynak seçici](../benchmarks/uncertis_context.py) açık soru rotasındaki
işlem ve konu alanlarını kullanarak sözleşme, kaynak imzası, açıklama,
denklem konumu, not ve kanıt kararlarını getirir. Yeni sürümde
`discover` adayları da incelenmemiş olarak eklenir. İki sürümün
özellikleri birlikte karşılaştırıldı. Tek bir değişikliğin nedensel
etkisi bu deneyle ayrıştırılamaz.

[Koşucu](../benchmarks/uncertis_replay.py) soru sırasını ve kolların
sırasını 20261213 tohumuyla belirledi. On iki soruda eski, on ikisinde
yeni sürüm önce çalıştı. En fazla üç soru eşzamanlı işlendi. Aynı
sorunun kolları art arda koştu. Her yanıt için ayrı ve araçsız bir
`gpt-6-luna` oturumu, 220 kelimelik ortak yanıt talimatı ve düşük
akıl yürütme ayarı kullanıldı. Modelin kendi başına depo taraması
sınanmadı. Her sorunun işlemi ve konu alanları soru dosyasında elle
verildi; kaynaklar bu rotadan otomatik seçildi. Rota seçimi de ölçülen
işin parçası sayılırsa bu düzen YKN koluna yardım eder.

Ayrı bir süreçte `gpt-6.2-sol` her yanıtı sürüm bilgisi olmadan önceden
hazırlanmış ölçütlerle karşılaştırdı. Tam doğru yanıt tüm zorunlu
olguları kapsamalı ve maddi hata içermemeliydi. Soru kimlikleri ve
anahtar dosyasının özeti doğrulandı. Anahtarda soru metinlerinin
ayrı özeti bulunmadığından metinlerin geçmiş sürümle bire bir
eşleşmesi doğrulanamadı. Aynı model ailesi ortak hata riski taşır.
Bağımsız uzman incelemesi ve yeni, gizli sorulara genelleme `pending`.

### Ölçüm sınırları

* **Ajan belirteçleri** sağlayıcının bildirdiği girdi ve çıktı toplamıdır.
  Önbellekten gelen girdi bir kez sayılır. Sistem istemi dahildir.
  Değerlendirme belirteçleri ayrıca verilir. Bunlar ücret ölçümü değildir.
* **Yanıta kadar süre** hazır çalışma alanını açmayı, kayıt ve kaynak
  getirmeyi, istemi hazırlamayı, Codex başlangıcını, model yanıtını ve
  anonim yanıtı yazmayı içerir.
* **Uçtan uca görev süresi** yanıta kadar geçen süreye kör puanlama
  sürecinin bitimine kadar geçen süreyi ekler. Monotonik saat kullanıldı.
  Bir defalık içe aktarım, görev kuyruğunda bekleme, paket derleme ve
  insan incelemesi hariçtir. Görev sürelerinin toplamı paralel koşunun
  duvar saati süresi olarak yorumlanmamalıdır.
* [Hesaplayıcı](../benchmarks/uncertis_metrics.py) önce soru çiftlerini
  eşler. Ortalama fark için 10.000 kez soru çifti örnekleyerek yüzde
  birliklere dayalı %95 aralık üretir. İkili doğruluk için iki yönlü
  kesin McNemar testi kullanır. Tek koşudaki aralıklar modelin yeniden
  çalıştırma değişkenliğini kapsamaz.

### Yeniden üretim

Önce iki commit'in Python ve Rust paketlerini ayrı dizinlerde hazırlayın.
Koşucu eski bağlayıcıyı `.ykn/ab-old/lib`, yenisini
`.venv/binding/Lib/site-packages` altında arar. Her sürüm için
`python -B adoption/uncertis_workspace.py SNAPSHOT .ykn/ab-db-ARM`
komutunun JSON çıktısını `.ykn/ab-import-ARM.json`, saniye cinsinden
süresini `.ykn/ab-import-ARM.sec` olarak kaydedin. `ARM` değeri
`old` veya `new` olmalıdır.

Yalnızca gözden geçirilmiş açık soru modülünü çalıştırın.
`--run` gerçek Codex oturumları açar. Ayrı değerlendirici
`.ykn/ab-evaluator/judge.py` tek anonim dosya alır ve
`id`, `correct`, `input_tokens`, `cached_input_tokens`,
`output_tokens` döndürür. Gizli anahtar ve değerlendirme uygulaması
yayımlanmaz. Tam puanlama için değerlendirme sorumlusunun erişimi gerekir.
Yeni bir koşu için boş bir deney dizini kullanın.

```shell
python -B benchmarks/uncertis_replay.py PUBLIC_QUESTIONS.py SNAPSHOT
python -B benchmarks/uncertis_replay.py PUBLIC_QUESTIONS.py SNAPSHOT --run
python benchmarks/uncertis_metrics.py .ykn new-report.json
```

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
