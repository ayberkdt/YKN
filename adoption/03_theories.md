# Kuramlar: sonuç hangi varsayımlara dayanıyor

Bir formülün arkasında varsayımlar durur: cisimler nokta sayılır, sürtünme yoktur, açı küçüktür. `ykn theory` bu varsayımları ve onlardan çıkmasını beklediğin sonuçları bir dosyada tutar ve dört soruyu yanıtlar:

- Sonuç bu varsayımlardan çıkıyor mu?
- Hangi varsayım gerekli? Tutmazsa sonuç ne kadar şaşar?
- Aynı varsayımlardan başka ne çıkıyor?
- Sonuç çıkmıyorsa ne eksik?

Yanıtlar kesin cebirle bulunur; internet, ek kitaplık ya da dil modeli kullanılmaz. Aşağıdaki komutları ve çıktıları bir test yeniden üretir (`tests/integration/test_first_steps.py`). Bu bölüm denemedir ([ADR-0045](../decisions/ADR-0045-theories.md), [0046](../decisions/ADR-0046-lean-export.md), [0047](../decisions/ADR-0047-new-results.md), [0054](../decisions/ADR-0054-vectors-and-fields.md); öneri durumunda).

## Kuram dosyası

Dosyanın adı `.theory.toml` ile biter. İki cismin ortak kütle merkezi çevresinde dönmesini anlatan [örnekten](../examples/theories/two_bodies.theory.toml) birkaç satır:

```toml
[quantities]
G  = { means = "gravitational constant", unit = "m^3/(kg*s^2)", sign = "positive" }
w  = { means = "angular speed", unit = "rad/s", sign = "positive" }

[assumptions.distance]
says = "a = d1 + d2"
basis = "definition"

[assumptions.gravity]
says = "F1 = G*m1*m2/a^2"
basis = "law"
means = "Newton's law of gravitation, both bodies taken as points"

[results.kepler]
says = "w^2*a^3 = G*(m1 + m2)"
means = "Kepler's third law"
```

Her varsayım `basis` ile neden yapıldığını söyler:

| `basis` | Anlamı |
|---|---|
| `law` | Başka yerde sınanmış bir doğa yasası |
| `idealization` | Tam tutmadığı bilinen, işi kolaylaştıran kabul |
| `condition` | İncelenen durum |
| `measurement` | Ölçülmüş bir ilişki ya da değer |
| `hypothesis` | Tutup tutmadığı bilinmeyen öneri |
| `truncation` | Küçük bir terimin atılması, örneğin `e^2 = 0` |
| `definition` | Bir ifadeye ad verme |
| `mathematics` | Bir matematik teoremi |

Son ikisi her zaman yürürlüktedir; "bu olmasaydı" sorusu onlara sorulmaz. Matematik teoremini YKN ispatlamaz, senden doğru diye alır. Bu yüzden ona dayanan her sonucun yanında adı yazar: `with chain taken as mathematics`. Zamanla değişen büyüklük `varies = true` yazar, `x'` onun değişim hızıdır. Kök `sqrt(...)`, kuvvet `^` ile yazılır. `pi` bildirilmeden kullanılır; 3,14159… sayısıdır, başka bir büyüklüğün adı olamaz.

İşlevler `sqrt`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `exp` ve `log`. `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `log2`, `log10` ve `abs` da yazılabilir; her biri karşılığıyla okunur, `sinh(F)` örneğin `(exp(F) - exp(-F))/2` olarak. YKN bunların nasıl değiştiğini, hangisinin hangisini geri aldığını, `sin² + cos² = 1` özdeşliğini ve toplam ile kat kurallarını bilir: `sin(2*a) = 2*sin(a)*cos(a)`, `exp(a + b) = exp(a)*exp(b)`. Başka bir özellik gerekiyorsa `mathematics` türünde bir varsayım olarak yazarsın.

## Sonuç çıkıyor mu?

<!-- follow: clone -->
```console
$ ykn theory check examples/theories/two_bodies.theory.toml
examples/theories/two_bodies.theory.toml: Two bodies on circles around their common centre of mass
  the assumptions can hold together: there are numbers that satisfy all of them
  follows: balance: m1*d1 = m2*d2
      from reaction, circle_1, circle_2
  follows: kepler: w^2*a^3 = G*(m1 + m2)
      from gravity, reaction, circle_1, circle_2
  follows: faster: w^2*a^3 > G*m1
      from gravity, reaction, circle_2
```

`from` satırında sonucun gerçekten gereksindiği varsayımlar durur. Kütle merkezi sonucu çekim yasasına dayanmıyor: iki cismi hangi kuvvet tutarsa tutsun geçerli. Komut birimleri de denetler; bir sonuç çıkmıyorsa ya da varsayımlar çelişiyorsa çıkış kodu 1 olur.

Yanlış bir formül sorduğunda, onu bozan sayıları görürsün:

```console
$ ykn theory needs examples/theories/two_bodies.theory.toml "w^2*a^3 = G*m1"
w^2*a^3 = G*m1
  it does NOT follow, from gravity, reaction, circle_1, circle_2
  with G = 4, a = 2, m1 = 1, w = 1 the left side is 8 and the right side 4
Next: ykn theory missing examples/theories/two_bodies.theory.toml "w^2*a^3 = G*m1"
```

Bu sayılar bütün varsayımları sağlar ve formülü bozar. İkinci cismin kütlesi unutulmuş.

Sonuçlar bir makaledeki gibi birbirinin üstüne kurulabilir. [Gezegenin yanından geçen bir uzay aracının](../examples/theories/flyby.theory.toml) hızı, ondan önce türetilen uzaklıkla türetiliyor:

```console
$ ykn theory check examples/theories/flyby.theory.toml
examples/theories/flyby.theory.toml: A spacecraft that flies past a planet
  no contradiction, as far as algebra knows exp(-F), exp(F)
  follows: radius: r = a*(e*cosh(F) - 1)
      from along, across, with outside taken as mathematics
  follows: energy: v^2 = mu*(2/r + 1/a)
      from third_law, kepler, along, across, with outside taken as mathematics, by way of radius
  follows: areas: h^2 = mu*a*(e^2 - 1)
      from third_law, kepler, along, across
  no result needs open
```

`by way of` önceki sonucun adını verir. YKN yalnızca varsayımlardan bir türetim bulamadığında böyle bir adım arar; bir sonucun neye dayanacağını `using` ile kendin de yazabilirsin. `outside`, yazarın bildirdiği bir teorem: `e*cosh(F) > 1`.

## Bir varsayım tutmazsa ne olur?

```console
$ ykn theory needs examples/theories/two_bodies.theory.toml kepler
kepler: w^2*a^3 = G*(m1 + m2)
  from gravity, reaction, circle_1, circle_2
  needed: gravity (law): F1 = G*m1*m2/a^2
      without it: with G = 2, a = 3/2, m1 = 6, m2 = 3, w = 1 the left side is 27/8 and the right
      side 18
      when it is off by delta, left - right of the result is a^2*(m1 + m2)*delta/(m1*m2)
      with oblate instead: F1 = G*m1*m2/a^2*(1 + 3/2*J2*(R/a)^2): the result does NOT follow
        it becomes w^2*a^3 = G*(m1 + m2) + 3/2*G*J2*R^2*(m1 + m2)/a^2
...
  taken for granted: m1 > 0; m2 > 0
  it holds exactly when this is 0 (delta_NAME: left - right of an assumption):
      a^2*(m1 + m2)*delta_gravity/(m1*m2) + a^2*delta_reaction/m2 - a^2*delta_circle_1/m1 -
        a^2*delta_circle_2/m2
```

Her varsayım için sırayla:

- **`without it`**: öteki varsayımları sağlayan ama sonucu bozan sayılar. Varsayımın gerekli olduğunu bunlar gösterir.
- **`when it is off by delta`**: varsayımın iki yanı `delta` kadar farklıysa sonucun iki yanı ne kadar farklı olur. Yaklaşık değil, kesin bir eşitliktir.
- **`with oblate instead`**: dosyada çekim yasası için ikinci bir seçenek yazılı (`instead_of = "gravity"`). İlk cisim basıksa Kepler yasası yeni bir terim kazanıyor.

En alttaki satır sonucun gerçek sınırıdır: varsayımların hepsi birden biraz yanlış olabilir, sonuç bu toplam sıfır olduğu sürece geçerlidir.

## Bir anda tutan koşul

"Yavaşlama en büyük" ya da "top en tepede" gibi koşullar tek bir anı anlatır. Böyle bir varsayıma `momentary = true` yazılır. [Kapsül örneğinde](../examples/theories/capsule.theory.toml) atmosfere giren araç bir yerde en sert frenliyor:

```toml
[assumptions.hardest]
says = "A' = 0"
basis = "condition"
momentary = true
means = "the deceleration is at its largest"
```

```console
$ ykn theory needs examples/theories/capsule.theory.toml where_hardest
where_hardest: rho*H = beta*s
  from drag, no_gravity, straight, thin_air, at the moment of hardest
...
  needed: no_gravity (idealization): g = 0
...
      with gravity instead: g = g0: the result does NOT follow
        it becomes rho*H = beta*s + 2*H*beta*g0*s/V^2
...
```

Bundan çıkan sonuç da yalnızca o an için geçerlidir ve çıktı bunu söyler. İşareti unutursan `A` her an sabit sanılır; kuram çoğu zaman kendi kendisiyle çelişir ve `check` bunu yazar.

## Aynı varsayımlardan başka ne çıkıyor?

Ölçebildiğin büyüklükleri dosyada `measured = true` ile işaretle ya da `--among G,m1,m2` gibi say:

```console
$ ykn theory laws examples/theories/two_bodies.theory.toml
examples/theories/two_bodies.theory.toml: 5 law(s) between G, m1, m2, d1, a, w, 4 of them not stated in this file
  a*m2 = d1*(m1 + m2)
      not stated in this file; from reaction, circle_1, circle_2
...
  d1^3*w^2*(m1 + m2)^2 = G*m2^3
      not stated in this file; from gravity, reaction, circle_1, circle_2
  each has a checked derivation; whether it is known in the literature is open
...
```

Son yasa dosyada yazılı değildi: ikili yıldızların kütle fonksiyonu. Gökbilimciler onu yıllardır biliyor; komut bunu söyleyemez, çünkü literatüre bakmaz. "Bu dosyada yok" ile "yeni" aynı şey değildir.

Zaman içinde sabit kalanı `constant` arar. Ay'la dönen çerçevede, çerçeveye bağlı herhangi bir çekim alanı için:

```console
$ ykn theory constant examples/theories/moon_frame.theory.toml --of "x,y,x',y',z',w,U" --degree 4
examples/theories/moon_frame.theory.toml: products of x, y, x', y', z', w, U up to degree 4
  stays constant: w
      from even_turn
  stays constant: x^2*w^2 + y^2*w^2 - x'^2 - y'^2 - z'^2 + 2*U
      from motion_x, motion_y, motion_z, rigid, even_turn, with chain taken as mathematics
  nothing else of this form does, except what is made from these
```

Yanıt yalnızca denenen çarpımlar içindir. Logaritma gibi işlevler kendiliğinden denenmez; komut, dosyada geçip denenmeyenleri yazar. Denemek için adını `--of` listesine ekle. [Kapsül](../examples/theories/capsule.theory.toml) örneğinde `--of "log(V/V0),rho,H,1/beta,1/s" --degree 4`, hızın logaritması ile hava yoğunluğu arasındaki sabit toplamı bulur.

Bu arama bir varsayımın gerçekten gerekip gerekmediğini de gösterir. [Dönen gövde](../examples/theories/spinning_body.theory.toml) örneğinde birinci eksene bir motor bağlandığında enerji ve açısal momentum artık sabit değil. Bir büyüklük yine de sabit kalıyor:

```console
$ ykn theory constant examples/theories/spinning_body.theory.toml --of "I1,I2,I3,w1,w2,w3" --degree 4 --with motor --without start --without extreme
examples/theories/spinning_body.theory.toml: products of I1, I2, I3, w1, w2, w3 up to degree 4 without start and without extreme and with motor
  stays constant: I1*I2*w2^2 + I1*I3*w3^2 - I2^2*w2^2 - I3^2*w3^2
      from axis_2, axis_3
  nothing else of this form does, except what is made from these
```

## Ne eksik?

Sonucun çıkmadığını biliyorsan `missing` boşluğu kapatanları arar. Çekim yasasını dosyadan çıkarılmış sayalım:

```console
$ ykn theory missing examples/theories/two_bodies.theory.toml kepler --without gravity
kepler: w^2*a^3 = G*(m1 + m2)
  it does NOT follow without gravity
  it would follow with any one of these:
      the assumption gravity of this file, which was left out
      F1*a^2 = G*m1*m2
...
  each closes the gap; which one is true of nature is not decided here
```

Newton'un çekim yasası ilk öneri olarak geri geldi. Öteki öneriler de boşluğu kapatır; hangisinin doğada tuttuğuna sen karar verirsin.

## Küçük terimleri atmak

"Yörünge çembere yakın" gibi bir kabul `x^2 = 0` diye yazılır ve `basis = "truncation"` alır. Bu bir eşitlik değil, hesap kuralıdır: içinde `x^2` olan terimler atılır. Atılan kaybolmaz. [Örnekte](../examples/theories/near_circle.theory.toml) basık bir gezegenin çevresindeki yörüngenin en yakın noktası ilerliyor ve `J2^2` atılıyor:

```console
$ ykn theory needs examples/theories/near_circle.theory.toml advance
advance: P = 3/2*n*J2*(R/a)^2
  from circle, swing, flat
...
  needed: flat (truncation): J2^2 = 0
...
      because of what it drops, left - right of the result is -9/4*R^4*k*(k^2 + n^2)*J2^2/(a^4*(k
      + n)^2)
...
```

Son satır atılanın tam değeridir. `J2` biliniyorsa yaklaşımın hatası hesaplanabilir.

Böyle bir sonuç `using` ile başka bir sonuca taşınınca da yaklaşık kalır. Ondan tam bir eşitlik ya da değişim hızı çıkarılmaz; atılan terim yeni sonucun dayanakları arasında da yazar.

## Vektörler ve alanlar

Konum, hız, kuvvet gibi yönü olan büyüklükler tek satırda yazılır. Büyüklüğe `vector = 3` eklemek yeter; düzlemde `vector = 2` yazılır. [Uydu örneğinden](../examples/theories/satellite.theory.toml):

```toml
[quantities]
r = { means = "position from the centre of the planet", unit = "km", vector = 3, varies = true }

[assumptions.gravity]
says = "r'' = -mu*r/norm(r)^3"
basis = "idealization"
means = "only the planet pulls, and it pulls as a point would"

[assumptions.momentum]
says = "h = cross(r, r')"
basis = "definition"

[results.plane]
says = "h' = 0"
means = "the orbit stays in one plane"
```

Gezegen basıksa yörünge aynı düzlemde kalmaz. Çıktı ne olduğunu bileşen bileşen yazar; `h.x`, `h` vektörünün `x` bileşenidir:

```console
$ ykn theory needs examples/theories/satellite.theory.toml plane
plane: h' = 0
  from gravity
  needed: gravity (idealization): r'' = -mu*r/norm(r)^3
...
        it becomes h.x' = -3*J2*R^2*mu*r.y*r.z/norm(r)^5
        and h.y' = 3*J2*R^2*mu*r.x*r.z/norm(r)^5
        and h.z' = 0
...
```

Alan, yere göre değişen büyüklüktür: basınç, sıcaklık, elektrik alanı. Ona `field = true` yazılır. [Maxwell denklemlerinden](../examples/theories/maxwell.theory.toml):

```toml
[quantities]
E   = { means = "electric field", unit = "V/m", vector = 3, field = true }
rho = { means = "electric charge in a volume", unit = "C/m^3", field = true }

[assumptions.gauss]
says = "div(E) = rho/eps"
basis = "law"

[assumptions.ampere]
says = "curl(B) = mu*(J + eps*E')"
basis = "law"
```

Son satırdaki `eps*E'` terimini Maxwell ekledi. O olmadan yükün korunumu bu yasalardan çıkmıyor:

```console
$ ykn theory needs examples/theories/maxwell.theory.toml charge
charge: rho' + div(J) = 0
  from gauss, ampere
...
      with before_maxwell instead: curl(B) = mu*J: the result does NOT follow
        it becomes rho' + div(J) = eps*(E.x_x' + E.y_y' + E.z_z')
...
```

Vektörler ve alanlar için yazabileceklerin:

| Yazılış | Anlamı |
|---|---|
| `dot(a, b)`, `cross(a, b)`, `norm(a)` | Skaler çarpım, vektörel çarpım, boy |
| `vec(a, b, c)` | Bileşenleriyle yazılan vektör |
| `grad(f)`, `div(v)`, `curl(v)`, `lap(f)` | Gradyan, diverjans, rotasyonel, Laplasyen |
| `along(v, f)` | `v` ile giden birinin `f`'de gördüğü değişim, (v·∇)f |
| `d(f, x)` | `f`'nin `x` boyunca değişimi. Bir büyüklük için kısaca `f_x`, iki kez için `f_xx` |

`constant` alanlarda kaybolmayan bir şey arar: bir yoğunluğu ve onun nereye aktığını birlikte yazar. [Sığ sudaki dalga](../examples/theories/solitary_wave.theory.toml) için:

```console
$ ykn theory constant examples/theories/solitary_wave.theory.toml --of u,u_x --degree 3
examples/theories/solitary_wave.theory.toml: densities made of products of u, u_x up to degree 3
  is not lost: u
      flows along x: 3*u^2 + u_xx
      from motion
  is not lost: u^2
      flows along x: 4*u^3 + 2*u*u_xx - u_x^2
      from motion
  is not lost: u^3 - 1/2*u_x^2
      flows along x: 9/2*u^4 - 6*u*u_x^2 + 3*u^2*u_xx - u_x*u_xxx + 1/2*u_xx^2
      from motion
  there can be others: a flow was looked for among products of u, u_x, u_xx, u_xxx up to degree 4
```

## Kod aynı şeyi mi hesaplıyor?

Kuram `T` hakkında bir şey söylüyor, projede de `period` adında bir işlev var. İkisini bağlayan tablo şu:

```toml
[code.period]
function = "orbits.kepler.period"
gives = "T"
```

`gives` işlevin kuramdaki karşılığıdır. Girdiler adlarından tanınır; adı farklı olanı `takes = { mean = "M" }` söyler. YKN işlevi çalıştırmaz: kaynağını formül olarak okur, girdilerin yerine kuramdaki karşılıklarını koyar ve çıkanı kuramdan türetmeye çalışır. `examples/orbits` klasöründe:

<!-- follow: example -->
```console
$ ykn theory code
theories/kepler.theory.toml: A satellite on an ellipse around the Earth
  follows: code.period: orbits.kepler.period gives T
      T = 2*pi*sqrt(a^3/mu)
      from third_law
...
  agrees, not derived: code.eccentric_anomaly: orbits.kepler.eccentric_anomaly gives E
      E = angle_20 - (angle_20 - e*sin(angle_20) - M)/(1 - e*cos(angle_20))
        the same at 24 points in forty digits, and no derivation was found: its formula is too
          long for algebra
      by the numbers it needs kepler, closed
      claim orbits.kepler.eccentric_anomaly#main is to show it
...
```

İki yanıtın farkına dikkat et. `period` için bir türetim var. `eccentric_anomaly` ise yirmi adımda yakınsayan bir döngü; varsayımların tuttuğu yirmi dört noktada kuramla aynı sonucu veriyor, ama bunu gösteren bir türetim yok. Onu çağıran `position` ve `speed` bu yüzden "as long as … gives E" diyor.

Vektör alan işlevde dizi, aynı adlı vektörle eşleşir. `def acceleration(r, mu)` için `gives = "r''"` yazmak yeter; NumPy dizilerinin üç elemanı üç bileşendir. Hızı ayrı bir argüman olarak alan işleve `takes = { v = "r'" }` yazılır.

İşlev yanlışsa bunu sayılar gösterir. Periyot formülündeki küpü kareye çevir:

```diff
--- src/orbits/kepler.py
-    return 2 * math.pi * math.sqrt(a**3 / mu)
+    return 2 * math.pi * math.sqrt(a**2 / mu)
```

```console
$ ykn theory code
theories/kepler.theory.toml: A satellite on an ellipse around the Earth
  does NOT follow: code.period: orbits.kepler.period gives T
      T = 2*pi*sqrt(a^2/mu)
...
```

`ykn check --offline` de artık hata verir. Bir işlevin hangi yasalara dayandığını `ykn why orbits.ground.speed`, bir yasa tutmazsa neye yeniden bakılacağını `ykn impact third_law` söyler.

## Sayfa ve ikinci denetim

```sh
ykn theory page examples/theories/jacobi.theory.toml
ykn theory lean examples/theories --output Theories.lean
```

İlk komut kuramı insan için bir sayfaya çizer: her sonuç bir cümle, altında gereken varsayımlar, her birinin arkasında tutmadığında ne olduğu. Sayfa bulunduğun dizine `jacobi.html` adıyla yazılır; o adda bir dosya varsa komut durur, üzerine yazmak için adı `--output` ile verirsin. İkincisi eşitliklerin türetimini Lean teoremi olarak yazar; Lean kuruluysa `lean Theories.lean` onu YKN'den bağımsız olarak denetler. YKN'nin kendi örnekleri [`formal/Theories.lean`](../formal/Theories.lean) dosyasındadır ve CI'da derlenir.

## Kendi kuramını yaz

```sh
ykn theory new science/lift
ykn theory check science/lift.theory.toml
```

İlk komut çalışan küçük bir örnek bırakır. Büyüklükleri, varsayımları ve sonucu kendininkilerle değiştir. Birkaç öneri:

- Önce sonucu yaz ve `check` çalıştır. Unuttuğun bir varsayım varsa karşı örnek onu gösterir.
- Bir büyüklük hep artıysa `sign = "positive"` yaz. Bölme ve kök alma buna dayanır; yazılmazsa sonuç çıkmayabilir.
- Uzaklık gibi bir kök için ayrı ad ver: `r = sqrt(x^2 + y^2)`, `basis = "definition"`.
- Bilinen bir özdeşlik gerekiyorsa (`sin(2*a) = 2*sin(a)*cos(a)` gibi) `basis = "mathematics"` ile ekle.
- İkinci derece bir denklemin kökünü istiyorsan hangi kök olduğunu da söyle. `x > -b/(2*a)` gibi bir koşul ya da ondan önce gelen bir sonuç bunu belirler. Eksikse `missing` gereken koşulu yazar.

Projede kalıcı olsun istersen `pyproject.toml` içine yaz; `ykn check --offline` ve `ykn doctor` kuramlara da bakar:

```toml
[tool.ykn]
theories = ["science"]
```

Varsayım bir nota (`note = "orbit.point_masses@1"`) ya da yöntemlerin kullandığı bir koşula (`condition = "A.point_masses"`) bağlanabilir. O zaman `ykn verification assumptions --without A.point_masses`, koşul geri çekildiğinde hem hangi kod iddialarının hem de hangi kuramsal sonuçların düştüğünü yazar.

Bitmiş bir projede nasıl durduğunu görmek istersen Uncertis'in 49 teoremi [böyle yazıldı](uncertis_theories.md).

## Dosyada yazılabilen her şey

Büyüklük (`[quantities]`):

| Anahtar | Ne söyler |
|---|---|
| `means` | Büyüklüğün ne olduğu |
| `unit` | Birimi, örneğin `"kg*m^2/s"`. Yazılırsa bütün formüllerin birimi denetlenir |
| `sign` | `positive`, `nonnegative`, `nonzero` ya da `any` (varsayılan) |
| `varies` | `true` ise zamanla değişir; yazılmazsa sabit tutulur |
| `time` | `true` ise zamanın kendisidir; en çok bir büyüklük olabilir |
| `vector` | Kaç bileşeni olduğu: `3` ya da düzlemde `2`. Bir kuramda hepsi aynıdır |
| `field` | `true` ise yere göre de değişir |
| `place` | `true` ise yerin kendisidir; adı `x`, `y` ya da `z` olur. Formülde yerin kendisi geçiyorsa gerekir |
| `measured` | `true` ise `laws` onu yasalarda kullanır |
| `between` | `[en küçük, en büyük]`, kendi biriminde. Hatanın sınırını hesaplamak için. Kilometre ile metre karışırsa sınır verilmez |

Varsayım (`[assumptions.ad]`):

| Anahtar | Ne söyler |
|---|---|
| `says` | Formülün kendisi. Eşitlik ya da eşitsizlik olabilir |
| `basis` | Neden yapıldığı; yukarıdaki sekiz sözcükten biri |
| `means` | Anlamı. Sayfada görünen cümle budur |
| `momentary` | `true` ise yalnızca bir anda tutar |
| `instead_of` | Hangi varsayımın yerine geçebileceği. İstenmedikçe yürürlükte değildir |
| `off_by` | İki yanının en çok ne kadar farklı olabileceği, formülün biriminde |
| `source` | Nereden alındığı |
| `note` | Onu kaydeden not, sürümüyle: `orbit.point_masses@1` |
| `condition` | Yöntemlerin kullandığı koşulun adı: `A.point_masses` |

Sonuç (`[results.ad]`):

| Anahtar | Ne söyler |
|---|---|
| `says` | Çıkması beklenen formül |
| `means` | Anlamı |
| `using` | Hangi varsayımlardan ve önceki sonuçlardan çıkacağı. Yazılmazsa yürürlükteki bütün varsayımlar, gerekirse önceki sonuçlar |
| `because` | Yalnızca eşitsizlikte: iki yanın farkı olan ve işareti görünen ifade, örneğin `"-(a - b)^2"` |
| `source`, `note` | Varsayımdaki gibi |

İşlev (`[code.ad]`):

| Anahtar | Ne söyler |
|---|---|
| `function` | İşlevin içe aktarma adı: `orbits.kepler.period` |
| `gives` | Döndürdüğü şeyin kuramdaki karşılığı. Birden çok sayı için liste, adlı parçalar için tablo: `{ period = "T", rate = "w" }` |
| `takes` | Girdilerin ve adı olan sabitlerin karşılığı: `{ mean = "M", state = ["x", "y"] }`. Yazılmayan, aynı adlı büyüklüktür |
| `given` | Bir argümanın değeri: `{ degree = 3 }`. İşlev o değer için okunur |
| `using` | Sonuçlardaki gibi |
| `claim` | Kaynağı okunamayan bir işlevi gösteren iddia |
| `means` | Anlamı |

Bir eşitsizlik kendiliğinden gösterilemediğinde `because` işe yarar. Farkın kareler toplamı olduğunu sen yazarsın, YKN bunun doğru olduğunu ve işaretini denetler.

## Neyi söyler, neyi söylemez

| Çıktı | Anlamı |
|---|---|
| `follows` | Denetlenmiş bir türetim var |
| `does NOT follow` | Bütün varsayımları sağlayan ve sonucu bozan sayılar var |
| `not shown` | Yalnızca çarpıp toplayan bir türetimin olmadığı kesin; sonuç yine de doğru olabilir |
| `open` | Arama sınırında durdu |

- **Varsayımın doğru olup olmadığını söylemez.** "Çıkıyor" demek "varsayımlar tutuyorsa doğru" demektir.
- **Yalnızca cebir bilir.** Kesirler, kökler, birkaç işlev, vektörler ve alanların değişimi okunur. İntegral yoktur, sınır koşulu ve tensör de yazılamaz. Yönler birbirine dik ve sabittir; küresel koordinatlardaki bir denklemi `x`, `y`, `z` ile yazarsın. Sinüs hakkında yalnızca yukarıdaki özdeşlikler ve 1'i aşmadığı bilinir; sarkaç örneğindeki "no contradiction, as far as algebra knows sin(theta)" bunu anlatır.
- **Zamanla değişen bir kuramda karşı örnek bir andır.** Büyüklüklerin ve hızlarının o andaki değerleri verilir.
- **Alanlarda karşı örnek bir noktadır.** Oradaki değerler denklemleri ve denklemlerin iki kez alınan değişimini sağlar. Bu noktanın çevresinde bir çözümün varlığı gösterilmez.
- **"Yeni" demez.** Bulduğu yasanın bilinip bilinmediğini sen ararsın.
