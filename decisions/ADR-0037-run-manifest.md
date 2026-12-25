# ADR-0037: Koşu bildirimi

Durum: Kabul edildi (2026-12-25; 2026-12-23'te önerildi ve uygulandı) · Tarih: 2026-12-23 · Karar sahibi: depo sahibi

## Bağlam

[ADR-0028](ADR-0028-log-checkpoints.md) kaydedilmiş bir başarısızlığın silinmesini görünür yaptı ve şunu açık bıraktı: hiç kaydedilmeyen koşu iz bırakmaz. Bir iddiaya işaretli iki test olsun; biri geçsin, öteki kalsın.

| Yapılan | fb98879'daki sonuç (`release`) |
|---|---|
| Kalan test `-k "not bad"` ile dışarıda bırakılıp kayıt alındı | `supported`, tanı yok |
| Kalan testin dosyası bozuk bir `import` yüzünden toplanamadı | `supported`, tanı yok |
| Kalan testin dosyası `importorskip` ile kendini atladı | `supported`, tanı yok |
| Koşu `-x` ile ilk hatada durdu; öteki testler hiç koşmadı | `supported`, tanı yok |
| Kod değişti, yalnızca geçen test yeniden koşuldu | `supported`, tanı yok |
| Test sıkılaştırıldı, kalınca dışarıda bırakıldı | `supported`, tanı yok |
| Yeni bir test yazıldı, kaldı ve hiç kaydedilmedi | `supported`, tanı yok |
| Kontrol noktası yokken kalan kaydın olayı ve ham dosyası silindi | `supported`, tanı yok |

Her birinde günlük eksiksiz görünür. Oysa testi iddiaya işaretleyen yazar, onu o iddianın kanıtı saymıştır.

## Kaynak

in-toto `test-result` yüklemi 0.1.0 (özgün metin, [literatür notu](../research/04_literature_2026-12.md), "Yedinci tur"): bir koşunun bütün testlerini sonuçlarına göre adlarıyla listeler. YKN'nin bildirimi buna dışarıda bırakılan testleri, toplanamayan dosyaları ve koşunun nasıl daraltıldığını ekler. Biçim aynı değildir.

## Karar

1. **Bildirim.** Kayıt açık olan her pytest koşusu, sonunda `runs/RUN-<16 hex>.json` dosyasını yazar. Dosya içeriğiyle adlandırılır ve işaretli her test ile iddia için bir satır taşır: sonuç (`pass`, `fail`, `inconclusive`, `not_run` ya da `deselected`), neden, konu sürümü ve yazılan kayıtlarla ham dosyalarının özetleri. Koşunun bütünüyle topladığı test dosyaları içerik özetleriyle, toplanamayan ya da kendini atlayan dosyalar ayrıca yazılır. Koşunun hedefleri, `-k` ve `-m` ifadeleri ile onu daraltan öteki seçenekler de yer alır. Mutlak yollar yazılmaz.

2. **Bağ.** Koşunun yazdığı her ham dosya aynı `session` değerini taşır. Bildirimi olmayan bir koşunun kayıtları bu yüzden tanınır. CI'da anahtar varsa bildirim HMAC ile tasdiklenir; kodun başlangıcı kayıtlarınkinden farklıdır, biri ötekinin yerine geçmez.

3. **Kaybolan başarısızlık.** Bildirimin `fail` dediği bir testin kaydı ve ham dosyası günlükte yoksa denetim `SE4019` verir ve hiçbir iddia `supported` olmaz. Ham dosya duruyorsa kayıt ondan yeniden türetilir (`SE4020`); bu davranış değişmedi.

4. **Hangi işaretli testler var?** Bir test dosyasının bugünkü içeriğini bütünüyle toplayan en yeni koşu, içindeki işaretli testleri söyler. O koşunun adını anmadığı test artık yoktur. Dosyası silinen test de yoktur. Dosya böyle bir koşudan sonra değiştiyse ya da yalnızca bir bölümü toplandıysa eski koşuların bildirdiği testler var sayılmaya devam eder. Kural koşunun seçeneklerine bakmaz: `--ignore`, alt dizinden başlatma, `--lf` ya da `conftest` içindeki `collect_ignore` ile üzerinden geçilen dosya toplanmış sayılmaz.

5. **Metindeki işaretler.** Hiçbir koşunun bugünkü içeriğiyle toplamadığı dosyalarda, metinde açıkça yazılı işaretler de okunur (`ykn.evidence.marks`): süsleyiciler, `pytestmark`, `parametrize` içindeki işaretler ve modülde bir kez atanan adlar. Dosyalar pytest'in öntanımlı adlarıdır (`test_*.py`, `*_test.py`). Hiçbir şey içe aktarılmaz.

6. **Hükümsüz test (`SE4024`).** Desteklenen bir iddiaya işaretli bir test bugünkü kodda hüküm vermemişse tanı verilir: `development`'ta uyarı, `release`'te hata. Testin kendi dosyası değiştiyse eski hükmü sayılmaz. Destek durumu değişmez, çünkü sayılan kayıtlar gereksinimi karşılıyor; eksik olan, var olan bir testin sonucudur. Bir koşunun dışarıda bıraktığı testi başka bir koşu çalıştırdıysa tanı kalkar; takım birkaç koşuya bölünebilir.

7. **Görülmeyen dosya (`SE4024`).** İşaretli testi olduğu bilinen bir dosyanın bugünkü içeriğini hiçbir koşu bütünüyle toplamadıysa, içinde günlüğün göstermediği işaretli bir test olabilir. Toplanamayan dosya, metninde işaret bulunan ve kendini atlayan dosya ve işaretinin iddiası hesapla bulunan dosya da böyledir. Kendini atlayan ve işarete benzer bir şey taşımayan dosya yalnızca `release` notlarında anılır. Hiçbir iddia desteklenmiyorsa bu tanı verilmez.

8. **`release` notları.** Bildirimi olmayan koşulardan gelen kayıtların sayısı, bütün takımı koşan bir bildirimin bulunmaması ve tasdiksiz bildirimler yazılır.

9. **Kontrol noktası.** `ykn evidence checkpoint` bildirimleri de listeler (`runs`, isteğe bağlı alan). Eski kontrol noktaları okunmaya devam eder.

10. **Plan.** Atlanan testin nedeni ham dosyaya yazılır; denetim satırı onu `skip_reason` alanında taşır, plan ve boşluk listesi gösterir. Kaydı olmayan ama var olan test planda `run_skipped` olarak çıkar: plan, yazılmış bir testi koşmayı yeni bir test yazmadan önce önerir.

## Reddedilen seçenekler

- **İşaretleri yalnızca test dosyalarının metninden okumak:** işaret koşu sırasında da eklenebilir. Uncertis bütün işaretlerini bir kayıt dosyasından böyle ekliyor. Metin bu yüzden yalnızca koşuların söylemediği yerde okunur.
- **Hedefi yazılmamış bir koşuyu bütün takım sayıp adını anmadığı testleri silinmiş saymak:** bu ADR'nin ilk taslağı böyleydi. `--ignore`, alt dizinden başlatma, `--lf` ve `collect_ignore` ile koşu bütün takım gibi görünüyor ve atlanan test tanıdan düşüyordu.
- **Hükümsüz testi olan iddiayı desteksiz saymak:** araç kurulu olmadığı için atlanan bir test, sayılan kayıtların gösterdiğini değiştirmez.
- **Bildirimi olay günlüğüne olay olarak yazmak:** olay tek bir kaydın yaşamını anlatır; bildirim bir koşuyu.

## Kapsam dışı ve açık kalanlar (`pending`)

- Kayıt kapalıyken yapılan koşu hâlâ iz bırakmaz. Bir testin kaldığını görüp işaretini silen kişi bildirimde görünmez; değişiklik Git geçmişindedir.
- `conftest` ile eklenen işaret metinde görünmez. Hiçbir koşunun toplamadığı bir dosyada böyle bir işaret varsa bilinmez; bütün takım hiç koşulmadıysa `release` notu bunu söyler.
- Projenin `python_files` ayarı okunmaz: başka adlı bir test dosyası ancak bir koşu onu topladıktan sonra bilinir.
- `pytest-xdist` ile her işçi kendi bildirimini yazar. İki işçiyle elle denendi: bölünmüş takım kuralı (madde 6) doğru sonuç verdi. Bağımlılık eklenmediği için otomatik testi yoktur; ana süreç özetinde "0 evidence record(s)" yazar, çünkü kayıtları işçiler yazar.

## Geri alma

Bildirimler ayrı bir dizindedir; silinmeleri kayıtları etkilemez ve `release` notlarında görünür. `SE4024` satırı silinirse önceki davranış döner.

## Doğrulama

[VERIFICATION](../VERIFICATION.md) V-137.
