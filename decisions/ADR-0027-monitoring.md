# ADR-0027: Kullanımdaki modelin izlenmesi

Durum: Önerildi (2026-12-22) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

Geçerleme çalışmaları modeli ölçümle bir kez karşılaştırır. Kullanım sırasında ölçüm aleti yaşlanır, sistem değişir, girdiler geçerlenen aralığın dışına çıkar. `current_validation` boyutu bunların hiçbirini görmüyordu: yalnızca kodun sürümü değişmemiş bir geçerleme kaydının varlığına bakıyordu ([ADR-0020](ADR-0020-assurance-profile.md)). Sapma saptama, zamanla güven kaybı ve koşul izleme `pending` idi.

Her yeni ölçümden sonra yeniden bakılan bir veri akışında, sabit örnek sayısı için kurulmuş bir güven aralığı ya da test geçerliliğini yitirir. Bu yüzden her adımda birden geçerli araçlar gerekir.

## Kaynaklar ve okunma derecesi

İkisi de bir metin çıkarma aracının aktarımından okundu ([literatür notu](../research/04_literature_2026-12.md), "Yedinci tur").

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Shin, Ramdas ve Rinaldo, arXiv:2203.03532 | Bölüm 2.3, tanım 2.2 (denklem 6), denklem 13–14, önerme 2.3, teorem 2.4 | e-saptayıcı; Shiryaev–Roberts yinelemesi `M_n = L_n(M_{n−1} + 1)`; ortalamanın da e-saptayıcı olması; ortalama koşu uzunluğunun en az `1/α` olması |
| Howard, Ramdas, McAuliffe ve Sekhon, arXiv:1810.08240 | Denklem 1 ve 14, bölüm 2 | Her adımda birden geçerli güven dizisi; iki yanlı normal karışım sınırı; ortalama koşullu ortalama için bağımsızlık gerekmemesi |

Gürültü genişlemesini gören çarpan ve beklenen değerinin sınırı YKN'nindir; ispatı `ykn.evidence.monitoring` modülünün başındadır.

## Karar

1. **`monitor` çalışması.** Test, artıkları (öngörü eksi ölçüm) zaman damgalarıyla bildirir ve şunları beyan eder: gürültü ölçeği `sigma`, kullanımın hoş gördüğü en büyük sistematik hata `max_bias`, yanlış alarmlar arasındaki en kısa ortalama koşu `false_alarm_run`, `confidence`, `max_gap_days`, `valid_days`. Kayıt türü `experimental_validation`, oracle `experimental` olmalıdır.

2. **Alarm.** Denetim on çarpanın ortalamasıyla çalışan bir e-saptayıcı kurar: iki yönde dört farklı büyüklükte ortalama kayması ve iki farklı oranda gürültü genişlemesi. Değişiklik yokken yanlış alarma kadar geçen ortalama adım sayısı en az `false_alarm_run`dır; `n` adımda yanlış alarm olasılığı en çok `n / false_alarm_run`dır. Alarm adımı, değişikliğin başladığı kestirilen adım ve hangi değişikliğin görüldüğü raporlanır.

3. **Ortalama hata aralığı.** Artıkların ortalaması için her adımda birden geçerli aralık hesaplanır. Aralık `[−max_bias, max_bias]` içinde değilse hata küçük gösterilmemiş demektir ve hüküm `not_verified` olur; birkaç ölçümle doğrulanmış sayılmaz.

4. **Koşullar.** `domain` geçerlenen koşulları, her adımın `at` alanı ölçümün koşulunu yazar. Dışarıdaki adımlar istatistiğe girmez; payları `max_outside` değerini aşarsa çalışma kalır. İki ölçüm arasındaki süre `max_gap_days`i aşarsa çalışma yine kalır.

5. **Süre sonu.** Geçen bir izleme son ölçümden `valid_days` gün sonrasına kadar günceldir. `ykn evidence audit` ve `ykn verification` komutlarının yeni `--as-of TARİH` seçeneği verildiğinde bu tarihte süresi bitmiş izleme `stale` olur (`SE4002`), `current_validation` boyutu açılır. Denetim saati kendiliğinden okumaz: aynı girdi aynı raporu verir. Tarih verilmediğinde süresi denetlenmemiş izlemeler raporun notlarında listelenir.

6. **Beyan.** Artığın ortalamasından sapmasının, geçmiş verildiğinde `sigma` ölçekli bir normal değişkenden ağır kuyruklu olmadığı `noise: "sub_gaussian"` ile beyan edilir. Beyan yoksa hüküm `conditional`dır (`SE4016`). Artıkların bağımsız ya da aynı dağılımlı olması gerekmez.

## Reddedilen seçenekler

- **CUSUM ya da Shewhart kartı, benzetimle ayarlanmış eşikle:** yanlış alarm hızı varsayılan dağılıma bağlıdır; e-saptayıcının sınırı bütün alt-Gauss dağılımları için geçerlidir.
- **`sigma`yı veriden kestirmek:** kayan gürültü kestirimi de büyütür ve alarmı gizler. Ölçek beyan edilir, genişlemesi izlenir.
- **Saati okumak:** denetimin sonucu koşulduğu güne göre değişirdi. Tarih isteyen kişinin verdiği bir girdidir.
- **Kendiliğinden yeniden geçerleme:** denetim proje kodu çalıştırmaz. `verification plan`, süresi biten kayıt için `refresh_stale` adımını verir.

## Kapsam dışı ve açık kalanlar (`pending`)

- Gerçek bir sistemle deneme yapılmadı; sınamalar benzetilmiş artıklarla.
- Güvenin zamanla sürekli azalması yok: izleme günceldir ya da değildir.
- Trend kestirimi, birden çok niceliğin birlikte izlenmesi, mevsimsellik.

## Geri alma

`monitor` ve `--as-of` eklemedir. Raporun `as_of` alanı ve yeni not, geri alındığında kaybolur.

## Sonuçlar

- Yeni bağımlılık ve şema değişikliği yoktur. Denetim raporuna `as_of` alanı eklendi.
- Kanıt: `tests/unit/test_monitoring.py`: on çarpanın beklenen değerinin değişiklik yokken 1'i aşmadığı sayısal integralle ve iki değerli gürültüyle; 300 benzetimde yanlış alarma kadar ortalama 126 adım (`false_alarm_run` 40); 3σ kaymanın ve üç kat geniş gürültünün ortalama 15 adımdan kısa sürede bulunması; aralığın 400 akışta her adımda birden kapsaması. `tests/integration/test_monitoring_records.py`: süre sonu ve sapma uçtan uca.
