# ADR-0033: Bağımsız test aralık beyan edemez

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

SSS-PRV-006 iki şey söylüyor: sınanmış noktalar sürekli bir aralığı kapsamaz, aralık kapsamı yalnızca teorem ya da doğrulanmış kapsama (enclosure) kanıtından gelir. `code_test` ve `benchmark` kayıtlarında kural uygulanıyordu; aralık yazan kayıt şemada reddediliyordu. `independent_numerical_test` için uygulanmıyordu, bir test de bunu bilerek koruyordu.

| Kod | Durum | f1e3f2a'daki sonuç |
|---|---|---|
| E01 | Hedef `x` için [0, 9]; kapsamına [0, 9] yazan tek bir bağımsız test geçti | `supported` |
| E02 | Hedef `x` için {4}; aynı kayıt | `supported`; testin `x = 4`'ü koşup koşmadığı yazılı değil |

Açık [ADR-0032](ADR-0032-joined-support.md) ile büyüyecekti: aralık yazan iki test, aralarında boşluk bırakmadan bütün bir aralığı "göstermiş" olurdu.

## Karar

1. **Yeni kayıt.** `ykn_claim` işareti ve elle kayıt, aralık (`interval` ya da `quantity`) yazan `independent_numerical_test`i reddeder. Koşulan değerler `points` ya da `set` ile yazılır ya da `observe` ile bildirilir.

2. **Eski kayıt.** Günlük yalnızca eklemeli olduğu için aralık yazan eski kayıtlar değiştirilemez. Şema onları okumaya devam eder; yoksa tek bir eski kayıt günlüğü eksik gösterir ve bütün iddiaları düşürürdü. Geçen kayıt iki politikada da sayılmaz (`SE4023`). Hedefin bir noktası için de sayılmaz, çünkü hangi değerleri koştuğu bilinmez.

3. **Kalan kayıt sayılır.** Başarısızlık aralığın bir yerindedir. ADR-0022'nin kuralı değişmez.

4. **Çalışma ve ölçüm.** `convergence_study` ve `experimental_validation` kayıtları aralık yazmaya devam eder ve sayılır. Aynı kuralın metni onlar için de geçerlidir: çalışma da deney de seçilmiş durumlarda koşar. Kapsamlı güvence profili (ADR-0021) ile geçerleme bölgesi kavramı ise aralığa dayanıyor. Denetim bu kayıtları notlarda adlarıyla listeler ve aradaki durumların yazarın yargısı olduğunu söyler.

5. **Plan.** Aralık isteyen adımın `points_only` alanı artık bağımsız testi de sayar.

6. **Rust çekirdeği.** Bellek deposu aynı kaydı `untested_range` diye işaretler ve saymaz.

## Aralık isteyen yazar ne yapabilir

- İddiayı önem taşıyan değerler için kurar.
- `falsify` ile karşı örnek arar. Arama kapsam vermez ama başarısızlık oranını sınırlar ([ADR-0024](ADR-0024-falsification.md)).
- Marjın ne kadar hızlı değişebileceğini biliyorsa aralığı `cover` çalışmasıyla gösterir ([ADR-0035](ADR-0035-cover-study.md)).
- Aralık aritmetiği yapan bir aracın sonucunu `enclosure` çalışmasıyla bildirir (ADR-0020).

## Reddedilen seçenekler

- **Aralıklı kaydı şemada reddetmek:** eski günlükleri okunamaz yapar (2. madde).
- **`development` altında saymak:** kapsam cebiri politikaya bağlı değildir; `code_test` noktaları da iki politikada aynı biçimde kapsamaz.
- **Aralığı koşulan noktalara daraltmak:** kayıt hangi noktaları koştuğunu yazmıyor.

## Kapsam dışı ve açık kalanlar (`pending`)

- `convergence_study` ve `experimental_validation` için aralığın kalıp kalmayacağı sahibin kararıdır. Kapatmak, geçerleme bölgesi üzerine kurulan iddiaları ölçülen koşullara indirger.

## Geri alma

`TESTED_KINDS` kümesinden `independent_numerical_test` çıkarılır ve `SE4023` kaldırılır. Günlükteki kayıtlar değişmediği için eski hükümler geri gelir.

## Doğrulama

[VERIFICATION](../VERIFICATION.md) V-131.
