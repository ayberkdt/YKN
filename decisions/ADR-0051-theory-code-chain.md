# ADR-0051: Kuram ile kod arasındaki bağ ve bütün kayıtların tek zinciri

Durum: Önerildi (2026-12-26; uygulandı) · Tarih: 2026-12-26 · Karar sahibi: depo sahibi

## Bağlam

Kuram dosyası bir sonucun hangi varsayımlardan çıktığını gösteriyor ([ADR-0045](ADR-0045-theories.md)), `ykn read` ise bir işlevin hangi formülü hesapladığını okuyor ([ADR-0050](ADR-0050-reading-code.md)). İkisi birbirini tanımıyordu. Kuramdaki `T` ile koddaki `period` arasındaki ilişki yalnızca yazarın aklındaydı.

Kayıtlar arasında da aynı kopukluk vardı. Varsayımlar kuramda, koşullar yöntemde, iddialar kanıt günlüğünde, notlar bellekteydi. "Bu varsayım yanlışsa neye yeniden bakmalıyım?" sorusu her kayda ayrı ayrı soruluyor, aradaki işlevler hiç görünmüyordu.

## Kaynak

J. de Kleer, "An assumption-based TMS", Artificial Intelligence 28 (1986): bir sonucun birden çok varsayım kümesinden çıkabildiği, bir varsayım geri çekilince sonucun ancak bütün kümeleri bozulursa düştüğü hesap. Önceki turlarda okunmuştu ([literatür notu](../research/04_literature_2026-12.md)); burada var olan kayıtların üzerine uygulandı.

## Karar

1. **Kuram bir işlevi adıyla gösterir.** Yeni tablo `[code.AD]`:

   ```toml
   [code.period]
   function = "orbits.kepler.period"
   gives = "T"
   takes = { mu = "G*(m1 + m2)" }
   ```

   `gives` işlevin kuramdaki karşılığını, `takes` girdilerinin ne olduğunu söyler. Yazılmayan girdi aynı adlı büyüklüktür. Birden çok sayı döndüren işlev için `gives` bir liste ya da parça adlarıyla bir tablodur; dizi alan girdi `state = ["x", "y", "x'", "y'"]` diye yazılır. `given` bir argümanı bir değere bağlar, `using` türetimde neyin kullanılacağını sınırlar, `claim` okunamayan bir işlevi gösterecek iddiayı adlandırır.

2. **İşlevin döndürdüğü şey, kuramın bir önermesi olur.** Kaynaktan okunan formülde girdilerin yerine kuramdaki karşılıkları konur: `T = 2*pi*sqrt(a^3/(G*(m1 + m2)))`. Bundan sonrası kuramın kendi işidir; türetim aranır, gereken varsayımlar bulunur. Dallanan işlevin her yolu ayrı bir önermedir.

3. **Önce sayılar sorulur.** Varsayımların tuttuğu noktalar altmış basamakla kurulur (`ykn.chain.points`); burada `sin(E)` gerçek değerindedir. İşlev bir noktada kuramdan ayrılıyorsa iş biter: o noktanın sayıları, varsa sabit çarpan ve işlevin kuramdaki hangi öteki seçimle uyuştuğu yazılır. Yirmi dört noktada tutuyorsa türetim aranır. Yalnızca noktalarda tutan bir işlev için "agrees, not derived" denir; "follows" denmez.

4. **İşlevin ara sonuçları tanınır.** `hypot(x, y)` her noktada `r` değerini alıyorsa ve `r = sqrt(x^2 + y^2)` türetilebiliyorsa formülün geri kalanı `r` ile yazılır; kuramın `r` hakkında bildikleri kullanılabilir. Eşit argümanlı işlevler de böyle tanınır: `m = m0 - q*t` iken `log(1 - q*t/m0)`, `log(m/m0)` olur.

5. **Okunamayan işlevin sözü tutulur, ama adı yazılır.** Yakınsayana kadar dönen bir çözücü okunamaz. Onu çağıran işlev, çözücü sözünü tutuyormuş gibi değerlendirilir; bunun için çözücüden tam olarak kaydının söylediği şeyin istendiği de türetilmek zorundadır. Yanıtta "as long as … gives E" yazar.

6. **Kuramın dışladığı yol sayılmaz.** `if r <= 0` kuramda `r` pozitifken ölü bir daldır ve öyle yazılır. İşlevin hata fırlattığı ama kuramın izin verdiği değerler ayrıca söylenir.

7. **Bütün kayıtlar tek çizgededir** (`ykn.chain.graph`). Düğümler: kaynak, koşul, varsayım, sonuç, bir işlevin kurama göre verdiği şey, işlev, iddia, not. Her düğümün yolları vardır; her yol, tek başına yeten bir düğüm kümesidir. Aynı şeyin iki yerdeki kaydı (varsayım, notu ve koşulu) her soruda tek şeydir.

8. **`ykn why AD` neye dayandığını, `ykn impact AD` neyin ona dayandığını söyler.** Ad bir varsayım, sonuç, işlev, iddia, koşul, kaynak ya da not olabilir. `impact` düşenlerin yanında ayakta kalanları da yazar. Not adları ve `--store` eskisi gibi yanıtlanır.

9. **Kod kuramdan ayrılırsa `ykn check --offline` başarısız olur.** `ykn theory code` ayrıntıyı yazar; çıkış kodu 0 (hepsi türetildi), 1 (biri ayrılıyor ya da yok), 3 (karar verilemeyen var).

10. **Kuram katmanı iki şey daha öğrendi.** Birincisi, bir toplamın işareti parçalarının bulunduğu aralıklardan da çıkar: `0 <= e < 1` iken `1 - e*cos(E)` pozitiftir, çünkü hiçbir kosinüs 1'i aşmaz. İkincisi, `x^2 = y^2` ve ikisi de negatif değilse `x = y`; toplamları sıfırsa ikisi de sıfırdır. İki kural da türetim denetleyicisindedir ve hangi koşula dayandıklarını yazar.

## Ne gösterir, ne göstermez

"follows", işlevin kesin aritmetikte kuramın dediğini hesapladığını, o varsayımlar tuttuğu sürece gösterir. Kayan noktalı hatayı `ykn read --from` sınırlar. Varsayımların doğa için doğru olup olmadığını hiçbiri göstermez. Okuyucunun kendisi ispatlanmadı ([ADR-0050](ADR-0050-reading-code.md)).

## Reddedilen seçenekler

- **Bağı koda yazmak** (bir süsleyiciyle). Kod kuramı tanımak zorunda kalırdı; kuram dosyası kodu hiç değiştirmeden bağlayabiliyor.
- **Okunamayan işlevi çağıranı da okunamaz saymak.** Zincir ilk çözücüde kopardı. Sözü adıyla yazmak hem dürüst hem kullanışlı.
- **Noktalarda tutmayı yeterli saymak.** Kolay olurdu; ama YKN'nin "gösterildi" dediği şey ölçü değil türetimdir.

## Kapsam dışı ve açık kalanlar (`pending`)

- Vektör büyüklükler: dizi alan ve döndüren işlevler bugün bileşen bileşen bağlanıyor.
- Bir işlevin bir formüle ancak belli bir hatayla yaklaştığını söylemek (seri kesmesi gibi).
- `ykn graph` resmi varsayımları göstermiyor; yanıt metin ve JSON olarak var.
- Büyük kuramlarda ilk yanıt saniyeler sürebilir; sonuçlar diske yazılmıyor.

## Geri alma

`[code]` tablosunu silen kuram dosyası eskisi gibi çalışır. `ykn.chain` paketini, `theory code` komutunu ve `why`/`impact` komutlarının not dışındaki yanıtlarını kaldırmak yeter; hiçbir kayıt biçimi değişmedi.
