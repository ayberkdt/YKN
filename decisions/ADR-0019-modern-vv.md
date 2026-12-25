# ADR-0019: En küçük kareler GCI ve ölçüme karşı geçerleme

Durum: Kabul edildi (2026-12-25; 2026-12-18'de önerildi ve uygulandı) · Tarih: 2026-12-18 · Karar sahibi: depo sahibi

## Bağlam

[ADR-0018](ADR-0018-order-verification.md) mertebe doğrulamasını ve üç ızgaralı GCI'yı denetime bağladı. İki boşluk kaldı:

1. **Üç ızgara, saçılan veriyi ve asimptotik bölgeyi sınayamaz.** Üç değer bir gözlenen mertebeyi tam belirler; veri saçıldığında ya da asimptotik bölgede değilse bunu görecek serbestlik kalmaz. ADR-0018'in bağımsız incelemesi, NPARC'ın asimptotik oranının bu yüzden özdeş olarak `|f1/f2|`'ye eşit çıktığını gösterdi.
2. **`validated` basamağı ölçüme bakmıyordu.** Basamak, `experimental_validation` türünde geçen bir kayıtla doluyordu; kaydın bir ölçümle ne kadar uyuştuğu hesaplanmıyordu. Dijital ikiz gibi ölçümle sürekli karşılaştırılan modellerde asıl soru budur.

Depo sahibi 18 Aralık 2026'da "modern yöntemleri ekleyelim, artık daha sağlam dijital ikizler gerekiyor" dedi.

## Kaynaklar ve okunma derecesi

- **En küçük kareler GCI.** L. Eça ve M. Hoekstra, "Discretization Uncertainty Estimation based on a Least Squares version of the Grid Convergence Index", 2nd Workshop on CFD Uncertainty Analysis, Lizbon, Ekim 2006 **[açıldı, bölüm 2, s. 2–5]**: denklem 1–7 ve s. 5'teki yordam. Aynı yazarların 2014 JCP 262:104–130 makalesi (ağırlıklı uyum, sabit mertebeli birinci, ikinci ve birinci+ikinci mertebe uyumları, `Fs = 3`, veri aralığıyla karşılaştırma) **açılmadı**; yalnız arXiv 2611.18763'ün 9. sayfasındaki ikincil anlatımı okundu. Uygulanan, 2006 sürümüdür.
- **Ayrıca:** Oberhagemann, Schmode ve Jensen, "An Evaluation of Verification Procedures", TU Hamburg-Harburg, 2004 **[açıldı]**. Eça–Hoekstra yöntemlerini saçılmış yapay veriyle sınar; en küçük karelerin saçılma kabadan inceye büyüdüğünde daha geniş dağılım verebildiğini gösterir.
- **ASME V&V 20.** Standardın kendisi açılmadı (ücretli). K. Dowding, "Overview of ASME V&V 20-2009", SAND2016-5342C **[açıldı, slayt 8–17]**: `E = S − D`, bağımsız hatalar için `u_val = √(u_num² + u_input² + u_D²)`, `δ_model ∈ [E − u_val, E + u_val]`, "E ve u_val geçerleme ölçütleridir".
- **Alan ölçütü.** S. Ferson, W. L. Oberkampf ve L. Ginzburg, "Validation of imprecise probability models", REC 2008 **[açıldı, bölüm 2, s. 3–4]**: `d(F, S_n) = ∫ |F(x) − S_n(x)| dx`, `S_n(x) = #{X_i ≤ x}/n`. Tek ölçümde `S_n` birim basamaktır; model pahalıysa `F` gerçekleşmelerden kurulan deneysel dağılımdır; iki tekil değerde alan farklarına eşittir.
- **Okunmayanlar.** Düzeltilmiş alan ölçütü (MAVM; Voyles, Roy, Choudhary) **pending**: Virginia Tech PDF'i 404 verdi. Romero'nun "real space" yaklaşımı yalnız slayt olarak okundu, uygulanmadı.

## Karar

1. **`lsq_grid` çalışması** (`observe_lsq_grids`). Dört ya da daha çok ızgara gerekir (2006, dipnot 1). `φ_i = φ_o + α h_i^p` en küçük karelerle uydurulur. `p` taraması `|p| ≤ 8` aralığında 0,005 adımla yapılır, sonra altın oranla inceltilir; her `p` için `φ_o` ve `α` doğrusal en küçük karelerle bulunur. `U_s = √(S²/(n_g − 3))`, `δ_RE = φ_1 − φ_o`, `Δ_M = max|φ_i − φ_j|`. Yordam (s. 5):
   - `0,95 ≤ p < 2,05` ise `U = 1,25 δ_RE + U_s`;
   - `0 < p < 0,95` ise `U = min(1,25 δ_RE + U_s; 1,25 Δ_M)`;
   - `p ≥ 2,05` ise `U = max(1,25 δ*_RE + U_s; 1,25 Δ_M)`; `δ*_RE`, `p = 2` sabit tutulan uyumdan gelir;
   - monoton yakınsama yoksa `U = 3 Δ_M`. Kaynağın ölçütü `p > 0`'dır; YKN `p < 0,005` (bir tarama adımı) değerini de yakınsama saymaz. `φ ~ ln h` gibi limiti olmayan bir niceliğin en küçük kareler minimumu `p → 0`'dadır ve sıfırın hangi yanına düşeceğine yuvarlama karar verir. Bağımsız inceleme bu yolla `verified` alan bir veri buldu. Bildirilen mertebe tarama aralığı `|p| ≤ 8` ile sınırlıdır.

   Kaynak yordamı "nominal olarak ikinci mertebe" yöntemler için verir. Bu yüzden `formal_order` 2 olmalıdır; başka bir değer `invalid` olur. Salınımlı yakınsama ile ıraksama ayrımı (`p*`) uygulanmadı: ikisi de aynı `U`'yu ve aynı hükmü verir. Hüküm YKN'nin kuralıdır: monoton yakınsama ve `U/|φ_1| ≤ error_bound` ise `verified`. Mertebe toleransı beyan edilmez; mertebe güvenlik çarpanını seçer.

2. **`validation` çalışması** (`observe_validation`). `S`, `D`, `u_num`, `u_input`, `u_measured` ve `required` bildirilir. `E` ile `u_val` yukarıdaki gibi hesaplanır ve model hatası aralığı raporlanır. Standart yeterliliği kullanım amacına bırakır. Bu yüzden eşik beyan edilir: `|E| + u_val ≤ required` ise `verified`. Üç belirsizliğin üçü de sıfırsa çalışma `invalid` olur; belirsizliği hiç beyan edilmemiş bir karşılaştırma yargılanmaz. `u_val`, `math.hypot` ile hesaplanır: çok küçük kareler sıfıra düşmez. Yani model hatası aralığının tamamı istenen doğruluğun içinde olmalıdır. Bu kural YKN'nindir, kaynaktan alınmadı. [ADR-0038](ADR-0038-confidence-level.md) kuralı değiştirdi: `u_val` tek standart sapmadır, hüküm artık beyan edilen güvenilirlik düzeyine göre genişletilmiş aralıkla verilir.

3. **`area` çalışması** (`observe_area`). Modelin gerçekleşmeleri ve ölçümler verilir; iki deneysel dağılım fonksiyonu arasındaki alan tam hesaplanır. Alan, niceliğin biriminde `max_area` sınırını aşmıyorsa `verified`. Sınır beyan edilir, YKN'nin kuralıdır.

4. **Eşleşme.** `lsq_grid`, `grid` gibi `convergence_study` kaydını destekler. `validation` ve `area` yalnızca `experimental` oracle'lı `experimental_validation` kaydını destekler. Üretilmiş ya da kesin çözümler gerçek ölçüm yerine geçmez.

5. **Basamak.** `solution_verified` artık `grid` ya da `lsq_grid` çalışmasıyla dolar. `validated` için doğrulanmış bir `validation` ya da `area` çalışması gerekir; `experimental_validation` türü tek başına yetmez. Bu bir davranış değişikliğidir. Çalışmasız bir `experimental_validation` kaydı yine sayılır ve iddiayı destekler, `SE4015` de almaz. Yalnızca 4. basamağa çıkarmaz.

## Gerekçe

Dört ya da daha çok ızgara, saçılmayı `U_s` ile ölçülebilir kılar ve mertebe kuramsal değerden saptığında güvenlik çarpanını büyütür. Bu, üç ızgaranın veremediği bir güvencedir. Geçerleme için V&V 20, sayısal, girdi ve ölçüm belirsizliğini tek bir aralıkta birleştirir; alan ölçütü, model ya da ölçüm bir dağılım olduğunda bunu tamamlar. Eşiklerin beyan edilmesi ADR-0018'in ilkesini sürdürür: kaynağı olmayan bir sayı dayatılmaz, beyan edilen sayı raporda görünür.

## Bağımsız inceleme

Ayrı bir ajan (aynı model ailesi; ortak hata riski kayıtlıdır) değişikliği okudu ve kendi betikleriyle denedi. Yeniden üretilen bulgular düzeltildi ve her biri eski kodda başarısız olan bir regresyon testiyle bağlandı: logaritmik ıraksamanın `verified` alması, `u_val`'ın taşma altına düşmesi, bildirilen mertebenin aralık dışına çıkması, kesin çözüm oracle'lı bir ızgara çalışmasının başarısızlığının `solution_verified` yerine `code_verified` basamağını düşürmesi ve beyan edilen eşiklerin denetim raporunda görünmemesi (çalışmanın `values` alanı artık rapora girer). Tek gözlemle tek ölçüme karşı `area` çalışması kaynağın tanımına uyduğu için kabul edilir; V&V 20 yolundan zayıftır. `u_num`'un bir ızgara çalışmasıyla karşılaştırılmaması açık kalır.

## Sonuçlar

- Yeni bağımlılık yoktur; hesaplar `ykn.evidence.order` içindedir, saf ve yalnızca standart kütüphanedir.
- 2014 sürümü, MAVM, ilişkili hatalarda `u_val` ve çok değişkenli V&V 20.1 uygulanmadı.
- `u_num` beyan edilir. Bir çözüm doğrulaması kaydından otomatik alınmaz; iki kayıt arasında bağ yoktur.
- Kaydın sayıları yöntemin kendisinden geldiğini kanıtlamaz (ADR-0018'deki sınır aynen geçerlidir).
- Eşiklerin beyan edilmesini ve basamak değişikliğini depo sahibi 25 Aralık 2026'da kabul etti.

## Reddedilen seçenekler

Bu bölüm ile altındaki ikisi kabulden önce, 25 Aralık 2026'da eklendi; karar maddeleri değişmedi.

- **Hiçbir şey yapmamak:** `validated` basamağı, ölçümle ne kadar uyuştuğu hesaplanmamış bir kayıtla dolmayı sürdürürdü.
- **Üç ızgarayla yetinmek:** üç değer bir mertebeyi tam belirler; saçılmayı görecek serbestlik kalmaz.
- **2014 sürümünü ikincil anlatımdan uygulamak:** birincil kaynak açılmadı. Okunan 2006 sürümü uygulandı.
- **Kaynağın yordamını her mertebeye uygulamak:** yordam nominal olarak ikinci mertebe yöntemler için verilir; `formal_order` 2 değilse çalışma `invalid` olur.
- **Geçerleme için hazır bir eşik koymak:** standart yeterliliği kullanım amacına bırakır; `required` ve `max_area` beyan edilir.

## Kabul testi

- `tests/unit/test_order.py`: en küçük kareler yordamının dört dalı, kaba kuvvetle bulunan mertebeyle karşılaştırma, logaritmik ıraksamanın yakınsama sayılmaması, V&V 20 karşılaştırma hatası ve `u_val`, alan ölçütünün kapalı biçimleri, `test_validation_studies_back_only_measured_records`.
- `tests/integration/test_verification_studies.py`: `test_a_measured_comparison_reaches_validated`, `test_an_experimental_validation_without_a_study_does_not_validate`, `test_synthetic_data_never_reaches_validated`.

## Geri alma

- `lsq_grid`, `validation` ve `area` yargıçları `ykn.evidence.order` içindeki `_JUDGES` tablosundan silinir. Bu çalışmaları taşıyan geçen kayıtlar tanınmayan bir çalışma taşır, `SE4014` alır ve sayılmaz.
- `validated` basamağı ölçüm çalışması istemeyi bırakırsa kayıt türü tek başına yine yeter ve ikinci boşluk yeniden açılır.
- ADR-0021'in bağımsızlık beyanı ile ADR-0038'in güvenilirlik düzeyi `validation` çalışmasına dayanır; onlarla birlikte ele alınmalıdır.
