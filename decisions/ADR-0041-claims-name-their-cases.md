# ADR-0041: İddia hangi durumlar için kurulduğunu söyler

Durum: Kabul edildi (2026-12-25; 2026-12-24'te önerildi ve uygulandı) · Tarih: 2026-12-24 · Karar sahibi: depo sahibi

## Bağlam

YKN'yi ilk kez kuran biri gibi küçük bir proje denendi. Yörünge periyodunu veren fonksiyona bilerek yanlış bir formül yazıldı: `a³` yerine `a²`. Tek test `a = 1`, `mu = 1` değerlerinde koştu; bu değerlerde iki formül aynı sonucu verir. Denetim iddiayı `supported` saydı; `ykn verification assertable` da iddianın bütün hedefinde kurulduğunu yazdı (`established`).

Neden, kapsamı boş iki şeyin birbirini örtmesiydi. İddia hangi durumlar için kurulduğunu yazmamıştı, test de hangi durumda koştuğunu yazmamıştı. `contains({}, {})` bu iki sessizliğe `true` yanıtı veriyordu.

| İddia | Test | Eski yanıt |
|---|---|---|
| Durum yazmıyor | Durum yazmıyor | `supported` |
| Durum yazmıyor | Durum yazıyor | `unsupported` |
| Durum yazıyor | Durum yazmıyor | `unsupported` |
| Durum yazıyor | Durum yazıyor | Kapsamların karşılaştırması belirler |

En az şey söyleyen en olumlu yanıtı alıyordu. Bu, "eksik bilgi hiçbir zaman geçti sayılmaz" kuralına ([SSS-PRV-003](../provenance/04_evidence.md)) aykırıdır. Öteki yönde kural zaten vardı: kapsam yazmayan bir iddia her durum için kurulmuş sayılır ve herhangi bir yerdeki başarısızlık onu çürütür ([ADR-0022](ADR-0022-refuting-failures.md)). Bileşim de kapsamı olmayan bir iddiaya dayanmayı reddediyordu ([ADR-0029](ADR-0029-composition.md)).

Sözleşmedeki iddia (`required_claims`) kapsam yazamıyordu; kapsam yalnızca ayrı bir iddia dosyasına yazılabiliyordu. Yeni gelenin ilk iddiası bu yüzden hep kapsamsızdı.

## Karar

1. **Durum adlandıran kanıt, kapsamı olmayan iddiayı desteklemez.** `code_test`, `benchmark`, `independent_numerical_test`, `convergence_study`, `experimental_validation` ve `certified_numeric_bound` kayıtları koştukları durumlar hakkındadır. İddia hangi durumlar için kurulduğunu söylemiyorsa bu kayıtların yeri `unknown` olur. Denetim `SE4025` verir: `development` altında uyarı, `release` altında hata. İleti, kapsamın nasıl yazılacağını bir örnekle gösterir.

2. **Önermenin kendisi hakkındaki kanıt destekler.** `formal_proof`, `analytic_derivation` ve incelemeler durum adlandırmaz; kapsamı olmayan iddiayı eskisi gibi destekler.

3. **Başarısızlık eskisi gibi sayılır.** Kapsamı olmayan iddiayı, nerede olursa olsun, kalan bir kayıt çürütür.

4. **Sözleşme kapsam yazabilir.** `required_claims` içindeki iddia isteğe bağlı `scope` alır. Böyle bir sözleşmenin şema sürümü `1.3`tür; eski bir okuyucu onu kapsamsız sanmak yerine reddeder. İddia dosyası ile sözleşme farklı kapsam yazarsa `SE1001`; yalnızca biri yazarsa o geçerlidir.

5. **Kapsam yazmayan işaret, testin gözlediğini kullanır.** `ykn_claim` işaretinde `scope` yoksa kaydın kapsamı `observe` ve `observe_scenario` ile bildirilen değerlerdir. Aynı değerleri iki kez yazmak gerekmez.

6. **Yan dosya koda bakar.** Yan dosyadaki `implementations` girdisi `backend` ve `source_digest` yazmayabilir; ikisi de taranan koddan alınır. Yan dosyanın bildirdiği fonksiyon sınıflandırılmış sayılır; public olmasa da (`_` ile başlasa ya da `__all__` listesinde bulunmasa da) kodu bulunur. Böylece kaynak koda dokunmadan iddia yazılabilir ve dosya her kod değişikliğinde eskimez. Adı kaynak köklerinde bulunmayan ve `backend` ile `source_digest` yazmayan girdi `SE1001` alır; ileti eksik alanı değil bulunamayan fonksiyonu adlandırır.

7. **Planın ilk adımı kapsamdır.** `verification plan` bu iddialar için yeni test istemez; önce kapsamı ister ve o güne kadar geçen testlerin koştuğu durumları yanında gösterir (`state_target`). `verification compile` aynısını yöntemin girdileriyle birlikte yazar.

## Reddedilen seçenekler

- **Testin koştuğu durumları iddianın kapsamı saymak.** İddia o zaman gösterilmek isteneni değil, gösterileni söylerdi ve her yeni test iddiayı sessizce değiştirirdi. Durumlar bunun yerine öneri olarak gösterilir.
- **Desteği bırakıp yalnızca uyarmak.** `assertable` yanlış formül için `established` demeyi sürdürürdü.
- **`scope` alanını zorunlu yapmak.** İspatla ya da incelemeyle desteklenen iddiada durum yoktur; ayrıca eski sözleşmelerin hepsi geçersiz olurdu.

## Etkisi

- YKN'nin kendi testlerinden 107'si bu boşluğa dayanıyordu; hepsine durum yazıldı.
- Uncertis'in tam kaydında (9.248 iddia, iki politika) hiçbir destek durumu değişmedi. Kapsamı olmayan tek iddia zaten `unsupported` idi; şimdi `SE4025` de alıyor.
- Kapsamı olmayan bir iddiası testle desteklenen projelerde bu iddia `unsupported` olur. Çözüm kapsamı yazmaktır; kayıtlar değişmez.
- Kapsamlı güvence kurallarının sürümü `scoped-assurance/3`, Rust çekirdeğinin politika sürümü `ykn-local/5` oldu.

## Kapsam dışı ve açık kalanlar (`pending`)

- Kapsamın doğru seçilip seçilmediğini YKN bilemez. Üç nokta seçilmiş bir iddia o üç nokta için gösterilir; aralarındaki değerler hakkında bir şey söylemez.
- Bir boyutu hiç yazmayan iddia ("her `mu` için" demeden yalnızca `a` yazan) bugünkü kurallara göre değerlendirilir: test o boyutu yazdıysa sonuç `unknown` olur ([kapsam cebiri](../provenance/04_evidence.md)).

## Geri alma

Kural `ykn.evidence.records.names_no_case` içindedir ve üç yerden çağrılır: denetim, kapsama raporu, Rust çekirdeği. Kayıtların biçimi değişmedi.

## Sonuçlar

- Davranış değişikliği: yukarıdaki tablonun ilk satırı artık `unsupported` verir.
- Kanıt: `tests/integration/test_claims_name_their_cases.py` (yanlış formülün öyküsü, yan dosya, gözlenen kapsam; gerçek pytest koşularıyla), `tests/unit/test_evidence_audit.py`, `native/crates/kernel` içindeki `a_test_does_not_show_a_claim_that_names_no_case`.
