# ADR-0022: Hedefin içindeki karşı örnek iddiayı çürütür

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

Bir iddia, hedef kapsamındaki her durum için kurulmuş bir önermedir. b19c44a'da başarısız kayıt, geçen kayıtla aynı kurala göre sayılıyordu: kapsamı hedefin tamamını içermiyorsa `out_of_scope` ya da `unknown` oluyordu. Bir aralığın içindeki tek nokta aralığı hiçbir zaman içermez; bu yüzden aralık üzerindeki bir iddiayı hiçbir sınanmış karşı örnek bozamıyordu.

Açık, b19c44a üzerinde gerçek bir proje kuran bir betikle yeniden üretildi (B04). Hedef `e ∈ [0, 9]`; günlükte hedefi örten, geçen bir `certified_numeric_bound` kaydı ve `e = 5` noktasında kalan bir `code_test` kaydı var.

| Denetim | b19c44a | Bu kararla |
|---|---|---|
| `support`, iki politikada | `supported` | `review_required` |
| Tanı | yok | `SE4010`: `development`'ta uyarı, `release`'te hata |
| Kalan kaydın uygulanabilirliği | `out_of_scope` | `applicable` |
| `[0, 9]` senaryosu | `covered` | `failed` |

Aynı kural, kapsam yazmayan sözleşme iddialarını da (`required_claims`) etkiliyordu: iddia her durum için kuruluyken `n = 5`'te kalan bir kayıt `unknown` sayılıyor ve iddia `supported` kalıyordu. Kapsamlı güvence profili (ADR-0021, SA001) başarısızlığı kapsamların kesişmesine göre değerlendirdiği için bu açığı taşımıyordu; açık destek kararında, senaryo kapsamasında ve Rust çekirdeğindeydi.

İkinci bir açık aynı ilkeyi güven düzeyinde bozuyordu (B06). `release`, tasdiksiz (`self_declared`) kaydı saymıyor ve bunu kalan kayda da uyguluyordu. Tasdikli bir `pass` ile aynı kapsamda tasdiksiz bir `fail` bulunduğunda `development` iddiayı `review_required` gösterirken `release` onu `supported` gösteriyor ve tanı vermiyordu. Verisi olmayan kalan bir `convergence_study` kaydı da `release` altında dışarıda bırakılıyordu (`SE4015`).

## Kaynak

Corso ve diğerleri, "A Survey of Algorithms for Black-Box Safety Validation of Cyber-Physical Systems" (arXiv:2005.02979), bölüm 2.3, denklem 3: yanlışlama, güvenlik özelliğini bozan bir yörünge bulma problemidir; bulunan tek yörünge özelliğin sağlanmadığını gösterir. `refutes` kuralının üç değerli biçimi ve destek tablosundaki yeri YKN'nin tasarımıdır.

## Karar

1. **`refutes(hedef, kapsam)`** (`ykn.evidence.regions`). Kalan bir kayıt, koştuğu durumlardan en az birinin bozulduğunu söyler, hangisinin bozulduğunu söylemez. Üç yanıt vardır:

   | Yanıt | Koşul |
   |---|---|
   | `true` | Kaydın koştuğu her durum hedefin içindedir, ya da kaydın kapsamı hedefin tamamını içerir (ADR-0022'den önceki kural) |
   | `false` | Kaydın kapsamı ile hedefin ortak durumu yoktur (`meets`) |
   | `unknown` | İkisi kısmen örtüşür, ya da hedefin bir boyutu kayıtta yazılmamıştır, başka birimdedir ya da başka türdendir |

   Hedefin yazmadığı boyut her değeri tutar.

2. **Uygulanabilirlik.** Konu sürümü güncel olan kalan kayıtta `true` → `applicable`, `false` → `out_of_scope`, `unknown` → `unknown`. Eski sürüme ait kayıt `stale` kalır. Denetim satırı yanıtı `refutes` alanında taşır; öteki sonuçlarda alan `null`dır.

3. **Destek.** Tablonun `fail` sütunu artık başarısızlığın yerini sorar:

   | Gereksinim karşılanıyor | Hedefte `fail` var | `support` |
   |---|---|---|
   | evet | hayır | `supported` |
   | evet | evet ya da belki | `review_required` |
   | hayır | evet | `contradicted` |
   | hayır | hayır ya da belki | `unsupported` |

   Yeri bilinmeyen bir başarısızlık iddiayı çürütmez, ama desteklenmiş de göstermez: gerekçe `KIND: fail that may lie in the target` olur ve `SE4010` verilir.

4. **Senaryo kapsaması.** Senaryonun içinde kalan bir kayıt senaryoyu `failed`, içinde kalmış olabilecek bir kayıt `unknown` yapar; ikisi de geçen kayıttan önce gelir. Satır, başarısızlıkları kapsamlarıyla `failures` alanında listeler. `verification explain` kalan kaydın yanında "fails in it", "fails elsewhere" ya da "may fail in it" yazar.

5. **Yanıt kapısı.** `verification assertable --at` verildiğinde başarısızlık o noktadaysa hüküm `contradicted`, aynı senaryonun başka bir noktasındaysa `not_established` olur ve gerekçe kaydın adını ve yerini yazar. Aralığın tamamı için verilmiş geçen kayıt içinde çürütülmüştür; o kayıt artık sorulan noktayı da göstermez.

6. **Rust çekirdeği** aynı kuralı uygular (`native/crates/kernel`: `refutes`, `decide`, `explain`). İki uygulama ortak tabloyla karşılaştırılır (`native/tests/parity/scope_cases.json`, `decision_cases.json`).

7. **Güven, desteklemek için istenir.** Kalan kayıt güven düzeyine bakılmadan sayılır; `SE4015` yalnızca geçen kayda uygulanır. Rust çekirdeği `unverified_trust` durumunu zaten yalnızca geçen kanıta veriyordu. Kalan bir kayıt gözden geçirilip geçersiz bulunduysa geri çekilir (`revoked`) ya da yerine yenisi konur (`superseded`); bu olaylar günlükte kalır.

## Reddedilen seçenekler

- **Kesişen her başarısızlığı `applicable` saymak:** `{5, 50}` noktalarını koşup kalan bir test yalnızca 50'de kalmış olabilir. Hedef `[0, 9]` için bu, çürütme değil belirsizliktir.
- **Yeri bilinmeyen başarısızlığı yok saymak:** b19c44a'nın davranışıdır; kapsamı yazılmamış kalan bir kaydı görünmez yapar.
- **Kalan testten yerini istemek:** testler başarısızlığın yerini her zaman bilemez. `observe_scenario` ayrı kayıtlar yazdığı için kesin yeri isteyen test onu kullanabilir.

## Geri alma

`refutes` çağrısının `audit.py` ve `coverage.py` içinden çıkarılması önceki davranışa döner ve B04'ü yeniden açar.

## Sonuçlar

- **Davranış değişikliği.** Hedefinin içinde kalan bir kaydı olan iddialar `supported` olmaktan çıkar ve `release` altında `SE4010` ile hata verir. Geliştiricinin makinesinde kalan bir koşunun kaydı da bu etkiyi yapar. Kapsam yazmayan sözleşme iddialarında yeri yazılmış her güncel `fail` artık sayılır.
- Yeni bağımlılık ve şema değişikliği yoktur; var olan kayıtlar yeniden üretilmeden yeni kuralla değerlendirilir.
- Kanıt: `tests/unit/test_refutation.py` (27; `refutes` için durumları tek tek sayan bağımsız bir karşılaştırma dahil), `tests/unit/test_evidence_audit.py` sonundaki on durum, `native/crates/kernel` birim testi ve ortak tablodaki 48 yeni satır. Denetim testlerinin sekizi b19c44a'nın kodunda kalır. `test_what_release_supports_development_supports`, 40 rastgele günlükte `release`in desteklediği her iddiayı `development`ın da desteklediğini denetler.
