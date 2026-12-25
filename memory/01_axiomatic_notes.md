# Aksiyomatik notlar

YKN'nin bellek katmanı Lean'deki çalışma biçimini araştırma notlarına taşır. Lean'de her bildirim bir türe sahiptir, dayandığı her şeyi adıyla anar, döngüsel dayanak kabul edilmez ve eksik bırakılan adım (`sorry`) gizlenemez: üzerine kurulan her teorem onu taşır. Bir teoremin hangi aksiyomlara dayandığı tek komutla sorulur.

Burada da aynı dört özellik aranır. Farkı baştan söylemek gerekir: Lean bir ispatın doğruluğunu denetler, YKN yalnızca notların **yapısını** denetler. Bir notun `grounded` olması, dayanak zincirinin eksiksiz yazıldığını gösterir; ifadenin doğru olduğunu göstermez. Doğruluk sorusu kanıt eksenine aittir ([provenance/04_evidence.md](../provenance/04_evidence.md)).

## Not türleri

Her not bir bildirimdir: kimliği, türü, sürümü, ifadesi ve dayandığı notların listesi vardır.

| Tür | Ne bildirir | Dayanak |
|---|---|---|
| `axiom` | Bellek içinde türetilmeden kabul edilen ifade | Yok; dayanağı `basis` alanıdır |
| `definition` | Bir terim ya da gösterim | Başka tanımlara dayanabilir |
| `result` | Başka notlardan türetilen ifade | En az bir not; zorunlu |
| `method` | Bir yordam ya da işlev | En az bir not; zorunlu |
| `observation` | Bir koşunun ya da ölçümün verdiği olgu | Yok |
| `conjecture` | Henüz gösterilmemiş öneri | İsteğe bağlı |
| `attempt` | Bir hedefe yönelik deneme ve sonucu | `goal` ve `outcome` |
| `decision` | Verilen bir karar ve gerekçesi | İsteğe bağlı |
| `question` | Açık soru | İsteğe bağlı |

Bir aksiyomun `basis` alanı neden kabul edildiğini söyler: `source` (bir kaynaktan alındı; `sources` zorunlu), `assumption` (çalışma varsayımı) ya da `measurement` (ölçülen veri). Aksiyom "doğru" demek değildir; "bu bellekte daha geriye gidilmeyen nokta" demektir.

## Kurallar

### SSS-MEM-001: Her not dayandığı notları sürümüyle anar

- MUST: Bir not başka bir nota dayanıyorsa onu `uses` listesinde `kimlik@sürüm` biçiminde yazar. Listede olmayan bir nota metin içinde dayanılmaz.
- MUST: `result` ve `method` türündeki notun `uses` listesi boş olamaz.
- MUST: Anılan her kimlik bellekte tanımlıdır ve anılan sürümün kaydı bellekte durur.
- MUST: Bir sürüm değiştirilmez. İfadenin anlamı değişince bir sonraki `rev` ile yeni kayıt eklenir; eski kayıt silinmez.

Sürüm sabitlemesi, bir koşunun ya da sonucun dayanağının **hangi hâline** dayandığını kaydeder. Bu olmadan dayanak değiştiğinde eski sonucun hâlâ geçerli olup olmadığı sorulamaz. Eski kayıt yerinde durduğu için `footprint` bir sonucun dayandığı sürümü okur, sonradan yazılanı değil: kaynağı değişmiş bir aksiyoma eski sürümünden dayanan sonuç, eski kaynağı gösterir ve `stale` olur.

### SSS-MEM-002: Dayanak çizgesi döngüsüzdür

- MUST: `uses` ilişkisi döngü içermez. İki not birbirini gerekçe gösteriyorsa hiçbiri gerekçelendirilmemiştir; kayıt reddedilir.
- MAY: `related_to` gibi keşif ilişkileri döngü içerebilir; bunlar dayanak değildir ve durum hesabına girmez.

### SSS-MEM-003: Boşluk gizlenmez ve yukarı taşınır

- MUST: Gösterilmemiş her adım notun `gaps` listesine yazılır.
- MUST: Boşluğu olan ya da `conjecture` ve `question` türünde bir nota dayanan her not `incomplete` sayılır; bu durum zincirin sonuna kadar taşınır.
- MUST: Aksiyomun boşluğu olmaz. Gösterilmemiş bir ifade aksiyom diye kaydedilerek temize çıkarılmaz; ya `conjecture` olur ya da `basis: assumption` ile açıkça varsayım olarak yazılır.

### SSS-MEM-004: Durum türetilir, saklanmaz

- MUST: Hiçbir not `verified`, `grounded` ya da eşdeğeri bir alan taşımaz; şema ek alanları reddeder.
- MUST: `standing` sorgu anında hesaplanır.

| `standing` | Koşul |
|---|---|
| `stale` | Kapanıştaki bir not, dayanağının güncel olmayan bir sürümünü anıyor |
| `incomplete` | Bayat değil; kapanışta boşluk ya da gösterilmemiş bir öneri var |
| `grounded` | Bayat değil, boşluk yok; zincir aksiyom, tanım ve gözlemlerde bitiyor |

`stale` önce gelir, çünkü dayanak değiştikten sonra boşluğun hâlâ aynı yerde olup olmadığı bilinmez. Gerekçe listesi iki durumu da taşır. Bir dayanağın yeni sürümü, ona dayanan bütün notları kendiliğinden bayatlatır; not yeniden okunup `uses` satırı güncellenene kadar öyle kalır.

### SSS-MEM-005: Yeni not yazılmadan önce var olan aranır

- MUST: Bir sonucu türetmeye ya da bir yöntemi yazmaya başlamadan önce aynı hedef için kayıtlı `attempt`, `result` ve `decision` notları okunur.
- MUST: Başarısız ve sonuçsuz denemeler de kaydedilir. Bir denemenin `outcome` değeri `fail` ya da `inconclusive` ise neden öyle olduğu `statement` alanına yazılır.
- MUST: Deneme dayanak değildir. `result`, `method`, `definition` ve `observation` türündeki not bir `attempt` notuna dayanamaz; denemede görülen olgu ayrı bir `observation` olarak kaydedilir ve sonuç ona dayanır. Yalnızca `decision`, `question`, `conjecture` ve başka bir `attempt` bir denemeyi anabilir.

Bu kural [SSS-AGT-002](../AGENTS.md) kuralının bellek karşılığıdır. Aynı şeyi yeniden keşfetmenin önündeki tek engel, önceki denemenin bulunabilir olmasıdır.

### SSS-MEM-006: Kaynaktan alınan ifade kaynağını gösterir

- MUST: `basis: source` olan aksiyom en az bir `reference_id` taşır; kaynağın konumu atıf katmanının kurallarıyla kaydedilir ([SSS-PRV-001](../provenance/01_citations.md)).
- MUST: Kaynağı okunmamış bir ifade `basis: source` ile kaydedilmez ([SSS-AGT-001](../AGENTS.md)).

## Üç soru, üç sorgu

Kurallar üç soruyu ucuz kılmak için vardır.

| Soru | Sorgu | Lean'deki karşılığı |
|---|---|---|
| Bu sonuç nihayetinde neye dayanıyor? | `footprint`: sabitlenen sürümleriyle aksiyomlar, gözlemler, kaynaklar, boşluklar, anılan denemeler | Bir teoremin aksiyomlarını listelemek |
| Bunu değiştirirsem ne etkilenir? | `dependents`: herhangi bir sürümüne doğrudan ya da dolaylı dayanan güncel notlar | Bir tanım değişince yeniden derlenenler |
| Bunu daha önce denedik mi? | `attempts_for`: hedefe yönelik denemeler ve sonuçları | Karşılığı yok; araştırma günlüğü |

İkinci sütundaki üç işlev ve yukarıdaki altı kural `src/ykn/memory/notes.py` içinde çalışır ve `ykn why` ile `ykn impact` komutlarıyla sorulur; örnek bellek `schemas/examples/notes.example.json`, şema [note.schema.json](../schemas/note.schema.json) dosyasıdır. Şema tek notun biçimini, `check_store` notlar arası kuralları (tanımsız dayanak, olmayan sürüm, döngü, yinelenen kimlik) denetler.

## Örnek

Örnek bellekte bir varsayım, bir tanım ve onlardan türeyen sonuçlar vardır.

```mermaid
flowchart BT
    A[iid_sample · axiom] --> U[mean_unbiased · result]
    D[sample_mean · definition] --> U
    A --> V[mean_variance · result]
    D --> V
    U --> N[normal_interval · result, 1 boşluk]
    V --> N
```

`mean_unbiased` için durum `grounded`dir. `normal_interval` notu yakınsama hızını göstermediğini `gaps` alanında söyler ve `incomplete` olur; ona dayanan her not da öyle olur. `iid_sample` aksiyomunun ikinci sürümü eklendiğinde üç sonuç birden `stale` olur, `sample_mean` tanımı etkilenmez. Bu davranışların hepsi `tests/unit/test_memory_notes.py` içinde sınanmıştır; aynı zincir `examples/notes/` altında dosya olarak durur.

## Yapı ekseni ile kanıt ekseni

`standing` ile `support` birbirinden bağımsızdır ve ikisi de türetilir.

| | `support`: kanıt gereksinimi | `standing`: dayanak zinciri |
|---|---|---|
| Soru | Bu iddia için gereken denetimler geçti mi? | Bu not neye dayandığını eksiksiz söylüyor mu? |
| Girdi | Kanıt kayıtları, kapsam, sürüm | `uses`, `gaps`, sürüm sabitlemeleri |
| Çalışan karşılığı | `src/ykn/evidence/support.py` | `src/ykn/memory/notes.py` |

Bir sonuç `grounded` ama `unsupported` olabilir: zinciri eksiksiz yazılmış, hiç sınanmamıştır. Tersi de olur: sayısal testi geçen ama neye dayandığı yazılmamış bir yöntem. İkisinden hiçbiri "doğru" anlamına gelmez; birlikte okunduklarında neyin bilindiğini ve neyin eksik olduğunu söylerler.

## Kapsam dışı

- **İspat denetimi.** Not tek başına denetlenmez: ifadesinin gerçekten `uses` listesinden çıktığını bellek bilmez. İfade cebirle yazılabiliyorsa bir kuram dosyası bunu yapar ([rehber](../adoption/03_theories.md)). Dosyadaki varsayım ve sonuç notu adlandırır (`note = "orbit.kepler@1"`); `ykn theory check`, sonucun dayandığı ama notun `uses` listesinde bulunmayan varsayımı söyler. Cebirin yetmediği yerde araç Lean'in kendisidir ([ertelenenler](04_deferred.md)).
- **Otomatik çıkarım.** Notlar bir modelin önerisiyle yazılabilir, ama öneri onaylanana kadar belleğe girmez ([02_capture.md](02_capture.md)).
- **Doğruluk puanı.** Notlara olasılık ya da güven puanı atanmaz.
