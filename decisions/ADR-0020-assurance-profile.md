# ADR-0020: Güvenilirlik çalışmaları ve çok boyutlu güvence profili

Durum: Kabul edildi (2026-12-25; 2026-12-18'de önerildi ve uygulandı) · Tarih: 2026-12-18 · Karar sahibi: depo sahibi

## Bağlam

[ADR-0018](ADR-0018-order-verification.md) ve [ADR-0019](ADR-0019-modern-vv.md), mertebe doğrulamasını, ızgara çalışmalarını ve ölçüme karşı geçerlemeyi denetime bağladı. Depo sahibine dışarıdan bir öneri listesi geldi; 18 Aralık 2026'da bu liste kaynaklarına göre incelendi. İncelemede iki ölçüt kullanıldı: yöntemin kaynağı okunabiliyor mu, ve denetim hükmü testin bildirdiği ham sayılardan yeniden hesaplayabiliyor mu. Sahip, incelemeden sonra "hepsini uygula" dedi.

Önerilerin bir kısmı (CAPD, FPTaylor, Flow* gibi rigoröz araçlar, adjoint tabanlı kestirimin kendisi) YKN'nin içinde hesaplanamaz. YKN bunların sonucunu kaydeder ve denetlenebilen kısmını, yani sonucun kendi içinde tutarlı olup olmadığını, denetler. Geri kalanların hepsi standart kütüphaneyle yeniden hesaplanabilir.

## Kaynaklar ve okunma derecesi

Bütün kaynakların yerel kopyası, özeti ve hangi bölümlerinin okunduğu [`sources/manifest.json`](../sources/manifest.json) dosyasındadır. PDF'ler depoya girmez; `python tools/sources.py verify` arşivi denetler. Ayrıntılı not [literatür notunun](../research/04_literature_2026-12.md) "Beşinci tur" bölümündedir.

## Karar

1. **On üç yeni çalışma türü** (`ykn.evidence.reliability`). Test, ham sayıları `observe_study(tür, ...)` ile bildirir; denetim hükmü yeniden hesaplar. Kaynağın vermediği her eşiği çalışma kendisi beyan eder ve eşik raporda görünür.

   | Tür | Ne hesaplanır | Kaynak |
   |---|---|---|
   | `metamorphic` | Kaynak koşudan ilişkinin öngördüğü çıktı ile izleyen koşunun çıktısı arasındaki sapma | Hiremath ve diğerleri, arXiv:2103.09782, bölüm IV |
   | `invariant` | Korunan bir niceliğin tek koşu boyunca kayması | Kaynak gerekmez; metamorfik ilişki değil, değişmez özelliktir |
   | `precision` | Birkaç duyarlıktaki sonucun yüksek duyarlıklı referansa göreli hatası; her sonuç kendi bit sayısına yuvarlanır; beyan edilen üretim duyarlığı (`production_bits`) ve en yüksek duyarlık ayrı ayrı toleransa uymalı | Kaynak gerekmez |
   | `mca` | Monte Carlo aritmetiği örneklerinden anlamlı basamak, `s = -log10(σ/|μ|)`; örneklem belirsizliği [ADR-0039](ADR-0039-stochastic-arithmetic.md) ile eklendi | Verificarlo, arXiv:1509.01347, denklem 3 |
   | `crps`, `energy_score` | Topluluk tahmininin CRPS'i (sıralı biçim) ve çok değişkenli enerji skoru | Jordan, Krüger ve Lerch, arXiv:1709.04743, denklem 2–3 ve bölüm 5 |
   | `nees` | NEES ya da NIS toplamı ve iki yanlı ki-kare aralığı | Chen ve diğerleri, arXiv:1807.08855, denklem 18–21 |
   | `sbc` | Sıra histogramının kaynaktaki binom bandına göre denetimi; ayrıca `L+1`'i bölen her ince çözünürlükte ve tam çözünürlükte Bonferroni düzeltmeli hücre denetimi ve `L+1` sıra üzerinde Monte Carlo p-değerli Pearson ki-kare testi | Talts ve diğerleri, arXiv:1804.06788, teorem 1 ve bölüm 4.1; iki ek test YKN'nin |
   | `online_coverage` | Sırayla verilen aralıkların ıska oranı ve ACI'nin deterministik sınırı | Gibbs ve Candès, arXiv:2106.00170, önerme 4.1 |
   | `effectivity` | Hata kestiriminin gerçek hataya oranı | Chaudhry ve Collins, arXiv:2003.03399 |
   | `enclosure` | Rigoröz bir aracın aralıklarının sırası, genişliği ve raporlanan değeri içerip içermediği; aracın çıktı dosyası (`certificate_path`) ve SHA-256 özeti (`certificate`) zorunlu, denetim dosyayı özetleyip karşılaştırır | Aracın kendi sertifikası; YKN rigörü yeniden denetlemez |
   | `validation_set` | Birden çok koşulda V&V 20 karşılaştırması ve sistematik model hatası | Dowding, SAND2016-5342C ([ADR-0019](ADR-0019-modern-vv.md)) |
   | `gauss_richardson` | Olasılıksal Richardson kestirimi: GP ile limit ve güvenilir aralık; çekirdek, ölçek ve model seçimi [ADR-0040](ADR-0040-extrapolated-limit.md) ile değişti | Oates ve diğerleri, JRSS-B 87:457, denklem 3–8 ve 10 |

2. **Eşleşme.** Her çalışma yalnızca uygun kayıt türünü ve oracle'ı destekler (`reliability.FITS`). Bazı örnekler:
   - `precision` yalnızca `symbolic_or_high_precision` oracle'ıyla kullanılır;
   - `sbc` yalnızca `manufactured_universe` oracle'ıyla kullanılır;
   - `enclosure` yalnızca `certified_numeric_bound` kaydını destekler;
   - `crps` ve `energy_score` ya ölçüme (`experimental`) ya da üretilmiş evrene (`manufactured_universe`) bağlanır; ölçüme bağlanırsa geçerlemeye, üretilmiş evrene bağlanırsa belirsizlik kalibrasyonuna sayılır.

3. **Merdiven korunur.**
   - `solution_verified` basamağına `gauss_richardson` eklenir.
   - `validated` basamağına `validation_set`, `crps` ve `energy_score` eklenir; bunlar yalnızca ölçüme bağlıyken sayılır.
   - `uq_checked` bayrağına `sbc`, `crps` ve `energy_score` eklenir; bunlar yalnızca üretilmiş evrene bağlıyken sayılır.

4. **Güvence profili.** Merdivenin yanında her iddia sekiz boyutta ayrı ayrı değerlendirilir. Bu boyutlar NASA-STD-7009B'nin güvenilirliği ayrıştırmasından ve NIST'in dijital ikizlerde VVUQ'yu yaşam döngüsüne yayma önerisinden esinlenir. Kodlama YKN'nindir.
   - Kod doğrulaması: `order`, `metamorphic`, `invariant`
   - Çözüm doğrulaması: `grid`, `lsq_grid`, `gauss_richardson`, `effectivity`
   - Sayısal güvenilirlik: `precision`, `mca`
   - Biçimsel güvence: `enclosure` ya da bir `formal_proof` kaydı. YKN rigörü yeniden denetleyemediği için bu boyut yalnızca bağımsız incelenmiş bir kayıtla (`effective_trust` = `independently_reviewed`) `met` olur; incelenmemiş kayıtla `claimed` olur.
   - Belirsizlik kalibrasyonu: `coverage`, `sbc`, `nees`, `online_coverage`, üretilmiş evrende `crps` ve `energy_score`
   - Fiziksel geçerleme: `validation`, `area`, `validation_set`, ölçüme karşı `crps` ve `energy_score`
   - Uygulanabilirlik: iddianın bütün kapsamını kapsayan, geçen bir kayıt
   - Güncel geçerleme (`current_validation`; ilk adı `continuous_validation`): kodun bugünkü hâli için bir fiziksel geçerleme var mı; yalnızca bayat geçerleme varsa `stale`. Bu boyut izleme yapmaz: sensör ya da model sapmasını saptamaz, güveni zamanla düşürmez, yeniden geçerlemeyi kendiliğinden başlatmaz, çalışma koşullarının değişimini izlemez.

   Her boyut `met`, `failing`, `stale` (yalnız güncel geçerleme), `claimed` (yalnız biçimsel güvence) ya da `open` olur. Boyutlar tek bir puana toplanmaz. `verification coverage` çıktısı profili verir ve `failing`, `stale` ya da `claimed` boyutları satır satır yazar.

5. **Kaynak arşivi.** Okunan kaynaklar `sources/pdf/` altında yerel kopya olarak saklanır ve depoya girmez. Liste ve özetler `sources/manifest.json` dosyasındadır.

## Uygulanmayanlar

- **Discriminative calibration** (Yao ve Domke, NeurIPS 2023): sınıflandırıcı eğitmek gerekir, denetim bunu yeniden hesaplayamaz.
- **Kennedy–O'Hagan Bayesçi model uyumsuzluğu:** GP ile kalibrasyon gerektirir ve parametrelerle uyumsuzluk birbirine karışır (Brynjarsdóttir ve O'Hagan 2014, atıflardan okundu). `validation_set`, model hatasını her koşulda parametrik olmayan bir aralık olarak verir ve sistematik sapmayı işaretler; YKN'nin yapabileceği budur.
- **Eça ve Hoekstra 2014:** birincil kaynak açılamadı, sürüm `pending` kalır.
- **Metamorfik ilişkilerin otomatik üretimi:** okunan kaynak bunu "devam eden çalışma" olarak sunuyor; YKN ilişkiyi testin yazmasını ister.
- **MAVM:** kaynak açılamadı.
- **Formal reachability:** çarpışma olasılığı vermez; sonucu yalnızca `enclosure` olarak kaydedilebilir.

## Gerekçe

Bir kanıt, denetim onu ham sayıdan yeniden hesaplayabildiği ölçüde güçlüdür. Bu yüzden yöntemin kendisini içeride çalıştırmak yerine, her yöntemin denetlenebilir bir ölçütü uygulandı. Profil, tek bir seviyenin gizlediği zayıflığı gösterir. Örneğin doğrulanmış ama kalibre edilmemiş bir model, merdivende 4. basamakta görünürken profilde "belirsizlik kalibrasyonu: açık" olarak görünür.

## Sonuçlar

- Yeni bağımlılık yoktur. `ykn.evidence.reliability` ve `ykn.evidence.studybase` saf modüllerdir ve yalnızca standart kütüphaneyi kullanır. Ortak okuma yardımcıları döngüsel içe aktarmayı önlemek için `order.py`'den `studybase.py`'ye taşındı; davranış değişmedi.
- `precision` çalışması, 53 bit ve altındaki sonuçları ikili değerleriyle karşılaştırır, çünkü koşu dosyası kayan noktalı sayıları en kısa ondalık yazımla saklar. Bu sorun yazım sırasında bulundu.
- (Bu madde [ADR-0040](ADR-0040-extrapolated-limit.md)'a kadar geçerliydi.) `gauss_richardson`'da ölçek, kaynağın denklem 8'deki gibi kestirimden çıkarılır; `(r, ℓ)` seçimi `-n log σ_n² - log det K` ile yapılır. Okunduğu biçimiyle denklem 10'da ölçek yoktur. Bu yüzden seçim `f`'nin birimine bağlı kalıyordu: bağımsız incelemede, yakınsamayan bir veri yalnız birimi değiştirilince `verified` aldı. Profilli biçim `f` ve `h` birimlerinden bağımsızdır; limit ve varyans da bağımsızdır. Koşullanma kuralı Gauss korelasyon matrisine uygulanır: Cholesky köşegeni `1e-7`'nin altına düşen `ℓ` atlanır. `h^r` çarpanı sınamaya katılmaz, çünkü o koşullanmayı değil ölçeği ölçer. Bu kurallar YKN'nindir.
- Bağımsız inceleme ayrıca şunları buldu; hepsi düzeltildi ve her biri için regresyon testi yazıldı:
  - `decimal` taşması denetimi durduruyordu;
  - ölçüme karşı bir CRPS `uq_checked` bayrağını açıyordu;
  - `nees` ve `online_coverage` üretilmiş oracle ile `experimental_validation` kaydını destekliyordu;
  - merdivenle profil, başarısız ölçüm kayıtlarında ayrışıyordu;
  - sürekli geçerleme, başarısız ya da itirazlı bayat kayıtları sayıyordu;
  - NumPy tamsayıları ve `Decimal` değerleri koşu dosyasına bozuk yazılıyordu;
  - tek bir çalışma denetimi saatlerce meşgul edebiliyordu (artık enerji skoru en çok `1e8` uzaklık terimi, NEES en çok `2.5e7` ayrıştırma terimi);
  - `tools/sources.py`, `sources/` dışına yazabiliyordu.
- Verinin desteklemediği bir hükmü engelleyen kurallar YKN'nindir:
  - özdeş MCA örnekleri `not_verified` alır, çünkü rastgele yuvarlamanın kapalı olduğu ayırt edilemez;
  - her sayımı içeren bir SBC bandı ve tüm bölmelere izin veren `max_outside` `invalid` alır;
  - `max_gap`, `min(α, 1-α)` değerinden küçük olmalıdır, yoksa hep kapsayan ya da hiç kapsamayan bir yöntem geçer;
  - `validation_set` aynı koşulu iki kez kabul etmez.
- Açık kalanlar:
  - CRPS ve enerji skoru, beyan edilen bir `max_score` ile değerlendirilir; bir başvuru tahminine göre beceri skoru yoktur;
  - metamorfik çalışmada tek vaka, değişmezde iki örnek yeterlidir;
  - `systematic_model_error` raporlanır ama hükmü değiştirmez;
  - `chi_square_quantile` `1-1e-12` olasılıkta yaklaşık `2e-6` göreli hata verir.
- Eşiklerin beyan edilmesini, profilin kodlamasını ve `validated` basamağının genişletilmesini depo sahibi 25 Aralık 2026'da kabul etti.

## Dış inceleme (19 Aralık 2026)

Bir dış inceleme dört güvence açığı ve bir CI hatası bildirdi. Beşi de yeniden üretildi:

| Bulgu | Yeniden üretim | Karar |
|---|---|---|
| A. 53 bitte 1000, 113 bitte 1 veren bir hesap (doğrusu 1) `verified` alıyordu | `verified` | `production_bits` zorunlu; üretim duyarlığındaki sonuç da toleransa uymalı. Bağımsız inceleme ilk düzeltmede bir açık daha buldu: 24 bitlik "0.1" çift duyarlıklı sayı gibi okunuyordu (hata 5,6e-17 göründü, gerçeği 1,49e-8). Artık her sonuç kendi bit sayısına yuvarlanıyor. `production_bits` beyandır; YKN yöntemin gerçekte hangi tür ile koştuğunu göremez |
| B. Hayalî bir araç adı ve sertifikasız sıfır genişlikli aralık `verified` alıyordu | `verified` | `certificate` (SHA-256) ve `certificate_path` zorunlu; denetim projedeki dosyayı özetler, uymazsa `invalid` ve `SE4014`. Bu, dosyanın değişmediğini gösterir; içindekinin rigörlü olduğunu göstermez. Bu yüzden biçimsel güvence yalnızca bağımsız incelemeyle `met`, yoksa `claimed` |
| C. 200 sıra, 100 değerin yalnız 10'unda; 10 bölmenin her birinde 20 sayım; `verified` | `verified` | İki ek test, her biri `1 - band`'in yarısıyla: `L+1`'i bölen her ince çözünürlükte ve her zaman tam çözünürlükte Bonferroni düzeltmeli hücre denetimi; `L+1` sıra üzerinde Pearson ki-kare, p-değeri tohumlu Monte Carlo ile. Bağımsız inceleme ilk düzeltmede iki açık buldu: `bins = L+1` iken tam çözünürlük atlanıyordu; 100 değerin 25'ine ya da 50'sine yayılmış sıralar hücre testinden kaçıyordu. Beşi de artık `not_verified`. Düzgün sıralarda iki ek testin birlikte reddetme oranı 300 tohumlu koşuda 0,023 (band 0,95, N 200 ve 1000) ve 0,003 (band 0,99) çıktı; sınırlar 0,05 ve 0,01. En kötü süre 5,8 s (`L+1` = 720720, N 10000) |
| D. Sürekli geçerleme gerçek zamanlı değil | Doğru: yalnızca güncel bir geçerleme kaydına bakıyordu | Boyutun adı `current_validation` oldu ve sınırları yazıldı. Sapma saptama, zamana bağlı güven kaybı, kendiliğinden yeniden geçerleme ve çalışma koşulu izleme `pending` |
| CI: `bundle.py` iki tip hatası | mypy 2.5.0 ile 2 hata; yerel mypy 2.1.0 hata vermiyordu | `normalize` sonucu tür daraltılarak döndürülür. 7446551, a58337f ve 9db3c30 itildikten sonra CI sonucuna bakılmamıştı; üç koşu da bu adımda kırmızıydı |

Kanıt: `tests/unit/test_reliability.py` ve `tests/unit/test_vv_level.py` içindeki "external review of 19 December" bölümü.

## Geri alma

Bu bölüm kabulden önce, 25 Aralık 2026'da eklendi; karar maddeleri değişmedi.

- On üç çalışma türü `ykn.evidence.reliability` içindeki `JUDGES` ve `FITS` tablolarındadır. Bir tür silinirse onu taşıyan geçen kayıtlar `SE4014` alır ve sayılmaz; öteki türler etkilenmez.
- Merdiven eski hâline, `gauss_richardson`, `validation_set`, `crps`, `energy_score` ve `sbc` türleri basamak kurallarından çıkarılınca döner.
- `assurance_profile` yalnızca rapor üretir, desteğe karar vermez. Kapsamlı profil (ADR-0021) aynı sekiz boyutu kullandığı için boyutlar onunla birlikte silinir.
- `mca` ve `gauss_richardson` kuralları ADR-0039 ve ADR-0040 ile değişti; o iki karar geri alınırsa buradaki eski kurallar ve onların ölçülmüş yanlış kabulleri geri gelir.
- Kaynak arşivi (`sources/`) bağımsızdır.
