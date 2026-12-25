# ADR-0034: Üç ızgarada sabit olmayan inceltme oranı

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

`observe_grids` (ADR-0018) ve `goal` çalışması ([ADR-0026](ADR-0026-goal-oriented.md)) üç ızgaranın aynı oranla inceltilmesini istiyor, değilse çalışmayı `invalid` sayıyordu. Pratikte oranlar çoğunlukla eşit değildir: yapısal olmayan bir ağda hücre sayısı seçilir, oran sonradan `h = (hacim / N)^(1/d)` ile çıkar. ASME yordamının kendi üç örneğinde de iki oran farklıdır.

## Kaynaklar ve okunma derecesi

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Celik, Ghia, Roache, Freitas, Coleman ve Raad, J. Fluids Eng. 130(7), 2008 (ASME yazar kılavuzundaki metin) | Denklem 1–7 ve Tablo 1, aktarım | İki oranla gözlenen mertebe, Richardson kestirimi ve GCI |

Aktarım aracı denklemlerin bozuk çıktığını bildirdi. Bu yüzden denklem ayrıca türetildi ve Tablo 1'in sayılarıyla sınandı.

## Karar

1. **Denklem.** `f = f₀ + a·hᵖ` ile `(f₃ − f₂)/(f₂ − f₁) = r₂₁ᵖ(r₃₂ᵖ − 1)/(r₂₁ᵖ − 1)`. Tekdüze yakınsamada yordamın 3. denklemi budur.

2. **Çözüm.** Sağ taraf `p` ile kesin artar: logaritmasının türevi, `g(x) = x/(eˣ − 1)` ile `(p·ln r₃₂ + g(p·ln r₃₂) − g(p·ln r₂₁))/p`dir ve pozitiftir. Çözüm bu yüzden tektir ve ikiye bölmeyle bulunur. Yordamın önerdiği sabit nokta yinelemesinin yakınsayıp yakınsamadığı ayrıca gösterilmek zorunda kalırdı.

3. **Iraksama.** `p → 0` sınırı `ln r₃₂ / ln r₂₁`dir. Farkların oranı bu sınırın altındaysa pozitif bir mertebe yoktur ve çalışma `invalid` olur. Tek oranda sınır 1'dir; eski kural budur.

4. **Kestirim ve belirsizlik.** İnce ağın Richardson kestirimi ve GCI'sı `r₂₁`, orta ağınki `r₃₂` ile hesaplanır. Güvenlik çarpanı 1,25 değişmez.

5. **Aynı oran.** Oranlar milyonda birden az farklıysa tek oran sayılır ve kapalı biçim kullanılır; eski çalışmaların sayıları değişmez.

6. **Rapor.** `values` alanına `coarse_ratio` eklenir.

## Reddedilen seçenekler

- **Salınımlı yakınsamayı kabul etmek:** yordam işaret değiştiren farklardan da bir `p` hesaplıyor (Tablo 1, üçüncü sütun). Üç ağda salınım, mertebenin gözlendiğini göstermez; YKN hüküm vermemeye devam eder.
- **En küçük oranı 1,3 yapmak:** yordam 1,3'ü deneyime dayanarak öneriyor. Alt sınır 1,1 olarak kalır (ADR-0018), oran raporda görünür.

## Geri alma

`order_of_three` çağrıları kapalı biçimle, oran denetimi eski hata iletisiyle değiştirilir. İki oranlı çalışmalar yeniden `invalid` olur.

## Doğrulama

[VERIFICATION](../VERIFICATION.md) V-132.
