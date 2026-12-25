# Uncertis'in teoremleri kuram dosyası olarak

25 Aralık 2026 · [ADR-0045](../decisions/ADR-0045-theories.md) · [rehber](03_theories.md)

`ykn theory` şimdiye kadar yalnızca kendi örneklerinde ve yayımlanmış bir kıyaslamada denenmişti. Bu notta Uncertis'in uzay mekaniği teoremleri kuram dosyası olarak yazıldı. Teoremler orada Lean ve Mathlib ile ispatlı. Doğru yanıt baştan bilindiği için araç onlara karşı sınanabildi.

Uncertis yalnızca okundu ([`a23d718`, `formal/StatsLabFormal`](https://github.com/ayberkdt/uncertis/tree/a23d718/formal/StatsLabFormal)). Aracı da bu dosyaları da aynı ajan yazdı; bağımsız doğrulama değildir.

## Ne yazıldı

| Kuram dosyası | Lean dosyası | Teorem | Sonuç |
|---|---|---:|---:|
| [`two_body`](uncertis_theories/two_body.theory.toml) | `TwoBodyConservation`, `VirialKepler` | 6 | 6 |
| [`elements`](uncertis_theories/elements.theory.toml) | `TwoBodyConservation` | 6 | 6 |
| [`mean_motion`](uncertis_theories/mean_motion.theory.toml) | `OrbitMeanMotion`, `SmaGradient` | 3 | 2 |
| [`rigid_body`](uncertis_theories/rigid_body.theory.toml) | `RigidBodyEuler` | 4 | 5 |
| [`separatrix`](uncertis_theories/separatrix.theory.toml) | `RigidBodyEuler` | 1 | 3 |
| [`rocket`](uncertis_theories/rocket.theory.toml) | `RocketEquation` | 4 | 5 |
| [`ballistic_entry`](uncertis_theories/ballistic_entry.theory.toml) | `EntryBallistic` | 2 | 3 |
| [`frequencies`](uncertis_theories/frequencies.theory.toml) | `EquilibriumFrequencySum` | 6 | 6 |
| [`pencil`](uncertis_theories/pencil.theory.toml) | `EquilibriumFrequencySum` | 1 | 1 |
| [`avoidance`](uncertis_theories/avoidance.theory.toml) | `AvoidanceTiming` | 3 | 3 |
| [`measurement`](uncertis_theories/measurement.theory.toml) | `NonlinearMeasurement` | 5 | 5 |
| [`hover`](uncertis_theories/hover.theory.toml) | `HoverGain`, `VelocityHold` | 2 | 3 |

On ikinci dosyadan sonra bir dosya daha var: istasyon tutma teoremlerinden altısı, yedi sonuç olarak. O dosya depoda değil, sahibine ayrıca verildi. Hepsi birlikte 49 teorem ve 55 sonuç eder. Bu teoremlerin durduğu on dört Lean dosyasında toplam 179 teorem ve önerme bulunuyor.

Geri kalanı yazılmadı. Çoğunda integral, limit, dışbükeylik, genel boyutlu matris ya da varlık ve teklik var; kuram dosyasının dili bunları söyleyemez. Her birinin yazılıp yazılamayacağı tek tek denenmedi.

## Ne çıktı

55 sonucun hepsi türetildi. 41'i eşitlik; `ykn theory lean` bunları teorem olarak yazdı ve Lean 4.33.1 kırk birini de kabul etti. Kalan 14 sonuç eşitsizlik; bunları burada yalnızca YKN denetledi.

### Gereğinden güçlü varsayımlar

Beş teorem, ispatlandığından daha azıyla da doğru:

| Teorem | Lean'deki varsayım | Yeten |
|---|---|---|
| `transverse_conserved` | Üç Euler denkleminin hepsi | İkinci ve üçüncüsü |
| `exec_fixed_point` | `η²E < 1` | `η²E ≠ 1` |
| `measured_fixed` | `1 < a` | `a ≠ 0` |
| `mistiming` | `0 < b` | `b` için koşul gerekmiyor |
| `inflated_noise` | `0 ≤ b`, `b < p`, `0 < R` | `p ≠ 0`, `b ≠ p`, `(p-b)² + R ≠ 0` |

Teoremlerde yanlış yok. Beş satır da ayrıca SymPy ile sınandı.

İlk satırın fiziksel bir karşılığı var. `I₂(I₁-I₂)ω₂² + I₃(I₁-I₃)ω₃²` büyüklüğü, birinci eksen çevresinde bir motor gövdeyi döndürürken de sabit kalıyor. `extreme_axis_bound` bu eşitliğe dayanıyor. Demek ki yalpalama sınırı yalnızca serbest dönüşte değil, o eksende hızlanma ve yavaşlama sırasında da geçerli. Aynı sonucu `constant` da kendiliğinden buldu:

```sh
ykn theory constant adoption/uncertis_theories/rigid_body.theory.toml --of "I1,I2,I3,w1,w2,w3" \
    --degree 4 --with driven --without wobble --without extreme
```

Bu, birkaç satırlık bir hesapla görülebilen bir sonuç. Literatürde aranmadı; yeni olduğu söylenmiyor.

### İhmal edileni geri koymak

`EntryBallistic`, atmosfere giren kapsülde yerçekimini sürükleme yanında ihmal ediyor. Dosyada yerçekimi ikinci bir seçenek olarak duruyor. O seçildiğinde yavaşlamanın en büyük olduğu yerdeki yoğunluk `ρH = βs` yerine şu oluyor:

`ρH = βs + 2Hβg₀s/V²`

Düzeltmeyi araç yazdı; SymPy de aynı ifadeyi verdi. Aynı kuram, birimleri ve açıklamalarıyla [örneklerde](../examples/theories/capsule.theory.toml).

### Bulunan değişmezler

`constant`, sonuçları görmeden roket denklemini, yerçekimli yanıştaki `v + ve·ln(m/m₀) + gt` büyüklüğünü, Allen ve Eggers'ın giriş değişmezini ve serbest gövdenin enerjisini buldu. Açısal momentum yerine, yalnızca iki denkleme dayanan bir birleşim verdi; momentum ondan ve enerjiden çıkıyor. `missing` ise dosyadan çıkarılan Euler denklemini ve çekim yasasını geri getirdi.

## Araçta bulunan kusurlar

Deneme en çok buna yaradı. Hepsi düzeltildi ve bir teste bağlandı.

- **Yanlış "çıkmıyor" yanıtı.** `n²a³ = μ` gibi bir tarafı sabit olan eşitlikte değişim hızı hesaba katılmıyordu. Birbirinin değerini veren iki denklemde de aynı eksik vardı.
- **Bir anda tutan koşul yazılamıyordu.** "Yavaşlama en büyük" `A' = 0` demek; bunu her an geçerli saymak kuramı çelişkili yapıyordu. Artık `momentary = true` var.
- **Köklerin hangisi olduğu söylenemiyordu.** `error_fixed` için ikinci derece denklemin iki kökünden biri seçilmeli. Şimdi `J*P > l` gibi bir ara sonuç bunu belirliyor, eksikse `missing` bunu yazıyor.
- **Sabit aranırken logaritma atlanıyordu.** Roket denklemi için "sabit bir şey yok" yanıtı veriliyordu.
- **Eşitsizliklerin işareti kullanılmıyordu.** `b < p` ve `b ≥ 0` verildiğinde `p`nin artı olduğu görülmüyordu.
- **Lean dosyası bazı büyüklüklerle bozuluyordu.** `K` ve `r` Lean metninde başka bir şeyin adıydı; iki yanı aynı ifadenin iki yazılışı olan sonuç da yanlış yazılıyordu. Kırk bir teoremin beşi bu yüzden kabul edilmedi. Ardından aktarım rastgele kuramlarla sınandı ve daha ağır iki kusur çıktı. `product` ile `product_` tek ad alabiliyor, `1/(a*b)²` ayraçsız yazılıyordu. İkisinde de Lean dosyadakinden başka bir teoremi denetlerdi.

## Sınırlar

- Türetim bir andaki eşitliktir. "Baştan sona korunur" sonucuna geçiş Lean dosyasında yapılıyor, burada yok.
- `three_mean` küpler arasında yazıldı; küpkök alma adımı dosyada yok.
- `freq_sq_sum` için köklerin toplamı, `worst_gain` için en kötü hatanın çokterimli biçimi varsayım olarak yazıldı. Lean bunları da ispatlıyor.
- Kapsülün sonuçları Lean'de kapalı çözümden, burada hareket denklemlerinden çıkıyor. Sonuç aynı, yol başka.
