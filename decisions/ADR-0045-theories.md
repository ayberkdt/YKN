# ADR-0045: Kuramlar: bir sonuç hangi varsayımlara dayanıyor

Durum: Önerildi (2026-12-25) · Tarih: 2026-12-25 · Karar sahibi: depo sahibi

## Bağlam

YKN bir hesabın sonucu hakkında neyin gösterildiğini tutuyor. Hesabın dayandığı formülün varsayımlarından gerçekten çıkıp çıkmadığına ise hiçbir parça bakmıyordu. Not belleği `uses` alanının yalnızca biçimini denetliyor ([01_axiomatic_notes](../memory/01_axiomatic_notes.md), "Kapsam dışı"), Lean tek bir teoremi kapsıyordu.

Depo sahibi varsayım takibini güçlendirmeyi ve yeni fiziksel sonuçlara kapı açmayı istedi. Bir formül için dört soru yanıtsızdı:

- Bu varsayımlardan çıkıyor mu?
- Hangi varsayım gerekli, hangisi boşuna yazılmış?
- Gerekli olan tutmazsa sonuç ne kadar değişir?
- Söylenmeden kabul edilen ne var: sıfır olmayan bir payda, bir işaret, sabit tutulan bir büyüklük?

Yeni sonuç arama [ADR-0047](ADR-0047-new-results.md)'de, Lean'e aktarma [ADR-0046](ADR-0046-lean-export.md)'dadır.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "On ikinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Srivastava vd., "Bridging the Gap Between Scientific Laws Derived by AI Systems and Canonical Knowledge via Abductive Inference with AI-Noether", arXiv:2509.23004 | Makale, s. 1–15 ve 22–23; yazarların deposundaki dosyadan | Varsayımları çokterimli olarak yazmak; karşılaştırma için on iki sistem |
| Reiter, "A Theory of Diagnosis from First Principles", Artificial Intelligence 32, 1987; Greiner, Smith ve Wilkerson'ın düzeltmesi, aynı dergi 41 | Künye ve arama özeti | En küçük varsayım kümelerini aramak |
| Bobbin vd., "Formalizing Chemical Physics using the Lean Theorem Prover", arXiv:2210.12150 | Künye ve arama özeti | Biçimsel yazımın söylenmemiş koşulları (`k ≠ 0`) ortaya çıkarması |
| Douglas, "Axioms for physical reasoning", arXiv:2607.06379 | Yazar özeti | Adı konmuş kısa bir varsayım listesi ve hangi sonucun hangisini kullandığı |
| Carcassi ve Aidala, "Reverse Physics: From Laws to Physical Assumptions", arXiv:2111.09107 | Künye ve yazarların tanıtımı | Yasadan varsayıma geri gitmek |

## Karar

1. **Kuram bir TOML dosyasıdır** (`*.theory.toml`): büyüklükler, adı olan varsayımlar ve sonuçlar. Büyüklük birimini, işaretini ve zamanla değişip değişmediğini söyler. Her varsayım neden yapıldığını söyler (`basis`): yasa, idealleştirme, incelenen durum, ölçüm, hipotez, atılan küçük terim, tanım ya da matematik. Formül proje metnidir; ayrıştırılır, kod olarak çalıştırılmaz.

2. **Türetim bir özdeşliktir:** `çarpan · sonuçᵏ = kalan + Σ çarpanᵢ · varsayımᵢ`. Varsayımların tuttuğu yerde sağdaki toplam sıfırdır. Çarpan sıfır değilse ve kalan yoksa sonuç çıkar; eşitsizlikte kalanın işareti görünmelidir. Özdeşliği bir arama bulur, başka bir modül (`ykn.theory.proofs`) iki yanı rasyonel sayılarla açıp terim terim karşılaştırır. Denetim aramaya güvenmez; denetimi geçmeyen türetim atılır.

3. **Türetimin kullandığı her şey adıyla yazılır:** çarpanı olan varsayımlar, sıfır olmaması ya da artı olması gereken ifadeler ve bunu kimin söylediği, sabit tutulan büyüklükler, işlevler hakkında kullanılan matematik. Formülün söylemeden söylediği de sayılır: içinde `1/b` geçen formül `b ≠ 0`, `sqrt(a)` geçen `a ≥ 0` der. Bu bilgi ancak o formül kullanılıyorsa vardır ve onun adıyla yazılır. Yazılmış bir eşitsizlik de işaret söyler: `b < p` ve `b ≥ 0` birlikte `p > 0` verir. İkinci derece bir denklemin kökü ancak öteki kökün olamayacağı böyle görülüyorsa türetilir. `mathematics` türündeki varsayım bir yolun parçası sayılmaz, çünkü hep yürürlüktedir; ama onu yalnızca yazarı bilir, YKN denetlemez. Bu yüzden kullanan her sonucun, çelişkinin ve bulunan yasanın yanında adı durur.

4. **Dört yanıt vardır.** `derived`: denetlenmiş bir türetim var. `fails`: bütün varsayımları sağlayan ve sonucu bozan sayılar var; her biri kesin aritmetikle yeniden hesaplanır. `not derivable`: bu türden bir özdeşliğin olmadığı kesin, sonuç yine de doğru olabilir. `unknown`: arama sınırında durdu ya da bir işaret görünmedi. (`not derivable` ancak rastgele bir noktada koşulların ve köklerin bilinen işaretleri de tutuyorsa denir. İlk yazımda buna bakılmıyordu; önceki bir sonuç üzerinden türetilebilen bir formül için "türetim yok" denebiliyordu, V-181.)

5. **Her varsayımın bir rolü vardır.** `needed`: onsuz hiçbir yol yok. `one way`: bazı yollar onu kullanıyor. `not needed`: hiçbir yol kullanmıyor, sonuç yazıldığından daha geniş geçerli. Roller, sonucu veren en küçük varsayım kümelerinden okunur; liste tam değilse bu yazılır. Gerekli varsayımın yanında, o olmayınca sonucu bozan sayılar durur. Başka varsayımlardan çıkan bir varsayım da söylenir.

6. **Yanlış varsayımın bedeli kesindir.** Özdeşlik her değer için doğru olduğundan `sol − sağ = Σ Kᵢ·δᵢ` eşitliği de öyledir; `δᵢ` i'inci varsayımın iki yanı arasındaki farktır. Sonuç tam olarak bu toplam sıfır olduğunda geçerlidir. Çoğu zaman bu, varsayımların hepsinden zayıf tek bir koşuldur. Varsayımın başka bir seçeneği yazılmışsa (`instead_of`) sonucun neye dönüştüğü verilir. Varsayımın ne kadar şaşabileceği (`off_by`) ve büyüklüklerin aralıkları (`between`) yazılmışsa farkın üst sınırı kesirlerle hesaplanır.

7. **Küçük bir terimi atmak eşitlik değildir.** Sayılar için `e² = 0`, `e = 0` demektir ve ondan yanlış sonuçlar çıkar. `basis = "truncation"` bu yüzden bir hesap kuralıdır: küçük olana bölünmez, sonucun kuvveti sayılmaz, eşitsizlik gösterilmez, örnekler `a = 1 + e` biçimindedir. Atılan terimin sonuca etkisi yine 6. maddedeki eşitlikten kesin olarak bilinir. Böyle türetilen bir sonuç başka bir sonuçta kullanılınca da yaklaşıktır: tam hesaba girmez, değişim hızı alınmaz ve atılan terim yeni sonucun dayanakları arasında yazar. Aynı sonucun hiçbir şey atmayan bir türetimi de varsa o tam sayılır.

8. **Tek bir anda tutan varsayım ayrı yazılır** (`momentary = true`). `A' = 0`, "A en büyük" demek için de "A sabit" demek için de yazılır; ikisi başka varsayımlardır. Bir anda tutanın değişim hızı kullanılmaz. Ondan çıkan sonuç da o an için geçerlidir ve çıktı bunu söyler. Aynı sonuç her an tutan varsayımlardan da çıkıyorsa önce o yol verilir. Tanım, matematik ve atılan terim her an tutar.

9. **Birimler ayrıca denetlenir.** Toplanan her terimin birimi aynı olmalıdır. Cebir, eksik bir `c²` çarpanını göremez. Hatanın sınırı hesaplanırken aralıkların sayıları da formüle konur; o zaman kilometre ile metre karışamaz. Karışıyorsa sınır verilmez ve hangi formülde karıştığı yazılır.

10. **Tanım yalnızca ad verir.** Zaten anlamı olan bir büyüklük için ikinci bir eşitlik tanım sayılmaz, varsayım olarak yazılması istenir. Tanımın işareti de görünmelidir.

11. **Projenin geri kalanına bağlanır.** Varsayım bir notu (`note = "orbit.point_masses@1"`) ve bir koşulu (`condition = "A.point_masses"`) adlandırabilir. `ykn theory check` sonucun notunda adı geçmeyen dayanağı söyler. `ykn verification assumptions --without A.point_masses` artık yalnızca kod iddialarını değil, düşen kuramsal sonuçları da listeler. `[tool.ykn] theories` yazılmışsa `ykn check --offline` ve `ykn doctor` kuramlara da bakar.

12. **İnsan için bir sayfa vardır.** `ykn theory page` her sonucu tek cümle olarak yazar: sonuç, "as long as", gereken varsayımlar. Her varsayımın arkasında, tutmadığında ne olduğu durur. Sayfa betik çalıştırmaz ve dışarıdan bir şey yüklemez (T13, T17).

13. **Her iş sayılan bir sınırda durur.** Sınır saniye değil, çokterimli çarpımı sayısıdır; aynı dosya her makinede aynı yanıtı verir. Formüldeki bir sayı en çok 1000 basamaklıdır; daha uzunu dosyanın kusuru olarak söylenir. Dış program ve bağımlılık yoktur.

14. **Sonuçlar birbirinin üstüne kurulur** (2026-12-27, V-181). Bir sonuç yalnızca varsayımlardan türetilemezse, ondan önce türetilmiş sonuçlar da denenir. Böyle bir türetimin yanında `by way of` ile önceki sonucun adı durur. Dayandığı varsayımlar yine sonuna kadar yazılır: önceki sonucun varsayımları da bunun varsayımlarıdır. Yazar `using` ile önceki bir sonucu kendisi adlandırdıysa YKN başka bir sonuç denemez.

15. **Açıların ve üstellerin toplama ve kat kuralları bilinir** (V-181). `sin(2*a)`, `cos(a - b)`, `exp(a + b)`, `log(exp(x))` ve `exp(a*log(x))` öteki yazımlarıyla aynı büyüklüktür. Katlar en çok sekize kadar açılır. `sinh`, `cosh`, `tanh`, bunların tersleri, `log2`, `log10` ve `abs` birer kısaltmadır: `sinh(F)`, `(exp(F) - exp(-F))/2` diye okunur. Böylece bir işlevin türevi, tersi ve işareti için ayrı bir kural yazılmaz.

## Reddedilen seçenekler

- **Bir cebir sistemine bağlanmak** (SymPy, Singular, Macaulay2). Bağımlılıksız paketi bozardı ([ADR-0001](ADR-0001-name-and-license.md)). Yanıtı yine de burada denetlemek gerekirdi; denetim zaten işin küçük parçası.
- **SMT çözücüye sormak** (Z3). "Evet" der, ama hangi varsayımın ne kadar katkı verdiğini söylemez. 6. maddedeki eşitlik özdeşlik olmadan elde edilemez.
- **Kuramı doğrudan Lean'de yazmak.** Kullanıcıdan önce Lean öğrenmesini isterdi. Karşı örnek, düzeltme terimi ve eksik varsayım için yine ayrı bir araç gerekirdi.
- **Varsayımı yalnızca metin olarak tutmak.** Notlar bunu yapıyor. Yazarın unuttuğu varsayımı bulamaz.
- **Formülü sayılarla sınamak.** Rastgele noktalarda tutması türetim değildir. YKN bunu yalnızca aramayı kısaltmak ve çıkmayanı elemek için kullanır.
- **`e² = 0` yazımını eşitlik saymak.** İlk taslak böyleydi ve `e = 0` "türetti".

## Kapsam dışı ve açık kalanlar (`pending`)

- **Yalnızca cebir.** Kesirli ifadeler ve 15. maddedeki işlevler okunur. Orada sayılmayan bir özellik `mathematics` türünde bir varsayım olarak yazılabilir; `asinh(sinh(x)) = x` örneğin türetilmez. İntegral ve "her … için" yoktur. Vektörler ve kısmi türevler [ADR-0054](ADR-0054-vectors-and-fields.md) ile geldi.
- **Diferansiyel denklem çözülmez.** `x'' = -k*x` yazan bir kuramdan `x = cos(…)` çıkmaz. Korunan büyüklük ve bir andaki ilişkiler çıkar.
- **Karşı örnek bir andır.** Zamanla değişen kuramda örnek, büyüklüklerin ve en çok ikinci hızlarının bir andaki değerleridir. O andan geçen bir hareketin varlığı ayrıca gösterilmez.
- **`not derivable` "yanlış" demek değildir.** Sinüs gibi bir işlevin değeri kesir olmadığı için böyle kuramlarda karşı örnek de verilmez. Bir kesir ile bir kökün çarpımı da örneğe yazılamaz.
- Varsayımın doğada tutup tutmadığı burada karara bağlanmaz.
- Bir kuram dosyası başkasını içe almaz.
- Bağımsız inceleme yapılmadı. Kodu, testleri ve bu kararı aynı ajan yazdı. Denetleyicinin kendisi ispatlanmış değildir; eşitlikler için ikinci bir göz [ADR-0046](ADR-0046-lean-export.md)'dır.

## Geri alma

`ykn.theory` paketi, `ykn.reporting` altındaki `theory`, `theory_links`, `theory_page` ve `mathml` modülleri, `ykn theory` komutları ve `theories` anahtarı birlikte silinebilir. Notlar, iddialar ve kanıt kayıtları etkilenmez; hiçbiri bu dosyalara yazmaz.

## Sonuçlar

- Yedi örnek kuram [`examples/theories`](../examples/theories) dizinindedir: iki cisim ve Kepler'in üçüncü yasası, Jacobi sabiti, Ay'la dönen çerçevede aynı integral, basık bir gezegenin çevresinde çembere yakın yörünge, sarkaç, atmosfere giren kapsül, serbest dönen gövde. Rehber: [adoption/03_theories.md](../adoption/03_theories.md).
- İlk gerçek deneme Uncertis'in 49 teoremidir ([not](../adoption/uncertis_theories.md)). Hepsi türetildi, beşinin varsayımı gereğinden güçlü çıktı. 8. maddeyi, eşitsizlikten okunan işaretleri ve kök seçimini bu deneme getirdi. İki yanlış "çıkmıyor" yanıtı da onda bulundu.
- Yeni bağımlılık yoktur. `ykn.theory` yeni bir katmandır; `ykn._core` dışında bir şey kullanmaz.
- Yazarken bulunan iki tür hata sınamalara girdi. Bir dosyada herhangi bir yerde `sqrt(a)` geçmesi, `a ≥ 0` sonucunu hiçbir varsayım olmadan "türetmeye" yetiyordu. Önceki bir sonucun verdiği işaret, onun arkasındaki varsayım yazılmadan kullanılabiliyordu. Aynı gün yapılan ikinci okumada üçüncüsü bulundu: `e² = 0` atılarak bulunan bir sonuç, `using` ile taşınınca tam eşitlik sayılıyor ve `e = 0` "türetiyordu" (V-168).
- Kanıt: `tests/unit/test_theory_*.py`, `tests/integration/test_theory_command.py`, `tests/integration/test_uncertis_theories.py`, V-163, V-164 ve V-168.
