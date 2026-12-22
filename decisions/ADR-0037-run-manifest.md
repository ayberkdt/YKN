# ADR-0037: Koşu bildirimi

Durum: Önerildi (2026-12-23) · Tarih: 2026-12-23 · Karar sahibi: depo sahibi

## Bağlam

[ADR-0028](ADR-0028-log-checkpoints.md) kaydedilmiş bir başarısızlığın silinmesini görünür yaptı ve şunu açık bıraktı: hiç kaydedilmeyen koşu iz bırakmaz. Bir iddiaya işaretli iki test olsun; biri geçsin, öteki kalsın.

| Yapılan | fb98879'daki sonuç (`release`) |
|---|---|
| Kalan test `-k "not bad"` ile dışarıda bırakılıp kayıt alındı | `supported`, tanı yok |
| Kalan testin dosyası bozuk bir `import` yüzünden toplanamadı | `supported`, tanı yok |
| Koşu `-x` ile ilk hatada durdu; öteki testler hiç koşmadı | tanı yok |
| Kontrol noktası yokken kalan kaydın olayı ve ham dosyası silindi | `supported`, tanı yok |

Her birinde günlük eksiksiz görünür. Oysa testi iddiaya işaretleyen yazar, onu o iddianın kanıtı saymıştır.

## Kaynak

in-toto `test-result` yüklemi 0.1.0 (özgün metin, [literatür notu](../research/04_literature_2026-12.md), "Yedinci tur"): bir koşunun bütün testlerini sonuçlarına göre adlarıyla listeler. YKN'nin bildirimi buna dışarıda bırakılan testleri, toplanamayan dosyaları ve koşunun nasıl daraltıldığını ekler. Biçim aynı değildir.

## Karar

1. **Bildirim.** Kayıt açık olan her pytest koşusu, sonunda `runs/RUN-<16 hex>.json` dosyasını yazar. Dosya içeriğiyle adlandırılır ve işaretli her test ile iddia için bir satır taşır: sonuç (`pass`, `fail`, `inconclusive`, `not_run` ya da `deselected`), neden, konu sürümü ve yazılan kayıtlarla ham dosyalarının özetleri. Koşunun hedefleri, `-k` ve `-m` ifadeleri ile toplanamayan dosyalar da yazılır. Mutlak yollar yazılmaz.

2. **Bağ.** Koşunun yazdığı her ham dosya aynı `session` değerini taşır. Bildirimi olmayan bir koşunun kayıtları bu yüzden tanınır. CI'da anahtar varsa bildirim HMAC ile tasdiklenir; kodun başlangıcı kayıtlarınkinden farklıdır, biri ötekinin yerine geçmez.

3. **Kaybolan başarısızlık.** Bildirimin `fail` dediği bir testin kaydı ve ham dosyası günlükte yoksa denetim `SE4019` verir ve hiçbir iddia `supported` olmaz. Ham dosya duruyorsa kayıt ondan yeniden türetilir (`SE4020`); bu davranış değişmedi.

4. **Hükümsüz test (`SE4024`).** Desteklenen bir iddiaya işaretli bir test bugünkü kodda hüküm vermemişse tanı verilir: `development`'ta uyarı, `release`'te hata. Destek durumu değişmez, çünkü sayılan kayıtlar gereksinimi karşılıyor; eksik olan, var olan bir testin sonucudur. Bir koşunun dışarıda bıraktığı testi başka bir koşu çalıştırdıysa tanı kalkar; takım birkaç koşuya bölünebilir. Bütün takımı koşan daha yeni bir bildirimde adı geçmeyen test artık yoktur ve sorulmaz. Toplanamayan bir test dosyası da aynı tanıyı alır: içindeki testlerin hangi iddiaya işaretli olduğu bilinmez. Dosyayı gösteren ya da bütün takımı koşan sonraki koşu tanıyı kaldırır.

5. **`release` notları.** Bildirimi olmayan koşulardan gelen kayıtların sayısı, bütün takımı koşan bir bildirimin bulunmaması ve tasdiksiz bildirimler yazılır.

6. **Kontrol noktası.** `ykn evidence checkpoint` bildirimleri de listeler (`runs`, isteğe bağlı alan). Eski kontrol noktaları okunmaya devam eder.

7. **Atlama nedeni.** Atlanan testin nedeni ham dosyaya yazılır. Denetim satırı onu `skip_reason` alanında taşır, plan ve boşluk listesi gösterir. Kaydı olmayan, dışarıda bırakılmış test de planda `run_skipped` olarak çıkar.

## Reddedilen seçenekler

- **İşaretleri test dosyalarından durağan olarak okumak:** işaret koşu sırasında da eklenebilir. Uncertis bütün işaretlerini bir kayıt dosyasından böyle ekliyor.
- **Hükümsüz testi olan iddiayı desteksiz saymak:** araç kurulu olmadığı için atlanan bir test, sayılan kayıtların gösterdiğini değiştirmez.
- **Bildirimi olay günlüğüne olay olarak yazmak:** olay tek bir kaydın yaşamını anlatır; bildirim bir koşuyu.

## Kapsam dışı ve açık kalanlar (`pending`)

- Kayıt kapalıyken yapılan koşu hâlâ iz bırakmaz. Bir testin kaldığını görüp işaretini silen, sonra kayıt alan kişi bildirimde görünmez.
- `--ignore` ile hiç toplanmayan dosya bildirimde yer almaz; `ini` dosyasındaki `testpaths` de koşuyu daraltmış sayılmaz.
- `pytest-xdist` ile her işçi kendi bildirimini yazar. İki işçiyle elle denendi: bölünmüş takım kuralı (madde 4) doğru sonuç verdi. Bağımlılık eklenmediği için otomatik testi yoktur; ana süreç özetinde "0 evidence record(s)" yazar, çünkü kayıtları işçiler yazar.

## Geri alma

Bildirimler ayrı bir dizindedir; silinmeleri kayıtları etkilemez ve `release` notlarında görünür. `SE4024` satırı silinirse önceki davranış döner.

## Doğrulama

[VERIFICATION](../VERIFICATION.md) V-137.
