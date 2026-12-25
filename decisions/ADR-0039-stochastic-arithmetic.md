# ADR-0039: Monte Carlo aritmetiğinde örneklem belirsizliği

Durum: Kabul edildi (2026-12-25; 2026-12-23'te önerildi ve uygulandı) · Tarih: 2026-12-23 · Karar sahibi: depo sahibi

## Bağlam

`mca` çalışması, aynı hesabın rastgele yuvarlamayla yapılmış koşularından anlamlı basamak sayısını kestirir: `s = −log₁₀(σ/|μ|)` ([ADR-0020](ADR-0020-assurance-profile.md)). `s ≥ required_digits` olduğunda hüküm `verified` idi ve iki örnek yetiyordu.

Bu kural iki şeyi söylemiyordu. `σ` az örnekten kestirilir ve küçük çıkabilir: üç normal örnekte kestirim %63 olasılıkla gerçek değerin altındadır, basamak sayısı da o zaman fazla çıkar. `σ` tam bilinseydi bile yeni bir koşunun ortalamayla `s` basamakta uyuşma olasılığı %68'dir. Rapor bu olasılıkların hiçbirini yazmıyordu. [ADR-0038](ADR-0038-confidence-level.md)'in geçerlemede kapattığı eksik burada da vardı.

Aynı incelemede bir yanlış kabul bulundu. Örneklerin hepsi özdeşse rastgele yuvarlama kapalı kalmış olabilir ve çalışma reddedilir. Özdeşlik standart sapmanın sıfır olmasıyla anlaşılıyordu; ortalama hesaplanırken yapılan yuvarlama, 100.000 rastgele denemenin %6,8'inde sıfırdan farklı bir sapma verdi. Bu durumda özdeş örnekler "15,9 anlamlı basamak" ile `verified` alıyordu.

## Kaynaklar ve okunma derecesi

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Sohier, de Oliveira Castro, Févotte, Lathuilière, Petit ve Jamond, "Confidence Intervals for Stochastic Arithmetic", arXiv:1807.09655v3 | Bölüm 3.1–3.2, 4.1, 4.3 ve 5.1, Tablo 3 ve 4; sayfanın kendisi | Anlamlı basamağın `p` olasılığıyla tanımı (tanım 3), normal dağılımda alt sınır (denklem 10), dağılımsız durumda örnek sayısı |

## Karar

1. **Üç beyan.** `mca` çalışması şunları alır: `probability` (yeni bir koşunun bu kadar basamakta uyuşma olasılığı), `confidence` (bunun gösterildiği güvenilirlik düzeyi) ve `distribution` (`normal` ya da `any`).

2. **Normal dağılım.** Kestirimden, örnek sayısına bağlı bir pay düşülür (kaynağın denklem 10'u). `p` ve düzey 0,95 iken pay 3 örnekte 1,09, 10 örnekte 0,55, 30 örnekte 0,42 basamaktır.

3. **Bilinmeyen dağılım.** `any` seçilirse örneklerden bağımsız bir `reference` verilir; olağan yuvarlamayla yapılan koşunun sonucu buna uygundur. Basamak sayısı, bütün örneklerin referansla uyuştuğu basamaktır. Bunun yeni koşuların `p` kadarı için gösterilmesi en az `ln(1 − düzey)/ln p` örnek ister: 0,95 ve 0,95 için 59.

4. **Hüküm.** Bulunan alt sınır `required_digits`ten az değilse `verified`. Beyan yoksa ham kestirim kullanılır ve hüküm `conditional` olur (`SE4016`).

5. **Özdeş örnekler değerlerinden tanınır.** Ortalamanın yuvarlanması artık sonucu değiştirmez.

## Reddedilen seçenekler

- **Sabit bir güvenlik payı:** kaynak, CADNA'nın üç örneklik kestirimi için bir ondalık basamak pay önerildiğini aktarır. Pay örnek sayısına ve istenen olasılığa bağlıdır; hesaplanması daha doğrudur.
- **Tek yanlı nicelik:** kaynağın 8. dipnotu alt sınır için buna izin verir ve biraz daha çok basamak verir. Kaynağın tablosuyla aynı sonucu veren iki yanlı biçim seçildi.
- **En az örnek sayısını artırmak:** üç örnek de bir şey söyler, yalnızca daha az basamak için.

## Kapsam dışı ve açık kalanlar (`pending`)

- Örneklerin bağımsız koşulardan geldiği ve normal dağıldığı beyandır; denetlenmez.
- Kaynağın "katkı veren basamak" ölçüsü eklenmedi.
- Gerçek bir Verificarlo, Verrou ya da CADNA koşusuyla denenmedi.

## Geri alma

Değişiklik `ykn.evidence.reliability` modülündeki tek yargıç işlevindedir. Denetim hükmü ham örneklerden yeniden hesapladığı için kayıtlar değişmez.

## Sonuçlar

- Davranış değişikliği: üç beyanı taşımayan eski `mca` kayıtları `conditional` olur. Uncertis'in kayıtlarında `mca` çalışması yoktur.
- Kanıt: `tests/unit/test_reliability.py`: kaynağın Tablo 4'ünden 76 değer ve Tablo 3'ünden 27 değer, üç örnekli 4.000 benzetilmiş çalışma ve normal olmayan dağılımda 400 benzetilmiş çalışma.
