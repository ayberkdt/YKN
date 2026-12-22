# ADR-0026: Türev kodunun ve hedef niceliğin doğrulanması

Durum: Önerildi (2026-12-22) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

Bir hesabın sonucu çoğu zaman çözümün kendisi değil, ondan çıkarılan tek bir sayıdır: sürükleme, varış konumu, maliyet. YKN'de bu sayıyla ilgili tek çalışma `effectivity` idi ve gerçek hatanın bilindiği problemlerde işe yarıyordu. Üç soru denetlenemiyordu: türevi veren adjoint kod doğru mu, bildirilen yönlü türev fonksiyonla tutarlı mı, kesin değer bilinmezken hedef niceliğin hata kestirimine güvenilebilir mi.

## Kaynaklar ve okunma derecesi

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Giles ve Pierce, "An introduction to the adjoint approach to design", rapor 00/04, 2000 | Bölüm 2.2, 2.6 ve 2.8 (s. 3, 6 ve 10); sahibin Drive kopyasının metni | `vᵀf = vᵀAu = (Aᵀv)ᵀu = gᵀu` eşliği; elle yazılmış adjoint kodun `uᵀ(Lᵀv) = vᵀ(Lu)` özdeşliğiyle doğrulanması |
| pyadjoint, `pyadjoint/verification.py`, `taylor_test` (1b85329) | Fonksiyonun tamamı | Taylor kalanı ve adım dizisi; kalan `10⁻¹⁵`in altındaysa verilen uyarı |
| Chaudhry ve Collins, arXiv:2003.03399 | ADR-0020'de okunan yerler | Kestirimin gerçek hataya oranı |

Türev hatasının kestirim formülü ve `goal` çalışmasının kuralları YKN'nindir.

## Karar

1. **`adjoint` çalışması.** Test her durum için `u`, `forward` (kodun verdiği `Lu`), `v` ve `adjoint` (kodun verdiği `Lᵀv`) vektörlerini bildirir. Denetim iki iç çarpımı kesin aritmetikle kendisi kurar ve farkı `max(‖v‖‖Lu‖, ‖Lᵀv‖‖u‖)` değerine oranlar; her oran `tolerance`ı aşmıyorsa hüküm `verified`. Hatası `E` olan bir adjoint kod `vᵀEu` kadar sapar; bu sayı yalnızca özel vektörlerde sıfırdır, bu yüzden vektörler rastgele çekilmelidir.

2. **`taylor` çalışması.** `J(m)`, yönlü türev `dJ·h` ve en az üç adımda `J(m + εh)` bildirilir. Kalan ikinci mertebeyle, ikinci türev de verildiyse üçüncü mertebeyle küçülmelidir. Mertebe tek başına küçük bir türev hatasını göstermez: hata `ε` ile, asıl kalan `ε²` ile küçülür ve büyük adımlarda ikincisi baskındır. Denetim bu nedenle en küçük iki adımdan türevin hatasını da çözer:

   `d = (q^p·r₂ − r₁) / (ε₁·(q^(p−1) − 1))`, burada `q = ε₁/ε₂`.

   Hüküm iki koşul ister: son iki mertebe `tolerance` içinde ve `|d|`, `max_derivative_error · |dJ·h|` değerini aşmıyor. `J`nin yuvarlama düzeyine inmiş bir kalan mertebe göstermez ve `not_verified` verir; doğrusal bir fonksiyon `adjoint` çalışmasıyla sınanır.

3. **`goal` çalışması.** Üç ya da daha çok ızgarada hedef niceliğin değeri ve hata kestirimi bildirilir; kesin değer gerekmez. En ince ızgaranın düzeltilmiş değeri başvurudur. Kaba ızgaralarda `(başvuru − değer) / kestirim` oranı 1'e `tolerance` kadar yakın olmalıdır.

   Bütün ızgaralarda aynı miktarda yanılan bir kestirim bu oranı bozmaz. Bu yüzden değerlerin yakınsama mertebesi ile kestirimlerin küçülme mertebesi de karşılaştırılır; ikisi `order_tolerance`tan çok ayrılırsa kestirimin bir kısmı ızgarayla kaybolmuyor demektir. En ince değerin hatası `(1 + tolerance)·|kestirim|` alınır ve `error_bound` ile karşılaştırılır.

4. **Yer.** `adjoint` ve `taylor` kod doğrulaması, `goal` çözüm doğrulaması boyutunu karşılar. `goal` bir `convergence_study` kaydıdır ve V&V merdiveninde öteki ızgara çalışmalarıyla aynı basamaktadır.

## Reddedilen seçenekler

- **Yalnızca mertebeye bakan Taylor testi:** `e^x` örneğinde binde bir yanlış bir türev, 0,4'ten başlayan adımlarda ±0,2 toleransla geçti.
- **Türevi sonlu farkla karşılaştırmak:** adımın seçimi sonucu belirler ve testin yazarına kalırdı; kalanın mertebesi seçimi görünür kılar.
- **Kestirimi formel mertebeye bağlamak:** hedef niceliğin mertebesi çözümünkinden yüksek olabilir ve yönteme göre değişir. İki gözlenen mertebenin tutarlılığı bu bilgiyi gerektirmez.

## Kapsam dışı ve açık kalanlar (`pending`)

- Bileşen başına kestirim ve ızgara uyarlama.
- Üç ızgaradan sabit olmayan inceltme oranı.
- Kestirimin yanlış ama kendi içinde tutarlı bir sınıra yakınsaması: `goal` bunu ancak değerlerin kendi mertebesiyle çeliştiğinde görür.
- Sahibin Drive kopyası arşive alınmadı; özeti hesaplanmadı.

## Geri alma

Üç çalışma türü eklemedir; silinirse onları taşıyan kayıtlar `SE4014` alır.

## Sonuçlar

- Yeni bağımlılık ve şema değişikliği yoktur.
- Kanıt: `tests/unit/test_goals.py` (24 ögeli bir matriste milyonda bir hatalı tek ögenin yakalanması, iç çarpımın kesin kurulması, türev hatasının Cramer kuralıyla karşılaştırılması, yamuk kuralında kestirimin gerçek hatayı sınırlaması, sabit kaymalı kestirimin reddi), `tests/integration/test_verification_studies.py::test_goal_and_derivative_studies_raise_their_dimensions`.
