# ADR-0056: Okunamayanı adıyla bırakıp gerisini okumak

Durum: Önerildi (2026-12-28; uygulandı) · Tarih: 2026-12-28 · Karar sahibi: depo sahibi

## Bağlam

YKN'nin hiç görmediği paketlerde yapılan ölçümde ([sonuçlar](../research/09_comparison_results.md)) `ykn docs`, açıklamasında formül olan 3.803 işlevin 2.871'ini hiç okuyamadı. En sık neden aynıydı: işlev, YKN'nin tanımadığı bir şeyi bir kez çağırıyordu. `w = np.linalg.eigvalsh(H)[0]` satırı okunmayınca `E = w + k*T/2` de okunmamış sayılıyordu.

Bu, [ADR-0050](ADR-0050-reading-code.md)'nin üçüncü maddesinin bedeliydi: tahmin yoktur, okunmayan şey varsa yanıt da yoktur. Kuralın kendisi doğru, uygulaması gereğinden katıydı. `w` ne olursa olsun `E - w`, `k*T/2`'dir. Bunu söylemek için `w`'yi bilmek gerekmez.

## Kaynaklar ve okunma derecesi

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Godefroid, "Higher-Order Test Generation", PLDI 2011 | Arama sonucundaki özet | Okunamayan işlevi yorumlanmamış işlev olarak taşımak; fikir buradan yeni değildir |
| Ramos ve Engler, "Under-Constrained Symbolic Execution: Correctness Checking for Real Code", USENIX Security 2015, s. 49–64 | Arama sonucundaki özet ve sunum | Tek işlevi, çevresi bilinmeden denetlemek; eksik bilginin boş alarm ürettiği uyarısı |

İki çalışma da hata arar, formül karşılaştırmaz. Burada alınan ders ikincisinden: bilinmeyen bir şeyin üstüne kurulan "yanlış" hükmü çoğu zaman boştur. Aşağıdaki 5. madde bu yüzden vardır.

## Karar

1. **Okunmayan ifade, kaynaktaki yazısıyla adlandırılır ve herhangi bir sayı olabilir** (`ykn.reading.partly`). `E = «np.linalg.eigvalsh(H)[0]» + k*T/2` gibi. Aynı yazı, aynı değerlerle iki kez geçiyorsa aynı sayıdır; değerlerden biri değiştiyse başka sayıdır (`#2`). Her sorulduğunda başka yanıt veren çağrılar (`random`, `next`, `read`) her geçişte yeni bir sayıdır.

2. **Okunmayan koşulun iki yanıtı da izlenir.** Her biri ayrı bir yoldur ve yanıtta yazar: "when «is_native(x)»", "when not «is_native(x)»". Bir yolda en çok beş açık koşul olur; sonrasında `if` tek bir deyim gibi geçilir.

3. **Okunmayan deyimden sonra, değiştirmiş olabileceği her ad herhangi bir sayıdır.** Döngünün, `with`'in ya da `try`'ın içi de böyledir. Sonucu kullanılmayan bir çağrının, bilinen bir bezeyicinin ve `with` satırının zararsız olduğu kabul edilir; kabul edilenler satırıyla listelenir.

4. **Bu yalnızca sorulan işlev içindir.** Onun çağırdığı proje işlevleri eskisi gibi katı okunur ya da adıyla kalır.

5. **"Farklı" demek zorlaştı.** Bir eşitlik ancak şunların hepsi doğruysa yanlış sayılır:
    - gösterilen girdide, o girdinin gidebileceği her yolda tutmuyordur. Bir yolun döndürdüğü şey okunmamışsa orada tutuyor olabilir;
    - izlenmeden geçilen bir `return` yoktur;
    - işlevin çevresinde ne yaptığı bilinmeyen bir bezeyici yoktur;
    - tutmamanın nedeni okunmayan bir şey olamaz; döndürülen sonuçların okunmayan bir parçası da buna girer;
    - formülün verdiği değer kodda başka bir adla durmuyordur. Duruyorsa yanıt o adı söyler: "in the code that is c_assumed, and c is something else".

    Biri eksikse yanıt `open` olur ve neyin karar verdiğini söyler: "is_native(x) decides, and is not read".

6. **"Aynı" demek, okunmayan ne olursa olsun aynı demektir.** Rastgele girdiler okunmayan her sayıya da rastgele değer verir. Kesin cebir de onu bir ad olarak taşır.

7. **Formüldeki işlev, kodun çağırdığı işlevdir.** `B = B_0 J_1(\alpha r)` ile `B_0 * j1(alpha * r)` karşılaştırılır: aynı ad, aynı girdi, aynı değer. Kod `J_1`'i başka bir şeyle çağırıyorsa yanıt `open`'dır: "the code does not ask J_1 for this". Adın gerçekten o işlev olduğunu YKN bilmez; yanıtta "J_1 is j1" yazar.

8. **Başka paketlerin sayı tutan türleri sayı sayılır.** `if not isinstance(x, torch.Tensor): raise` satırı `x`'in bir tensör olduğunu söyler; işlev sayı sayı okunur ve yanıt bunu yazar. Standart kitaplığın ve NumPy'nin türleri için bu yapılmaz, onların ne olduğu bilinir.

9. **Katı okuma değişmedi.** `ykn read` önce onu dener ve okuyamazsa neden okuyamadığını söyler; `--in-part` ile gerisini gösterir. `--is` ve `--from` işlevin tamamını ister. `ykn docs` kısmi okumaya kendisi geçer ve bunu yazar; JSON'da `read_in_part` ve `not_read` alanları vardır. Kanıt sayılan sınırlar ve kuram bağı yalnızca katı okumayı kullanır.

## Ne kadar güvenilir

- Rastgele yazılmış 4.000 program hem kısmen okundu hem çalıştırıldı; okunmayan her ifadeye koşuda ne çıktıysa o verildi. Dört girdiyle yapılan 16.000 karşılaştırmada iki sayı hiç ayrılmadı (V-187). Programları aynı ajan yazdı; insanların yazdığı her şey orada yok.
- Bir işlevin argümanını değiştirmediği her zaman görülmez. Sonucu kullanılmayan `f(x)` çağrısından sonra `x` bir sayıysa değişmez, bir nesne ya da listeyse herhangi bir şey olmuş sayılır.
- Okunmayan çok olunca yanıt da azalır: böyle okunan işlevlerin çoğunda formül yine karşılaştırılamaz, bu kez başka bir nedenle. Sayılar V-187'de.
- Hiç görülmemiş 200 pakette ([ikinci ölçüm](../research/11_second_measurement_results.md), V-189) karşılaştırılabilen formüllerin payı bu kararla %4,7'den %7,1'e çıktı. "Farklı" denen üç yerin ikisi boş alarmdı. 5. maddenin son iki koşulu onlardan sonra eklendi ve yeni paketlerde ölçülmedi.

## Reddedilen seçenekler

- **Eksik paketleri kurup çalıştırmak.** YKN okuduğu kodu çalıştırmaz; başka birinin paketini kurmak da bir güven kararıdır.
- **Yaygın paketlerin (PyTorch, xarray) işlevlerini tek tek tanımlamak.** Bir bölümü yapıldı (`torch.sqrt` gibi eleman eleman çalışanlar). Gerisi her sürümde değişen bir liste olurdu; adıyla bırakmak bakım istemez.
- **Okunmayan koşulun daha olası yanıtını seçmek.** Tahmin olurdu.

## Kapsam dışı ve açık kalanlar (`pending`)

- Kısmi okumada `--is`: formül verilse de okunmayan bir sonuç için "farklı" demek yanıltır.
- Çağrılan proje işlevlerinin kısmen okunması.
- Okunmayan iki ifadenin eşit olduğu (`np.sum(x)` ile `x.sum()`).
- Bağımsız inceleme.

## Geri alma

`src/ykn/reading/partly.py` ile `ykn docs` ve `ykn read`'in onu çağırdığı iki yer kaldırılır. Okuyucunun geri kalanı katı davranışına döner; 5. maddedeki koşullar o zaman kendiliğinden sağlanır.
