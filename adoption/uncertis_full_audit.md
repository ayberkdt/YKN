# Uncertis'in bütün test takımıyla denetim: eski ve yeni YKN

22–23 Aralık 2026 · [Uncertis pilotu](uncertis.md) · [F7 ölçümü](uncertis_verification_results.md)

Uncertis'in açık deposundan iki kopya alındı (`a23d718`). Birinde Uncertis CI'ının sabitlediği YKN sürümü (`b19c44a`), ötekinde ADR-0022–ADR-0031'i içeren sürüm (`f1e3f2a`) kuruluydu. İki kopyada da bütün test takımı kanıt kaydıyla koştu ve kayıtlar iki politikayla denetlendi. Uncertis deposuna hiçbir şey yazılmadı.

Bu bir araç ölçümüdür; Uncertis'in doğruluğu hakkında bir hüküm değildir.

## Kurulum

- Makine: 2 çekirdek, 8 GB bellek, Linux x86-64, Python 3.12.3.
- CI yalnızca kopyalarda taklit edildi (`CI=true` ve atılacak bir tasdik anahtarı); kayıtlar bu yüzden `ci_attested`.
- Lean, Matplotlib ve benzeri isteğe bağlı araçlar kurulu değildi.
- Eski sürümlü kopyada test takımı: 20.716 geçti, 360 atlandı, 1 kaldı. Kalan test Matplotlib istiyor; yeni sürümlü kopyada da aynı test kaldı. Yeni sürümlü koşu takımın %99'unda bellek yetmediği için kesildi ve kaydı eksik kalan üç test dosyası ayrıca koşturuldu.
- İki kopyada da 3.955 sözleşme, 9.248 iddia, 9.248 kayıt.

## Hükümler

| Politika | `b19c44a` | `f1e3f2a` | Değişen iddia |
|---|---|---|---|
| `development` | 9.177 `supported`, 71 `unsupported` | aynı | 0 |
| `release` | 9.173 `supported`, 75 `unsupported` | 4.869 `supported`, 4.379 `unsupported` | 4.304 |

- **`development`.** Hiçbir hüküm değişmedi. Yeni sürüm 4.304 `SE4017` ve 2 `SE4018` uyarısı ekledi. 71 desteksiz iddianın 70'inde test atlanmış; kalanı fiziksel ölçüm istiyor (`uncertis.orbital_cubature_transform#collision_validation`).
- **`release`.** Düşen 4.304 iddianın hepsinde tek neden `SE4017`: geçen bağımsız test, oracle'ının sınanan kodla ne paylaştığını yazmıyor. Oracle'ların 2.998'i elle türetme, 1.306'sı bağımsız uygulama. Kural SSS-TST-002'de zorunluydu ama [ADR-0023](../decisions/ADR-0023-common-causes.md)'ten önce denetlenmiyordu.
- **`SE4018`.** `uncertis.orbital_cubature_transform#two_body_tensor_reference` iddiasında sınanan kod ve oracle aynı `kepler_propagate` ile `nominal_state` yardımcılarını kullanıyor. Kayıt bunu kendisi bildirmiş; eski sürüm okumuyordu.
- ADR-0032–ADR-0036 aynı kayıtlarda hüküm değiştirmedi.

## Uncertis'in sahibi için

Uncertis CI'ındaki `ykn` işi kanıt denetimi koşmuyor. ADR-0036'yı da içeren sürümle bu işin beş adımının beşi de kopyada 0 verdi ve katalog bayt bayt aynı kaldı; sürüm yükseltmek işi bozmaz. `release` hükümleri ise 4.304 beyana bağlı. Beyan `science/ykn/cases.json` içindeki `oracle` nesnesine yazılır:

```json
{"oracle": {"kind": "hand_derivation", "revision": "…", "shared_dependencies": []}}
```

Boş liste "hiçbir şey paylaşmıyor" demektir ve yazarın sözüdür. Elle türetilen değer, kodun izlediği makalenin aynı denkleminden geliyorsa o kaynak yazılır. YKN bu listeyi kendisi dolduramaz ve doldurmayı denemedi.

## Denemenin YKN'de bulduğu kusurlar

| Kusur | Ölçülen | Yapılan |
|---|---|---|
| `verification plan --policy release` onarılacak kayıt için yeni test istiyordu | 4.379 "yeni kanıt" adımının 4.378'i yanlış | [ADR-0036](../decisions/ADR-0036-mend-first.md): 4.308 `mend_record`, 70 `run_skipped`, 1 yeni kanıt |
| Planın başlığı boşluğu olmayan iddiaları da sayıyordu | 9.248 adım | 4.380 adım ve ayrıca 4.868 sonraki basamak |
| Denetim metni okunamayacak kadar uzundu | 18.369 satır (`development`), 25.722 satır (`release`) | 166 ve 217 satır, kod başına sayılarla |
| Denetim aynı dosyaları defalarca özetliyordu | 54 s (`b19c44a`), 49–59 s (`f1e3f2a`) | 26 s (`development`), 31 s (`release`); JSON çıktısı aynı |
| Kayıt eklentisi pytest'in açılışını geciktiriyordu | +34 s (`b19c44a`) | +12 s |
| `verification compile` bütün iddiaların iskeletini ekrana basıyordu | 9.228 test, 275.470 satır, 44 s | iki satırlık yanıt, 23 s; `--claim` ve `--output` eksiksiz verir |

Süreler tek makinede birer koşudur; `development` denetimi iki kez ölçüldü (25,9 ve 25,5 s).

## Yeni çalışma türleri gerçek fonksiyonlarda

23 Aralık 2026'da üçüncü bir kopyada, Uncertis'in `ascent.py` dosyasındaki üç fonksiyon için üç iddia ve bir bileşim yazıldı. İddiaları ve testleri bu denemeyi yapan ajan yazdı; Uncertis'in kendi iddiaları değildir. Test dosyasının iskeletini `ykn verification compile --claim` üretti, eğimleri ajan elle türetti.

| İddia | Çalışma | Sonuç |
|---|---|---|
| Geometrik yükseklik, 0–84 km jeopotansiyel yükseklikte `H − 1 m` ile `1,0136 H + 1 m` arasındadır | `cover`; eğim en çok 0,027 | 167 noktayla `verified`, `supported` |
| Standart atmosferde sıcaklık 0–86 km arasında en az 180 K'dir | `cover`; eğim en çok 6,5 K/km | 19 noktayla `verified`, `supported`; noktalar eğim sınırının %99,9'unu kullanıyor |
| İki kademeli yakışın hız artışı tek yakışınkine 1e-12 bağıl farkla eşittir | `falsify`, 300 bağımsız ve 100 yönlü deneme | `verified`, `supported` ve `SE4018`: iki taraf da aynı fonksiyonu çağırıyor |
| Aynı iddia, 50 basamaklı `decimal` ile iki durumda | bağımsız test | `SE4018` kalktı |

**Bileşim.** "Jeopotansiyel yükseklik 0–84 km iken sıcaklık en az 180 K'dir" cümlesi ilk iki iddiadan kuruldu. `ykn verification compositions` bunu `not_shown` buldu: birinci iddianın garantisi yüksekliğin −1 m olmasına izin veriyor, sıcaklık iddiası ise 0'dan başlıyor. `atmosphere` negatif yükseklikte `ValueError` verir; açık gerçekti. Cümle 1 m'den başlatılınca hüküm `holds` oldu.

**Bozulan kod.** Fonksiyonlar kopyada beş ayrı biçimde bozuldu ve testler yeniden kaydedildi:

| Bozma | Testler | İddia |
|---|---|---|
| Yükseklik dönüşümünde `r0 − H` yerine `r0 + H` | 1 kaldı | `contradicted`; bileşim `open` |
| Sıcaklık değişimi iki katı | 1 kaldı | `contradicted`; bileşim `open` |
| Hız artışında kütle farkı `m0`'a bölündü | 2 kaldı | `contradicted` |
| `g0` = 9,81 | arama geçti, bağımsız test kaldı | `review_required` |
| Katman içinde jeopotansiyel yerine geometrik yükseklik | hepsi geçti | `supported` |

Dördüncü satır `SE4018`'in neden sorulduğunu gösterir: kendisiyle karşılaştırılan kod yanlış sabiti belli etmedi. Beşinci satırdaki yanlış, yazılan iddiayı bozmuyor; sıcaklık yine 180 K'nin üstünde kalıyor. İddia ne kadar az şey söylüyorsa testi de o kadar az şey yakalar.

## Ölçülmeyenler

- Uncertis'in kendi CI'ındaki süre ve bellek.
- Lean ve Matplotlib kurulu bir ortamda atlanan 70 iddianın hükmü.
- Sertifikaların, izlemenin, `goal` ve `diversity` çalışmalarının Uncertis'te kullanımı.
- Yeni çalışma türlerinin projenin sahibi tarafından, kendi iddiaları için kullanılması.
