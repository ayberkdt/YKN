# ADR-0046: Türetimi Lean teoremi olarak yazmak

Durum: Önerildi (2026-12-25) · Tarih: 2026-12-25 · Karar sahibi: depo sahibi

## Bağlam

[ADR-0045](ADR-0045-theories.md) bir türetimi YKN'nin kendi denetleyicisiyle onaylıyor. Denetleyici kısa ama ispatlanmış değil; içindeki bir yanlış bütün yanıtları etkilerdi. Eşitliklerin türetimi çokterimliler arasında bir özdeşlik olduğundan başka bir programa da denetletilebilir. Depoda zaten Lean 4.33.1 ile derlenen bir bölüm var ([`formal/`](../formal/Recurrence.lean)).

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "On ikinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Lean 4.33.1, `Lean.Grind` modülü | Çalıştırılarak denendi | Kitaplıksız `Field` ve `IsCharP` sınıfları, `grind` taktiği |
| "Refuto: Testing Formalized Mathematics by Interpretation", arXiv:2612.29792 | Yazar özeti | Denetlenmiş ispatın yanlış teoremi ispatlayabilmesi |
| "Navier-Stokes lost in translation", arXiv:2610.08144 | Yazar özeti | Doğal dilden Lean'e çevirinin güvence vermemesi |
| Tooby-Smith, arXiv:2603.08139 | Başkasının özeti | Biçimsel yazımın, çok atıf alan bir makaledeki teoremi çürütmesi |

## Karar

1. **`ykn theory lean` her eşitlik sonucu için bir teorem yazar.** Teoremin varsayımları, türetimin kullandıklarıdır; fazlası yazılmaz. Bir formülün böldüğü ifadenin sıfır olmadığı da varsayımdır. Bir işlevin içindeki bölme sayılmaz: orada hiçbir şey sadeleşmez.

2. **Teorem, karakteristiği 0 olan her cisimde geçerlidir** (rasyonel, gerçel, karmaşık sayılar). Yalnızca Lean'in kendisi gerekir; Mathlib istenmez.

3. **İspat, bulunan özdeşliktir.** Adımlar küçüktür ve her adım yalnızca gerekenleri görür; dosyanın başındaki beş kısa önerme onları birbirine bağlar. Lean türetimi aramaz, çarpıp karşılaştırır.

4. **Lean'in bilemeyeceği, varsayımın yanına yazılır:** bir eşitliğin başka bir varsayımın zamanla değişim hızı olduğu, bir adın karekökün yerine durduğu, bir ifadenin parçaları artı olduğu için sıfır olmadığı. Bunları YKN hesaplar, Lean varsayım olarak alır.

5. **Her büyüklüğün Lean'de tek bir adı vardır.** Bir büyüklük bir varsayımla, ispatın kendi adımlarından biriyle ya da Lean'in bir sözcüğüyle aynı adı taşıyabilir. O zaman adı değiştirilir ve hiçbir başka büyüklüğün adı olamaz. İki büyüklük tek ad alsaydı Lean başka bir teoremi onaylardı ve bunu kimse görmezdi.

6. **Küçük terim atılmışsa teorem yine kesindir.** Atılan terim, teoremin son terimi olarak yazılır. Bir cisimde `e² = 0` varsayımı `e = 0` derdi.

7. **Örneklerin teoremleri depodadır** ([`formal/Theories.lean`](../formal/Theories.lean)). Dosyayı komut yazar, bir test her harfini karşılaştırır. CI onu uyarıları hata sayarak derler ve teoremlerin yalnızca Lean'in üç temel aksiyomuna (`propext`, `Classical.choice`, `Quot.sound`) dayandığını denetler (`tools/lean_evidence.py`).

## Reddedilen seçenekler

- **Mathlib ile yazmak.** `ring` ve `field_simp` ispatı kısaltırdı. Kullanıcıdan gigabaytlarca indirme isterdi ve teorem Mathlib sürümüne bağlanırdı.
- **`native_decide`.** Derleyiciye güvenmeyi gerektirir ve ek bir aksiyom getirir.
- **Türetimi Lean'e aratmak.** `grind` büyük örneklerde adım sınırına takılıyordu. Özdeşlik zaten elde.
- **Lean'i YKN'nin çalıştırması.** Kurulu olmayabilir. Komut dosyayı yazar ve nasıl denetleneceğini söyler.

## Kapsam dışı ve açık kalanlar (`pending`)

- **Eşitsizlikler, `≠` sonuçları ve çelişkiler yazılmaz.** `ykn theory lean` bunları "left out" satırında sayar.
- **Çeviri ispatlanmaz.** Lean, teoremin dosyadaki formülü söyleyip söylemediğini bilemez. Refuto ve Navier–Stokes yazıları bu açığın gerçek olduğunu gösteriyor, bu depoda da çıktı: `1/(a*b)^2` bir süre `a⁻¹ * b⁻¹^2` diye, `product` ve `product_` adlı iki büyüklük tek adla yazıldı. İkisini de Lean metnini kendi kurallarıyla okuyan ayrı bir okuyucu buldu. Bu okuyucu artık binlerce rastgele formülde çeviriyi sınıyor (V-165). Formüller ayrıca dosyadaki biçimleriyle yazılır ki okuyan da karşılaştırabilsin.
- **`grind` bazen pes eder.** İç içe kesirleri olan rastgele teoremlerin küçük bir bölümünde adım sınırına takılıyor. O teorem kabul edilmemiş olur; yanlış bir onay doğmaz. Yazılan dosya Lean'in olağan sınırını yirmi katına çıkarır (`maxHeartbeats 4000000`): yakın geçiş örneğindeki yüz terimli bir özdeşlik öteki sınıra takılıyordu (V-181).
- **Lean, kullanılmayan bir koşul için uyarı verebilir.** Bir formülün böldüğü ifadenin sıfır olmadığı, ispat ona gerek duymasa da yazılır. Lean'de `1/0 = 0` olduğundan orada koşulsuz tutan bir eşitlik, fizikte koşulsuz anlamlı değildir.
- Lean'in kabul etmesi, varsayımın doğada tuttuğunu göstermez.

## Geri alma

`ykn.theory.lean`, `formal/Theories.lean`, `formal/lakefile.toml` içindeki `Theories` girdisi ve `tools/lean_evidence.py` içindeki `theory_axioms` silinir. Türetimlerin kendi denetimi etkilenmez.

## Sonuçlar

- Yedi örnekteki on beş sonucun on üçü teorem olarak yazıldı; kalan ikisi eşitsizlik. Lean 4.33.1 on üçünü de kabul etti. Dosya, iki çekirdekli bir makinede 27 saniyede derlendi.
- [Uncertis denemesinin](../adoption/uncertis_theories.md) 41 eşitliği de kabul edildi.
- Adları ve formülleri rastgele seçilen 2.521 teoremin 2.443'ü kabul edildi; 78'inde `grind` adım ya da süre sınırında durdu. Çeviride dosyadakinden ayrılan bir formül çıkmadı.
- Kanıt: `tests/unit/test_theory_lean.py`, CI'daki Lean işi, V-165.
