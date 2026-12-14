# Uncertis üzerinde doğrulama kapsamı ve test yeterliliği: sonuçlar (F7)

Protokol: [uncertis_verification_protocol.md](uncertis_verification_protocol.md), commit 8fdb700. Protokol sonuçlardan önce kaydedildi. Ölçüm 13 Aralık 2026'da, 8fdb700 üzerindeki çalışma ağacıyla koşuldu ve 1661,6 s sürdü. Ham çıktı koşunun JSON dosyasındadır; bu belge o dosyadan okunan değerleri aktarır.

**Bağımsız değildir.** Ölçümü aracı yazan ajan yaptı. ADR-0012 eşikleri uygulanmaz.

## Bütünlük

`src/` özeti ölçümden önce ve sonra aynıdır: `sha256:de28192885c82c5454a056048b4fd40ccd24762d0b061b55360ed8f9d78d2553`.

Yedi yöntemin her biri dört durumdan biriyle bitti; çökme olmadı. Protokolün araç kabulü kuralına göre komutlar bu projede **çalıştı** sayılır.

## Kapsam (`coverage`, `gaps`)

`coverage` çıkış kodu 0 verdi ve 0 audit hatası bildirdi. Raporda 11 iddia var, protokol ise 10 iddia dosyası sayıyordu. Fazladan iddia `uncertis.orbital_cubature_transform#collision_validation`'dır. Bu iddianın dosyası yoktur ve kapsamı boyutsuzdur.

| Gözlem | Değer |
|---|---|
| `evidence audit` desteği | 11 iddianın 11'i `unsupported` |
| Senaryo sayısı | Her iddiada 1 |
| Senaryo durumu | 11 `uncovered`, 11 `requirement_unmet` |
| Değerlendirilen kayıt (`considered`) | Her iddiada 0 |
| Boşluklar | 11 `no_regional_evidence`, 11 `missing_scenario`, 1 `no_target_scope` |

Kayıtlar sayılmadı, çünkü audit her kanıtı `stale` buluyor: SE4002, "recorded against another subject revision". Biçimsel ispat isteyen iddia (`real_cartesian_derivatives`) SE4005 aldı; nedeni iddia–teorem eşlemesinin incelenmemiş olmasıdır. `verification explain` aynı nedeni satır satır gösteriyor. Örnek: `EV-13903caecfbcb3d7 independent_numerical_test pass: not counted (stale)`.

**Bilgi kuralının sonucu: uygulanamadı.** Kural, audit'in `supported` dediği bir iddiada `coverage`'ın ek bir şey göstermesini arıyordu. Bu kopyada `supported` iddia yok. Bu yüzden ölçüm, `coverage`'ın audit'e bilgi ekleyip eklemediğini sınamadı.

Gözlenen tek fark biçimseldir. Audit bir uyarı satırı veriyor; `coverage` ise aynı sonucu senaryo, eksik yükümlülük ve kayıt düzeyinde ayırıyor. Sonucun kendisi aynı: hiçbir iddia desteklenmiyor.

## Test yeterliliği (`adequacy`)

Ayarlar: `--max-mutants 10 --timeout 600`, dört operatör de açık. Her koşuda temel test geçti (`baseline pass`). Kanarya her koşuda testleri düşürdü (`canary fail`): seçilen testler fonksiyonu gerçekten çalıştırıyor.

| Yöntem | Durum | Bulunan | Koşulan | Öldü | Hayatta | Zaman aşımı | Süre (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| `directional_cubature_transform` | `complete` | 10 | 10 | 7 | 3 | 0 | 267,1 |
| `directional_gaussian_rule` | `partial` | 12 | 10 | 7 | 3 | 0 | 271,4 |
| `orbital_cubature_transform` | `complete` | 6 | 6 | 6 | 0 | 0 | 165,7 |
| `positive_cubature_expectation` | `complete` | 4 | 4 | 2 | 2 | 0 | 219,8 |
| `positive_cubature_transform` | `complete` | 3 | 3 | 1 | 2 | 0 | 193,6 |
| `positive_gaussian_rule` | `complete` | 2 | 2 | 1 | 1 | 0 | 115,5 |
| `semi_major_axis_gradient` | `partial` | 32 | 10 | 8 | 2 | 0 | 247,3 |

`partial`, protokolün koyduğu 10 mutant sınırının kesmesidir. Kalan 2 ve 22 mutant için hiçbir şey söylenmez. Protokol gereği yüzde ya da sıralama verilmez.

### Araç kusuru: değişiklik yapmayan "mutantlar"

Üç hayatta kalan, `0.0 -> 0.0` olarak kaydedildi:

- `directional_cubature_transform` M007;
- `semi_major_axis_gradient` M006;
- `semi_major_axis_gradient` M009.

Ondalık sabiti `c * (1 + 1e-3)` ile değiştiren kural sıfırda hiçbir şey değiştirmiyor. Bu yüzden kaynak aynı kaldı ve hiçbir testin öldüremeyeceği bir "mutant" sayıldı. Bu bir eşdeğerlik yargısı değildir: mutant metni özgün metinle aynıdır.

Kusur ölçümden sonra düzeltildi:

- sıfır artık `1e-3` olur;
- metni değiştirmeyen aday mutant sayılmaz;
- regresyon testi: `test_a_zero_float_is_nudged_and_no_mutant_leaves_the_code_unchanged`.

Yukarıdaki tablo düzeltmeden önceki araçla alındı ve değiştirilmedi. Etkilenen iki yöntem düzeltilmiş araçla aşağıda yeniden koşuldu.

### Sahibin incelemesini bekleyen hayatta kalanlar

Bu mutantların gerçek bir test boşluğu mu, yoksa eşdeğer mutant mı olduğuna ölçümü yapan ajan karar vermez (SSS-AGT-004).

| Yöntem | Mutant | Satır | Değişiklik |
|---|---|---:|---|
| `directional_cubature_transform` | M000 | 373 | sabit `15 -> 16` |
| `directional_cubature_transform` | M009 | 433 | sabit `0 -> 1` |
| `directional_gaussian_rule` | M000 | 276 | sabit `15 -> 16` |
| `directional_gaussian_rule` | M001 | 276 | sabit `3 -> 4` |
| `directional_gaussian_rule` | M007 | 325 | aritmetik `+ -> -` |
| `positive_cubature_expectation` | M000 | 1496 | sabit `5 -> 6` |
| `positive_cubature_expectation` | M001 | 1525 | sabit `0 -> 1` |
| `positive_cubature_transform` | M000 | 1543 | sabit `5 -> 6` |
| `positive_cubature_transform` | M002 | 1574 | sabit `0 -> 1` |
| `positive_gaussian_rule` | M000 | 1423 | sabit `5 -> 6` |

### Düzeltilmiş araçla yeniden koşu (14 Aralık 2026)

Sıfır sabit kusurunun etkilediği iki yöntem, düzeltilmiş araçla ve aynı ayarlarla yeniden koşuldu (`--max-mutants 10 --timeout 600`; `demo` dalı, `src/ykn` bbe6a8a ile aynı). Ek olarak `--sensitivity` açıktı. Kopya `.venv/uncertis`'in yeni bir kopyasıydı; `src/` özeti koşudan önce ve sonra aynı. Test dosyaları protokoldeki kurala göre seçildi: `tests/test_measurement_directional_cubature.py` ve `tests/test_aerospace_orbit_uncertainty.py`. Yukarıdaki tablo değiştirilmedi; bu koşu ayrı kayıttır. Bağımsız değildir.

| Yöntem | Durum | Koşulan | Öldü | Hayatta |
|---|---|---:|---:|---:|
| `directional_cubature_transform` | `complete` | 10 | 7 | 3 |
| `semi_major_axis_gradient` | `partial` | 10 | 9 | 1 |

Eski koşudaki üç boş "mutant"ın yerini gerçek değişiklikler aldı:

| Yöntem | Mutant | Satır | Değişiklik | Sonuç | Duyarlılık |
|---|---|---:|---|---|---|
| `directional_cubature_transform` | M007 | 428 | `0.0 -> 0.001` (`all(c == 0.0 ...)` sıfır gradyan denetimi) | hayatta | `0.01` ve `0.1` de hayatta |
| `semi_major_axis_gradient` | M006 | 92 | `0.0 -> 0.001` (`mu <= 0.0` denetimi) | hayatta | `0.01` ve `0.1` de hayatta |
| `semi_major_axis_gradient` | M009 | 95 | `0.0 -> 0.001` | öldü | — |

`directional_cubature_transform` M000 (`15 -> 16`) ve M009 (`0 -> 1`) yine hayatta kaldı; ikisi yukarıdaki inceleme tablosunda zaten var. Yeni iki hayatta kalan (M007 satır 428, M006 satır 92) da sahibin incelemesine eklenir. Birinin sıfır gradyanı, ötekinin sıfır ya da negatif `mu` değerini reddeden bir giriş denetiminde olması bir gözlemdir, eşdeğerlik yargısı değildir (SSS-AGT-004). Ham çıktı bu makinede, depo dışında kaldı.

## Ölçümden sonra

Ölçümden sonra `verification plan` aynı kopyada koşuldu. 11 adımın hepsi "NEW EVIDENCE" diyordu. Oysa `explain`'e göre 10 iddianın gerekli türden kaydı vardı ve yalnızca `stale` idi.

`plan`'a `refresh_stale` adımı eklendi. Aynı kopyada sonuç:

- 10 `REFRESH STALE`;
- 1 `NEW EVIDENCE` (`collision_validation`; kaydı yoktur).

`real_cartesian_derivatives` için kaydın yeniden koşulması yetmeyebilir. Audit ayrıca incelenmiş bir iddia–teorem eşlemesi istiyor (SE4005). `plan` bunu ayrı bir adım olarak göstermiyor; bu bir sınırdır.

## Sonuç

- **implemented:** Araç bu projede çalıştı. `src/` değişmedi ve her koşu tanımlı bir durumla bitti.
- **not validated:** `coverage`'ın audit'e bilgi kattığı. Kural uygulanamadı, çünkü hiçbir iddia `supported` değil.
- **pending:** Yeterlilik ölçümü 10 hayatta kalan mutantı sahibin incelemesine bıraktı. Ölçüm aracın kendi kusurunu da buldu; kusur düzeltildi. Düzeltilmiş araçla yeniden koşu iki yeni hayatta kalan ekledi (yukarıda); toplam 12.
