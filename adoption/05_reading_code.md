# Kodun hangi formülü hesaplıyor?

Bir işlevin makaledeki formülü hesaplaması beklenir. Hesaplayıp hesaplamadığı, ikisini yan yana okuyan kişiye kalır. `ykn read` işlevin kaynağını okur, hesapladığı formülü yazar ve başka bir formülle karşılaştırır. Projenden hiçbir şeyi çalıştırmaz, içe aktarmaz. Aşağıdaki komutları ve çıktıları bir test yeniden üretir.

Bu bölüm denemedir ([ADR-0050](../decisions/ADR-0050-reading-code.md), [ADR-0049](../decisions/ADR-0049-rounding-bounds.md); öneri durumunda). [In English](../docs/reading_code.md)

## Ne hesaplıyor?

`examples/orbits` içinde:

<!-- follow: example -->
```console
$ ykn read speed
orbits.ground.speed(t, a, e, mu=MU_EARTH)
  src/orbits/ground.py:25, read without running it

  angle = eccentric_anomaly(2*pi/(2*pi*sqrt(a^3/mu))*t, e)
  speed = sqrt(mu*(2/sqrt((a*(cos(angle) - e))^2 + (a*sqrt(1 - e^2)*sin(angle))^2) - 1/a))

  orbits.kepler.eccentric_anomaly stays a name: its loop at line 21
...
```

`speed` başka dosyadaki `position`'ı, o da iki işlevi daha çağırıyor. Hepsinin kaynağı okundu ve yerine kondu. `eccentric_anomaly` yirmi kez dönen bir döngü olduğu için adıyla kaldı; adımlarını `ykn read eccentric_anomaly` gösterir.

## Makaledeki formül mü?

```console
$ ykn read mean_motion --is "n = sqrt(mu/a^3)"
orbits.kepler.mean_motion(a, mu=MU_EARTH)
  src/orbits/kepler.py:13, read without running it

  mean_motion = 2*pi/(2*pi*sqrt(a^3/mu))

  the same as n = sqrt(mu/a^3), by exact algebra
    provided that a >= 0 and mu >= 0, which --where can say
    both mean something only while a != 0 and mu != 0 and sqrt(a^3/mu) != 0
```

Kod periyot üzerinden dolaşıyor, makalede ise bir kök var. *The same*, birinin ötekinden kesin cebirle türetildiği anlamına gelir. Türetimin dayandığı koşullar altında yazar.

Üste bir hata girerse yanıt bir sayıdır:

```console
$ ykn read period --is "T = 2*pi*sqrt(a^2/mu)"
...
  not the same as T = 2*pi*sqrt(a^2/mu)
    at a = 27.1, mu = 0.119: the code gives 2569.56923544, the formula 493.600599546
```

Üçüncü bir yanıt daha var. İki formül 24 noktada altmış basamakla aynı çıkar da türetim bulunamazsa `ykn` bunu olduğu gibi söyler. Çıkış kodu aynıysa 0, değilse 1, karar verilemediyse 3 olur; bir betik de sorabilir.

Formülü makalede durduğu gibi yaz: çarpma işareti olmadan `2 pi sqrt(a^3/mu)`, `Re^0.8`, `erfc(x/2)` ya da LaTeX'i. Nasıl anlaşıldığı yanıtta görünür:

```console
$ ykn read period --is "T = 2\pi\sqrt{\frac{a^3}{\mu}}"
...
  the same as T = 2\pi\sqrt{\frac{a^3}{\mu}}, by exact algebra
    read as T = 2*pi*sqrt(a^3/mu)
...
```

Girdiler hakkında bildiğini `--where "0 <= e < 1"` ile verirsin. İşlev birden çok sayı döndürüyorsa hangisini sorduğunu `--part` söyler: `ykn read position --is "x = a*(cos(angle) - e)" --part 0`.

## Açıklamadaki formülü tutuyor mu?

Formül çoğu zaman elinin altındadır: işlevin açıklamasında yazar. `ykn docs` onu oradan okur, kodun hesapladığıyla karşılaştırır.

```console
$ ykn docs
3 functions have a formula in the docstring. It is
  3  what the code computes
...
$ ykn docs speed
orbits.ground.speed
  src/orbits/ground.py:25, read without running it

  line 26: v^2 = mu*(2/r - 1/a)
    the code computes it, by exact algebra
    r is distance

the docstring does not say what distance is in the code

under which conditions: ykn read orbits.ground.speed --is "v^2 = mu*(2/distance - 1/a)"
```

Kodda `r` diye bir şey yok. Yerine `distance` konunca iki yan aynı çıktı, yanıt da bunu söylüyor. Neyin dışarıda kaldığını da yazıyor: işlev `distance`'ı üç girdiden kendisi hesaplıyor, açıklamada ise bunun formülü yok. Son satır, devam etmek için sorulacak sorudur. Bir de `src/orbits/drag.py` ekle:

```diff
--- src/orbits/drag.py
+def drag(rho, v, A, C_d=2.2):
+    """Drag on a satellite: F = 1/2 rho v^2 C_d A."""
+    return rho * v**2 * C_d * A
```

```console
$ ykn docs drag
orbits.drag.drag
  src/orbits/drag.py:1, read without running it

  line 2: F = 1/2 rho v^2 C_d A
    the code: drag = rho*v^2*C_d*A
...
    the code gives 2 times the formula, at every input
...
```

LaTeX da okunur (`.. math::`, `:math:`, `$…$`), çarpma işareti olmayan yazım da. Çıkış kodu bir formül ayrılıyorsa 1 olur.

Düz bir cümle yeter: "The force F = m a, where a is the acceleration." Üç şey işe yarar. Formülü ilk cümleye ya da kendi satırına yaz. Bir harf hangi argümanı anlatıyorsa söyle: `semi_major_axis: a in km`. Sonucun adını `Returns` altında ver. Yalnız bazı girdiler için söylenen bir formüle ("for laminar flow") yanlış denmez, çünkü `ykn` o girdilerin hangileri olduğunu bilmez.

Hangisinin yanlış olduğunu `ykn docs` söylemez. Bütün projeye sorulduğunda her formülü on iki rastgele girdide karşılaştırır; bu bir ispat değildir. Tek bir işlev sorulduğunda türetimi de arar. Kodda karşılığı bulunamayan bir ad kalırsa yanıt *not compared* olur; `ykn docs --all` her biri için nedenini yazar ([ADR-0055](../decisions/ADR-0055-docstring-formulas.md)).

*differs* yanıtını bir soru gibi oku. Hiç görmediği 200 pakette üç kez öyle dedi, biri doğruydu. Onu yanıltanlar o günden beri düzeltildi, ama bir sonraki pakette yenisi çıkabilir ([sonuçlar](../research/11_second_measurement_results.md)). O paketlerde formüllerin %7'sini karşılaştırabildi. Ötekiler işlevin hesaplamadığı bir şeyi anlatıyor ya da kodda olmayan bir ad kullanıyor. Düz cümle içindeki formüller o günden beri çok daha iyi okunuyor; bu ölçülmedi. İki dakikadan uzun süren işlev bırakılır; `--seconds` ona daha çok zaman verir. 1.900 formüllü bir proje iki çekirdekte yarım saat sürdü; `ykn docs orbits.ground` yalnız bir modüle bakar.

## Bir bölümü okunamıyorsa

Pek çok işlev başka bir paketi çağırır, `ykn` ise o paketin kaynağını okumaz. Aşağıda havanın yoğunluğu böyle bir paketten geliyor. `src/orbits/decay.py` dosyasını ekle:

```diff
--- src/orbits/decay.py
+import pymsis
+
+
+def deceleration(h, v, C_d, A, m):
+    """Drag in low orbit: a = 1/2 rho v^2 C_d A/m, where rho is the density of the air."""
+    rho = pymsis.calculate(h)
+    return rho * v**2 * C_d * A / (2 * m)
```

```console
$ ykn docs deceleration
orbits.decay.deceleration
  src/orbits/decay.py:4, read without running it
  read in part; what is not read stands for any value:
    line 6: pymsis.calculate(h) (pymsis.calculate is called, which is not read)

  line 5: a = 1/2 rho v^2 C_d A/m
    the code computes it, by exact algebra
...
$ ykn read deceleration --in-part
...
  deceleration = «pymsis.calculate(h)»*v^2*C_d*A/(2*m)
...
```

« ile » arasında okunmayan çağrı durur. Onun yerine herhangi bir sayı konabilir, formül için söylenen de hepsinde geçerlidir: `pymsis` hangi yoğunluğu verirse versin, sürükleme açıklamadaki gibi hesaplanıyor. O yoğunluğun doğru olup olmadığı ayrı bir sorudur ve henüz kimse sormadı.

Yanıt okunmayan şeye bağlıysa *not compared* çıkar. `ykn read` böyle bir formülü yalnızca `--in-part` ile verir. `--is`, `--from` ve `prove_formula` ise onu kabul etmez, çünkü onlar işlevin tamamı için söz verir ([ADR-0056](../decisions/ADR-0056-reading-in-part.md)).

## Seçenekli işlevler

Çoğu zaman formülü bir sözcük seçer. Böyle bir işlevi `src/orbits/rate.py` dosyasına koy:

```diff
--- src/orbits/rate.py
+import math
+
+
+def rate(a, mu, per="second"):
+    turn = math.sqrt(mu / a**3)
+    return 86400 * turn if per == "day" else turn
```

`ykn` varsayılan değerin gittiği yolu okur ve bunu söyler; başka bir yolu sen istersin:

```console
$ ykn read rate
...
  rate = sqrt(mu/a^3)

  read for per='second', the default (--with and --free change that)
...
$ ykn read rate --with per=day --is "n = 86400*sqrt(mu/a^3)"
...
  read for per='day', as --with says

  the same as n = 86400*sqrt(mu/a^3), by exact algebra
...
```

Varsayılan değer yoksa dayanacak bir şey de yoktur. O zaman yanıt bir formül değil, bir istektir: *per is compared with a text (say which one with --with per=day)*. Seçenek bir işlev, bir tür ya da bir numaralandırmanın üyesi de olabilir; modüldeki adıyla yazılır: `--with frame=Frame.ECI`.

## Yuvarlama ne kadar şaşırtıyor?

```console
$ ykn read period --from a=6500..42164
...
  period in floats, for mu = 398600.4418, a from 6500 to 42164:
    never farther from the formula than 3.0e-11, or 3.7e-16 of its value
    so every result has at least 15 correct digits
    the largest error at 200 random points: 1.4e-11
...
```

İlk iki satır iki uç arasındaki her sayı için geçerli bir sınırdır; adım adım aralıklarla hesaplanır. Rastgele noktalardaki hata, sınırın ne kadar sıkı olduğunu gösterir. C kitaplığındaki `pow`'un ölçüldüğü kadar doğru olduğu kabul edilir, yanıtta da yazar.

## Vektörler

Bir dizi alan bir işlevi `src/orbits/space.py` dosyasına koy:

```diff
--- src/orbits/space.py
+import numpy as np
+
+
+def gravity(r, mu):
+    return -mu * r / np.linalg.norm(r) ** 3
```

Kaynak `r`'nin uzunluğunu söylemez. Sen de söylemezsen `ykn` üç sayıyla okur ve bunu yazar: *read for r of length 3, which the source leaves open*. Uzunluğu `--shape` söyler:

```console
$ ykn read gravity --shape r=3
orbits.space.gravity(r, mu)
  src/orbits/space.py:4, read without running it

  gravity = -mu*r/norm(r)^3

  where r_0 to r_2 are the numbers of r
...
$ ykn read gravity --shape r=3 --is "a = mu*r/norm(r)^3"
...
  not the same as a = mu*r/norm(r)^3
    gravity_0, gravity_1 and gravity_2 differ
    at mu = -7.13, r_0 = 7.82, r_1 = -6.19, r_2 = 4.2: the code gives 0.0439960468126 for gravity_0, the formula -0.0439960468126
    the code gives -1 times the formula, wherever it was tried
```

Bunun için NumPy'nin kurulu olması gerekmez. İşlev üç sayı hesaplıyor; üçünün formülü üst üste konup kitaptaki tek satır bulundu. Böyle bir satır ancak cebir aynı üç formülü geri veriyorsa yazılır. Vermiyorsa her sayının kendi satırı olur.

`dot(a, b)`, `cross(a, b)`, `norm(a)` ve `vec(x, y, z)` [kuramlardaki](03_theories.md) anlamlarını taşır. `r[0]` ya da `r.x` dizinin bir sayısı, `y[0:3]` daha uzun bir dizinin ilk üçüdür. Altı sayılık bir hareket denklemi `--shape y=6 --is "motion[3:6] = -mu*y[0:3]/norm(y[0:3])^3"` ile sorulur.

## Yanıtı sakla

`ykn read` kayıt tutmaz. Bir iddia buna dayansın ve kod değişince haberin olsun istersen `ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42164` ile başla ([ilk adımlar](00_first_steps.md#bütün-bir-aralık-için-göster)). Yazdığı test, `ykn test` her koştuğunda aynı iki soruyu sorar.

`ykn start` yalnızca sayı alır. Dizi için testi sen yazarsın: `shapes` uzunluğu söyler, `box` dizinin her sayısını adlandırır. Yukarıdaki çekim işlevini uzayın koca bir bölgesi için, saniye kare başına pikometrenin onda biri kadar hatayla gösteren test şudur (uzunluklar km):

```python
@pytest.mark.ykn_claim("orbits.space.gravity#formula", kind="certified_numeric_bound")
def test_gravity():
    prove_formula(
        gravity,
        "a = -mu*r/norm(r)^3",
        box={
            "r[0]": [6500, 42164],
            "r[1]": [-42164, 42164],
            "r[2]": [-42164, 42164],
            "mu": 398600.4418,
        },
        shapes={"r": 3},
        absolute_error=1e-16,
        accept=["c_library"],
    )
```

İvme bir yönde 0 olabilir; orada göreli hata bir şey söylemez. Bu yüzden hata mutlak yazıldı.

Formülün arkasında bir kuram varsa işlevi kuram dosyasında adlandır. O zaman YKN işlevin hesapladığını varsayımlardan türetir, `ykn impact` de bir varsayım düşünce hangi işlevlere bakman gerektiğini söyler ([kuramlar](03_theories.md#kod-aynı-şeyi-mi-hesaplıyor)).

## Formül yoksa

Çoğu işlevin karşılaştırılacak bir formülü yoktur. Kopyalanıp her yeri değiştirilmemiş bir satır ise formül olmadan da belli olur. Böyle bir işlevi `src/orbits/transfer.py` dosyasına koy:

```diff
--- src/orbits/transfer.py
+import math
+
+
+def speeds(r1, r2, a, mu):
+    """Speed at both ends of a transfer orbit."""
+    v1 = math.sqrt(mu * (2 / r1 - 1 / a))
+    v2 = math.sqrt(mu * (2 / r1 - 1 / a))
+    return v1, v2
```

`ykn slips` projeyi okur ve kodun kendisiyle çeliştiği yerleri sorar:

```console
$ ykn slips
src/orbits/transfer.py:7  orbits.transfer.speeds
  v1 = math.sqrt(mu * (2 / r1 - 1 / a)); v2 = math.sqrt(mu * (2 / r1 - 1 / a))
  r1 stands in both, and there is r2 (left-over)

1 question about 8 files; which name is right only the author knows
where it is meant so, end the line with the comment  # ykn: meant
```

Böyle on soru var. Birbirinin değerini almış ortalama ile standart sapma, yer değiştirmiş iki argüman, bir şeyin kendisinden farkı, bitmiş bir döngünün değişkeni, derece cinsinden bir açının sinüsü ve yarım düzlemi yitiren `atan(y/x)` bunlardandır ([ADR-0057](../decisions/ADR-0057-slips.md)).

Hepsi sorudur, hüküm değildir; soru varken çıkış kodu 1'dir. Hiç görmediği 200 pakette 100 sorudan 26'sı gerçek bir yanlışa, 40'ı kimsenin bilerek yazmayacağı ama zararsız bir şeye götürdü. Boş soran kurallar bundan sonra daraltıldı ([sonuçlar](../research/11_second_measurement_results.md)). Satır bilerek öyle yazıldıysa sonuna `# ykn: meant` ekle, bir daha sorulmaz.

Hiçbir şey sorulmaması sayıların doğru olduğunu göstermez: o paketlerde insanların bulup düzelttiği 59 hatanın yalnız birini sordu, kurallar daraltıldıktan sonra hiçbirini. Testlere ancak adlarını verirsen bakılır, çünkü orada bir şey çoğu zaman bilerek kendisiyle karşılaştırılır.

## Neleri okur?

| Okunan | Nasıl |
|---|---|
| Dört işlem, üs, `math` | Formül olarak. `0.1` onda birdir; hiçbir kayan noktalı sayının tam öyle olmaması yuvarlamaya girer |
| `if`, `match`, koşullu ifade, `raise` | Her yol ayrı bir formüldür ve onu seçen karşılaştırmayla yazılır |
| Döngüler | Kaç kez döneceği girdiye bağlı değilse o kadar döndürülür |
| Girdinin ne olduğunu soran satırlar | Girdi bir sayıdır. Kaynak onun `int` ya da projenin bir sınıfından olmasını şart koşuyorsa (`isinstance`, tür notu) öyle sayılır ve yanıtta yazar. Sayı olmayanı sen söylersin |
| Projenin işlevleri, yöntemleri, veri sınıfları ve numaralandırmaları | Onların kaynağı da okunur. İki nesnenin `a + b`'si `__add__` ne diyorsa odur |
| Listeler ve NumPy dizileri | NumPy'deki gibi eleman eleman: dilim bir görünümdür, uzunluklar birbirine uydurulur, `axis` ve `ord` sayılır. Uzunluğu `--shape r=3` söyler. Kimse söylemezse kısa bir uzunluk denenir ve hangisi olduğu yazar; formül yalnızca o uzunluk içindir |
| Olasılık işlevleri | `erf`, `erfc`, `gamma`, `lgamma`, `NormalDist` adlarıyla kalır. Formülleri karşılaştırılır, yuvarlama hatalarına sınır verilmez |

`float32`, karmaşık sayılar, `einsum`, `linalg.solve`, `cumsum`, `floor`, `round`, `%`, bir şey yeterince küçülene kadar dönen döngüler ve SciPy'nin çözücüleri okunmaz.

Uzunluk dışında hiçbir şey tahmin edilmez. Sonuç okunmayan bir şeye bağlıysa yanıt formül değil, neden ve satırdır. Kabul edilen bir şey varsa, örneğin bir çağrının girdisini değiştirmediği, o da yazar.

Okuyucunun kendisi ispatlanmadı. Çalışan kodla karşılaştırıldı: yayımlanmış altı paketin 1.402 işlevinde (kendi belgelerindeki örneklerin girdileriyle ve rastgele girdilerle), Uncertis'in 355 işlevinde ve binlerce rastgele dizi programında ([V-171, V-176, V-180, V-184](../VERIFICATION.md)). `benchmarks/reading_packages.py` aynı karşılaştırmayı kurulu olan her paket için yapar.
