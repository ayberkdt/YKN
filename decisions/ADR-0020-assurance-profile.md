# ADR-0020: Güvenilirlik çalışmaları ve çok boyutlu güvence profili

Durum: Önerildi (2026-12-18) · Tarih: 2026-12-18 · Karar sahibi: depo sahibi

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
   | `precision` | Birkaç duyarlıktaki sonucun yüksek duyarlıklı referansa göreli hatası | Kaynak gerekmez |
   | `mca` | Monte Carlo aritmetiği örneklerinden anlamlı basamak, `s = -log10(σ/|μ|)` | Verificarlo, arXiv:1509.01347, denklem 3 |
   | `crps`, `energy_score` | Topluluk tahmininin CRPS'i (sıralı biçim) ve çok değişkenli enerji skoru | Jordan, Krüger ve Lerch, arXiv:1709.04743, denklem 2–3 ve bölüm 5 |
   | `nees` | NEES ya da NIS toplamı ve iki yanlı ki-kare aralığı | Chen ve diğerleri, arXiv:1807.08855, denklem 18–21 |
   | `sbc` | Sıra histogramının kaynaktaki binom bandına göre denetimi | Talts ve diğerleri, arXiv:1804.06788, teorem 1 ve bölüm 4.1 |
   | `online_coverage` | Sırayla verilen aralıkların ıska oranı ve ACI'nin deterministik sınırı | Gibbs ve Candès, arXiv:2106.00170, önerme 4.1 |
   | `effectivity` | Hata kestiriminin gerçek hataya oranı | Chaudhry ve Collins, arXiv:2003.03399 |
   | `enclosure` | Rigoröz bir aracın aralıklarının sırası, genişliği ve raporlanan değeri içerip içermediği | Aracın kendi sertifikası; YKN rigörü yeniden denetlemez |
   | `validation_set` | Birden çok koşulda V&V 20 karşılaştırması ve sistematik model hatası | Dowding, SAND2016-5342C ([ADR-0019](ADR-0019-modern-vv.md)) |
   | `gauss_richardson` | Olasılıksal Richardson kestirimi: GP ile limit ve güvenilir aralık; ölçek profillenir | Oates ve diğerleri, JRSS-B 87:457, denklem 3–8 ve 10 |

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
   - Biçimsel güvence: `enclosure` ya da bir `formal_proof` kaydı
   - Belirsizlik kalibrasyonu: `coverage`, `sbc`, `nees`, `online_coverage`, üretilmiş evrende `crps` ve `energy_score`
   - Fiziksel geçerleme: `validation`, `area`, `validation_set`, ölçüme karşı `crps` ve `energy_score`
   - Uygulanabilirlik: iddianın bütün kapsamını kapsayan, geçen bir kayıt
   - Sürekli geçerleme: güncel bir geçerleme; yalnızca bayat geçerleme varsa `stale`

   Her boyut `met`, `failing`, `stale` (yalnız sürekli geçerleme) ya da `open` olur. Boyutlar tek bir puana toplanmaz. `verification coverage` çıktısı profili verir ve `failing` ya da `stale` boyutları satır satır yazar.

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
- `gauss_richardson`'da ölçek, kaynağın denklem 8'deki gibi kestirimden çıkarılır; `(r, ℓ)` seçimi `-n log σ_n² - log det K` ile yapılır. Okunduğu biçimiyle denklem 10'da ölçek yoktur. Bu yüzden seçim `f`'nin birimine bağlı kalıyordu: bağımsız incelemede, yakınsamayan bir veri yalnız birimi değiştirilince `verified` aldı. Profilli biçim `f` ve `h` birimlerinden bağımsızdır; limit ve varyans da bağımsızdır. Koşullanma kuralı Gauss korelasyon matrisine uygulanır: Cholesky köşegeni `1e-7`'nin altına düşen `ℓ` atlanır. `h^r` çarpanı sınamaya katılmaz, çünkü o koşullanmayı değil ölçeği ölçer. Bu kurallar YKN'nindir.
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
- Eşikler, profilin kodlaması ve `validated` basamağının genişletilmesi sahibin kabulünü bekler.
