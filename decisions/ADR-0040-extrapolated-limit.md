# ADR-0040: Ağ yakınsamasında limitin aralığı

Durum: Kabul edildi (2026-12-25; 2026-12-23'te önerildi ve uygulandı) · Tarih: 2026-12-23 · Karar sahibi: depo sahibi

## Bağlam

`gauss_richardson` çalışması bir niceliğin birkaç ağdaki değerlerini alır, ağ sınırsız inceltilse varılacak limiti kestirir ve limitin bulunduğu aralığı bir olasılıkla verir ([ADR-0020](ADR-0020-assurance-profile.md)). Aralık yeterince darsa hüküm `verified` olur ve iddianın çözüm doğrulaması karşılanmış sayılır.

Limiti önceden bilinen verilerle yapılan ölçümde aralık söylediğini tutmadı. Gerçek mertebe beyan edilen iki mertebenin arasındayken %95'lik aralık limiti neredeyse her denemede dışarıda bıraktı. Limiti olmayan veriler de geçti: `ln(1/h)` ile sınırsız büyüyen değerler her denemede, salt gürültü ağ sayısına göre denemelerin %45 ile %89'unda `verified` aldı. Bütün ağlar aynı değeri verdiğinde aralığın genişliği sıfır çıktı ve hüküm yine `verified` oldu.

Nedenlerin hepsi ADR-0020'deki uygulamadan geliyordu:

- **Hatadan daha düzgün bir çekirdek seçilmişti.** Kaynağın iki örneğinde de gerçek limit, Gauss çekirdeğiyle bulunan kestirimden yaklaşık yedi standart sapma uzaktadır (şekil 2 ve 3). Kaynağın aralıkla ilgili önermesi hataya uygun düzgünlükte bir çekirdek ister; yazarlar iki örnekte Gauss çekirdeğinin buna uymadığını yazar, vaka çalışmasında da onu denemez.
- **Kestirilen ölçek kesinmiş gibi kullanılıyordu.** `σ` üç dört değerden bulunup normal dağılıma konuyordu. Model tam doğru olsa bile üç ağda %95'lik aralık %75 oranında tutar.
- **Tek model seçiliyordu.** En olası mertebe alınıyor, öteki mertebeler ve yakınsamama olasılığı hesaba katılmıyordu.
- **Hangi değerin kullanıldığı sorulmuyordu.** Hüküm yalnızca limitin ne kadar iyi bilindiğine bakıyordu. En ince ağın değeri limitten %3 uzakta olsa da, limit %1 içinde bilindiği için %1'lik sınır geçiliyordu.

## Kaynaklar ve okunma derecesi

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Oates, Karvonen, Teckentrup, Strocchi ve Niederer, "Probabilistic Richardson Extrapolation", JRSS-B 87:457 (2025) | arXiv:2401.07562v1, s. 7–26 ve 32–33; sayfanın kendisi | Model (denklem 3), limit ve varyansı (6), aralık (7), ölçek (8), mertebenin seçimi (10), aralığın güvencesi (önerme 9), Matérn çekirdekleri (Ek A) |

Önerme 9, aralığın gerçek hatadan daha hızlı daralmadığını söyler; doğru boyda olduğunu söylemez ve yazarlar bunu ayrıca belirtir. Bu yüzden aralığın ne sıklıkla tuttuğu ölçüldü. Kararda "YKN" yazan maddeler kaynakta yoktur.

## Karar

1. **Hüküm.** `verified` şunu söyler: değerler en az `confidence` olasılıkla yakınsıyor ve kullanılan değer limitten göreli olarak en çok `error_bound` kadar uzakta. Kullanılan değer `reported` ile beyan edilir: `finest` en ince ağın değeridir ve beyan yoksa bu sayılır; `limit` kestirilen limittir. (YKN)

2. **Çekirdek.** Kaynağın Ek A'sındaki Matérn çekirdekleri kullanılır. Düzgünlük, vaka çalışmasındaki gibi 0, 1 ya da 2'dir.

3. **Ölçek.** Limit için ve `ln σ` için düz önsel dağılım alınır. Limit bu durumda `n − 1` serbestlik dereceli Student dağılımına uyar. (YKN)

4. **Tek model seçilmez.** Mertebenin, düzgünlüğün, uzunluğun ve gürültü düzeyinin bütün birleşimleri, verinin onlara verdiği ağırlıkla hesaba katılır. Mertebeler beyan edilen en küçüğün yarısından başlar ve en büyüğüne kadar en çok 1/4 adımla denenir; sınırlar ve tekillikler yakınsamayı yavaşlatabilir. (YKN)

5. **Değerler yakınsamıyor olabilir.** Önsel olasılığın yarısı yakınsamayan modellerindir: ağdan bağımsız saçılma, ağ inceldikçe küçülmeyen düzensiz değişim, sınırsız süren düzgün büyüme ve denenen bütün mertebelerden yavaş bir eğilim. Bu modellerde kalan olasılık `1 − confidence`a ulaşırsa aralık verilmez ve hüküm `not_verified` olur. (YKN)

6. **Izgara değerlerinin arası.** Gerçek mertebe denenen iki mertebenin arasındaysa ikisi de veriye tam uymaz, ama yakın olanı kesinmiş gibi öne çıkar. Bu yüzden aralığın her ucunda bir model, komşu mertebenin limitine yarı yola kadar en elverişsiz yerde sayılır. (YKN)

7. **Girdi sınırları.** En çok 16 ağ ve 8. mertebe; en kaba ağ en incenin en çok 10¹² katı olabilir. Bütün ağlar aynı değeri verirse hüküm `invalid` olur.

## Ölçüm

[`benchmarks/extrapolation_coverage.py`](../benchmarks/extrapolation_coverage.py) gerçeği bilinen 18 tür veri üretir ve hükmü gerçekle karşılaştırır. On altı türün limiti 1'dir, ikisinin limiti yoktur. Aşağıda her tür ve ağ sayısı için 200 çalışma vardır; inceltme oranı 2, mertebeler 1 ve 2, `confidence` 0,95, `error_bound` 0,05'tir. "Eski" sütunlar aynı verinin `e3c7b3a` sürümündeki sonucudur. Her hücre dört, beş, altı ve sekiz ağdaki en küçük ve en büyük orandır.

| Veri | Aralık kaçırdı (%), eski | yeni | Yanlış `verified` (%), eski | yeni | `verified` (%), yeni |
|---|---|---|---|---|---|
| 1. ya da 2. mertebe ve iki üst terim | 0–81,5 | 0–1 | 0–21 | 0 | 43–100 |
| 2. ve 4. mertebe | 0–93 | 0 | 0 | 0 | 72–100 |
| 2. mertebe, altında küçük bir 1. mertebe | 0–97 | 0–4,5 | 0 | 0 | 83–100 |
| 1,5. mertebe | 100 | 0 | 0–7 | 0 | 82–100 |
| 3. mertebe | 0–100 | 0 | 0 | 0 | 89–100 |
| 6. mertebe | 0 | 0 | 0 | 0 | 85–100 |
| 1 ile 2 arasında bir mertebe | 100 | 0 | 0–7,5 | 0 | 79–100 |
| 0,5 ile 0,95 arasında bir mertebe | 100 | 0 | 13–68 | 0 | 18–81 |
| `exp(−1/h)` | 53–73 | 0 | 0 | 0 | 57–100 |
| `h² cos(6h)` | 0–50,5 | 0 | 0 | 0 | 21–100 |
| 1. mertebe, işareti değişen | 0–100 | 0 | 0 | 0 | 0–58 |
| 2. mertebe, 10⁻⁶ gürültü | 69–100 | 0–7 | 0 | 0 | 100 |
| 2. mertebe, 10⁻⁴ gürültü | 97,5–99 | 0,5–7,5 | 0 | 0 | 98–99 |
| 2. mertebe, altı ondalık basamağa yuvarlanmış | 48–100 | 0–5,5 | 0 | 0 | 100 |
| 1 ile 2 arası mertebe, 10⁻² gürültü | 85,5–98 | 2–5,5 | 0–11,5 | 0 | 9–70 |
| Yalnızca 0,1 gürültü | 60,5–98,5 | 0–1,5 | 24,5–50,5 | 0–1 | 0–1 |
| `ln(1/h)`, limiti yok | 100 | 0 | 100 | 0 | 0 |
| `h^−0,2` ile `h^−0,6` arası, limiti yok | 100 | 0 | 100 | 0 | 0 |

"Yanlış `verified`" sütunu, en ince ağın değeri limitten %5'ten uzakken ya da limit yokken verilen `verified` hükümlerini sayar. Eski yargıç en ince değere bakmıyordu; bu sütundaki oranı bu eksik de büyütüyor.

- Üç ağda yeni yargıç hiçbir çalışmayı doğrulamadı. Eskisi aynı verilerin, türüne göre, %35 ile %100'ünü doğruluyordu.
- İnceltme oranı 1,5 iken aralık en çok %7,5 oranında kaçırdı; yanlış `verified` en çok %0,5 oldu.
- Kaçırma, küçük gürültü taşıyan verilerde %5'lik payı biraz aşıyor. Bu türlerde aralık sınırdan çok daha dardır ve hüküm yanılmadı.

## Reddedilen seçenekler

- **Hükmü her zaman `conditional` yapmak.** Kaynağın önermesi aralığın boyunu güvence altına almadığı için düşünüldü. Ölçüm, düzeltilmiş aralığın tuttuğunu gösterdi.
- **Yalnızca çekirdeği ve dağılımı düzeltmek.** Tek model seçildiği sürece üç ağda aralık denemelerin %28'inde kaçırdı ve sınırsız büyüyen değerler yine kabul edildi.
- **Yakınsamama için sıfırıncı mertebeyi kullanmak.** Bu model sürekli bir fonksiyondur ve birinci mertebeyle yakınsayan verileri de açıklar; olasılığı bu yüzden yanıltıcı çıkıyordu.
- **Ara değer kuralını gürültü düzeyine de uygulamak.** Kaçırma oranını bütün türlerde %5'in altına indiriyor, ama gürültüsüz veride aralığı 3 ile 75 kat genişletiyor.

## Kapsam dışı ve açık kalanlar (`pending`)

- **İncelenen ağların ötesi görülmez.** Hatası `1/ln(1/h)` gibi azalan bir nicelik bu ağlarda yarım mertebeyle yakınsıyor gibi görünür ve aralık yanılır. Beyan edilen en küçük mertebenin yarısından yavaş yakınsama da her zaman ayırt edilemez: yalnızca 2. mertebe beyan edilip gerçek mertebe 0,5 ile 0,95 arasındayken aralık sekiz ağda çalışmaların yarısında kaçırdı. `orders` bu yüzden bir beyandır.
- **Küçük gürültüde düzey tam tutmaz.** Beş ağda ve 10⁻⁶ gürültüde %80'lik aralık yaklaşık %30, altı ağda %99'luk aralık %3 oranında kaçırdı. İnceltme oranı 1,3 ve 4 iken en büyük kaçırma oranı %11–12'dir.
- **Izgaralar ve önsel olasılıklar YKN'nindir.** Yakınsamanın önsel olasılığı 0,3 ile 0,7 arasında değiştirildiğinde ve uzunluklar iki kat sık denendiğinde kaçırma en çok %9, yanlış `verified` en çok %0,3 kaldı. Mertebe adımı 1/8'e indirilince ara değer payı daraldı ve kaçırma %13'e çıktı.
- Tek bir inceltme parametresi vardır; uzay ve zaman adımı birlikte incelenmez.
- Gerçek bir çözücünün ağ çalışmasıyla denenmedi.

## Geri alma

Değişiklik `ykn.evidence.extrapolation` modülündedir. Denetim hükmü ham değerlerden yeniden hesapladığı için kayıtlar değişmez.

## Sonuçlar

- Davranış değişikliği: eski `gauss_richardson` kayıtları yeni kurala göre yeniden değerlendirilir. 1. ve 2. mertebede, inceltme oranı 4'e kadar, üç ağ %95 düzeyi için yetmez; üç ağ için `grid` çalışması durur. Sonuçta `relative_half_width`, `standard_deviation`, `length_scale` ve `profile_likelihood` yerine `reported`, `value`, `relative_error`, `no_convergence` ve `orders_tried` vardır. Uncertis'in kayıtlarında bu çalışma yoktur.
- Aynı veriler `grid` ve `lsq_grid` çalışmalarına da verildi. İkisi de sınırsız büyüyen değerleri hiç kabul etmedi, salt gürültüyü en çok %3 oranında kabul etti; onlarda değişiklik yapılmadı.
- Bir çalışmanın denetimi 0,05–0,8 saniye sürer.
- Kanıt: `tests/unit/test_extrapolation.py`: kaynağın Şekil 2'sinden okunan altı değer, kesin kesir aritmetiğiyle altı model, üç değer için sayısal integral, numpy ve SciPy ile yazılmış ikinci uygulama, yukarıdaki yanlış kabuller ve uç girdiler.
