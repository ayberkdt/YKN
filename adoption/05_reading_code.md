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

Çarpma işareti yazılır (`2*pi`), üs için `^` ya da `**` kullanılır. Girdiler hakkında bildiğini `--where "0 <= e < 1"` ile verirsin. İşlev birden çok sayı döndürüyorsa hangisini sorduğunu `--part` söyler: `ykn read position --is "x = a*(cos(angle) - e)" --part 0`.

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

## Yanıtı sakla

`ykn read` kayıt tutmaz. Bir iddia buna dayansın ve kod değişince haberin olsun istersen `ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42164` ile başla ([ilk adımlar](00_first_steps.md#bütün-bir-aralık-için-göster)). Yazdığı test, `ykn test` her koştuğunda aynı iki soruyu sorar.

Formülün arkasında bir kuram varsa işlevi kuram dosyasında adlandır. O zaman YKN işlevin hesapladığını varsayımlardan türetir, `ykn impact` de bir varsayım düşünce hangi işlevlere bakman gerektiğini söyler ([kuramlar](03_theories.md#kod-aynı-şeyi-mi-hesaplıyor)).

## Neleri okur?

| Okunan | Nasıl |
|---|---|
| Dört işlem, üs, `math` | Formül olarak. `0.1` onda birdir; hiçbir kayan noktalı sayının tam öyle olmaması yuvarlamaya girer |
| `if`, koşullu ifade, `raise` | Her yol ayrı bir formüldür ve onu seçen karşılaştırmayla yazılır |
| Döngüler | Kaç kez döneceği girdiye bağlı değilse o kadar döndürülür |
| Projenin işlevleri, yöntemleri ve veri sınıfları | Onların kaynağı da okunur |
| Uzunluğu bilinen NumPy dizileri | NumPy'deki gibi eleman eleman: dilim bir görünümdür, uzunluklar birbirine uydurulur, `axis` ve `ord` sayılır. Bir girdinin uzunluğunu `--shape r=3` söyler |

Uzunluğu bilinmeyen diziler, `float32`, karmaşık sayılar, `einsum`, `linalg.solve`, `cumsum`, `floor`, `round`, `%` ve SciPy'nin çözücüleri okunmaz.

Hiçbir şey tahmin edilmez. Sonuç okunmayan bir şeye bağlıysa yanıt formül değil, neden ve satırdır. Kabul edilen bir şey varsa, örneğin bir çağrının girdisini değiştirmediği, o da yazar.

Okuyucunun kendisi ispatlanmadı. Çalışan kodla karşılaştırıldı: `fluids` paketinin karşılaştırılabilen 488 işlevinde, Uncertis'in 61 işlevinde ve binlerce rastgele dizi programında ([V-171, V-176](../VERIFICATION.md)).
