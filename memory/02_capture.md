# Kayıt alışkanlığı

Bellek, kayıt tutmak aramaktan ucuz olduğu sürece kullanılır. Bu belge neyin, ne zaman ve hangi maliyetle kaydedileceğini tanımlar. Altyapı buna göre seçilir, tersi değil.

## Ne zaman not yazılır

| An | Yazılan not | Süre hedefi (öneri, ölçülmedi) |
|---|---|---|
| Bir kaynaktan bir ifade alındı | `axiom`, `basis: source` | 2 dakika |
| Bir şey türetildi ya da gösterildi | `result`, `uses` ve `gaps` ile | 5 dakika |
| Bir işlev ya da yordam yazıldı | `method`, dayandığı sonuçlarla | 3 dakika |
| Bir koşu bitti | `observation`; başarısızsa ayrıca `attempt` | 2 dakika |
| Bir yol denendi ve bırakıldı | `attempt`, nedeniyle | 2 dakika |
| Bir seçim yapıldı | `decision`, gerekçesiyle | 2 dakika |
| Yanıtı bilinmeyen bir şey çıktı | `question` | 1 dakika |

Bir makalenin tamamı notlara bölünmez. Yalnızca yeniden kullanılacak ifadeler kaydedilir; çoğu makale için bu iki ile beş not arasındadır. Bir not yazmak yukarıdaki sürelerden belirgin biçimde uzun sürüyorsa sorun kullanıcıda değil biçimdedir ve biçim sadeleştirilir.

## Not dosyası

Notlar Git'te duran düz metin dosyalarıdır ([ADR-0008](../decisions/ADR-0008-notes-as-files.md)). Her dosya tek bir bildirimdir: JSON başlık ve altında serbest Markdown gövde.

```text
---
{"id": "example.stats.mean_variance", "kind": "result", "rev": 1,
 "statement": "Var[m] = sigma^2 / n.",
 "uses": ["example.stats.iid_sample@1", "example.stats.sample_mean@1"]}
---

Türetim: bağımsızlık altında varyanslar toplanır; n terim, her biri sigma^2 / n^2.
```

Başlık [note.schema.json](../schemas/note.schema.json) şemasına uyar ve denetimlerin tek girdisidir. Gövde insan içindir: türetim, şekil, bağlantı. Gövdedeki metin durum hesabına girmez; bir dayanak gövdede anılıp `uses` listesine yazılmamışsa yoktur ([SSS-MEM-001](01_axiomatic_notes.md)). Başlık biçimi olarak JSON seçilmiştir, çünkü standart kütüphaneyle ayrıştırılır ve depodaki kanonik kodlamayla özetlenebilir ([ADR-0004](../decisions/ADR-0004-canonical-json.md)). Dosya ayrıştırıcısı M1'de yazılmıştır; biçimin ayrıntıları [depo ve erişim](03_store_and_retrieval.md) belgesindedir.

Sürüm kuralı: ifadenin anlamı değişince bir sonraki `rev` ile yeni bir dosya yazılır; yazım düzeltmesi yeni sürüm açmaz. Eski sürümün dosyası silinmez, çünkü başka notlar ona sabitlenmiş olabilir ve denetim, anılan her sürümün kaydını ister. Dosya adı sürümü taşır: `<kimlik>@<sürüm>.md`.

## Oturum

Bir çalışma oturumu üç adımdır.

1. **Aç.** Hedefi bir cümleyle yaz. Hedefle ilgili `attempt`, `result` ve `decision` notlarını oku ([SSS-MEM-005](01_axiomatic_notes.md)).
2. **Çalış.** Yukarıdaki tablodaki anlarda not yaz. Taslak düşünceler not değildir; çalışma dosyasında kalır.
3. **Kapat.** Açık kalan her şeyi `question` ya da boşluk olarak yaz. Bir sonraki adımı tek cümleyle bırak. `check_store` 0 kusur vermeden oturum kapanmaz.

Bir modelin önerdiği not, insan okuyup onaylayana kadar `proposed/` dizininde durur ve hiçbir sorguya girmez. Modelin özeti kaynağın yerine geçmez; `basis: source` olan bir aksiyomu yalnızca kaynağı okuyan kişi onaylar ([SSS-AGT-001](../AGENTS.md)).

## İlk ölçüm (M0)

Altyapıya geçmeden önce alışkanlığın işe yarayıp yaramadığı ölçülür.

1. Son çalışmalardan 20–50 kayıt seçilir ve not biçiminde yazılır. Her notun yazım süresi kaydedilir.
2. Yanıtı önceden bilinen 10 soru yazılır: beşi "bu sonuç neye dayanıyor", üçü "bunu daha önce denedik mi", ikisi "bunu değiştirirsem ne etkilenir" türünde.
3. Her soru iki yolla yanıtlanır ve süre ölçülür: notlar olmadan (dosyalar, Git geçmişi, arama) ve notlarla (metin araması ve `ykn why`, `ykn impact` sorguları).
4. İki hafta günlük işte not tutulur; haftalık toplam kayıt süresi yazılır.

Geçmiş bir işi "notlar olmadan" ölçmek hafızayı kirletir: soruyu yazan kişi yanıtı bilir. Bu yüzden 10 sorunun en az yarısı, soruyu yazandan başka birine ya da bağlamı sıfırlanmış bir ajana sorulur. Bu yapılamıyorsa ölçüm yalnızca kaba bir gösterge sayılır ve öyle raporlanır.

Karar ölçütü: notlarla yanıt süresi belirgin biçimde kısalmıyor ya da haftalık kayıt süresi kazancı aşıyorsa biçim sadeleştirilir ve ölçüm yinelenir; [depo ve erişim](03_store_and_retrieval.md) katmanına geçilmez. Eşikleri kullanıcı M0 başında sayıyla yazar.

## Oturum şablonu

```text
Oturum: <tarih, sıra>
Hedef: <tek cümle>
Okunan önceki notlar: <kimlikler; yoksa "arandı, yok">
Yazılan notlar: <kimlik@sürüm listesi>
Bırakılan yollar: <attempt kimlikleri>
Açık kalanlar: <question kimlikleri ve boşluklar>
Sonraki adım: <tek cümle>
Kayıt süresi: <dakika>
```
