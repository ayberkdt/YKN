# ADR-0029: Bileşen iddialarından bütünün iddiasına

Durum: Kabul edildi (2026-12-25; 2026-12-22'de önerildi ve uygulandı) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

Bir hesap zincirinin sonucu hakkındaki cümle çoğu zaman parçaların iddialarından çıkarılır. Örneğin yerçekimi vekil modeli belirli yüksekliklerde, yörünge yayıcısı belirli bir ivme hatasına kadar sınanır; "bir gün sonra konum hatası en çok 1 m" cümlesi bu ikisinin toplamıdır. YKN bu çıkarımı görmüyordu. İki iddia da `supported` iken üç hata sessiz kalıyordu:

- bir bileşenin, iddiasının gösterildiği aralığın dışında kullanılması;
- hata bütçesinin toplanmaması;
- varsayımların döngüsel ya da birlikte gerçekleşemez olması, yani çıkarımın boş olması.

`ykn method compose` ([ADR-0013](ADR-0013-condition-solver.md)) iki yöntemin girdi ve çıktı tiplerini eşler; iddiaların kapsamına ve sayılarına bakmaz.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "Yedinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Incer vd., Pacti, arXiv:2303.17751 | Bölüm 2 (denklem 1–2, önerme 1, teorem 1) ve 4; metin çıkarma aracının aktarımından | Varsayım ve garantiden oluşan sözleşme, inceltme, bileşimin varsayımı; çıktıların ayrık olması ve döngü kısıtı |
| McConnell vd., Certifying Algorithms | [ADR-0025](ADR-0025-rechecked-certificates.md)'te | Yanıtın, onu ayrıca denetlenebilir kılan bir tanıkla verilmesi |

Doğrusal eşitsizliklerde çıkarımın çarpanlarla (Farkas, Motzkin) gösterilmesi ders kitabı bilgisidir. YKN her yanıtın çarpanlarını ya da noktasını yerine koyarak denetler; bu denetim kaynağa dayanmaz.

## Karar

1. **Bileşim belgesi.** `[tool.ykn] compositions` ile gösterilen bir JSON dosyası bütünün kapsamını, bileşen iddialarını birbirini besleme sırasıyla ve her birinin garantisini adlı büyüklükler arasında doğrusal eşitsizliklerle yazar:

    ```json
    {"schema": "ykn-composition/1",
     "composition_id": "lunar.position_error",
     "proposition": "the position error after a day is at most 1 m between 20 and 100 km",
     "scope": {"altitude": {"quantity": {"interval": [20, 100], "unit": "km"}}},
     "units": {"accel_error": "nm/s^2", "position_error": "m"},
     "components": [
       {"claim_id": "lunar.surrogate#accuracy", "gives": ["accel_error"],
        "guarantee": [{"terms": {"accel_error": 1}, "op": ">=", "value": 0},
                      {"terms": {"accel_error": 1}, "op": "<=", "value": 1}]},
       {"claim_id": "orbit.propagate#error_growth", "gives": ["position_error"],
        "rename": {"acc": "accel_error"},
        "guarantee": [{"terms": {"position_error": 1, "accel_error": -0.5},
                       "op": "<=", "value": 0.2}]}],
     "guarantee": [{"terms": {"position_error": 1}, "op": "<=", "value": 1}]}
    ```

2. **Bileşenin varsayımı, iddiasının hedef kapsamıdır.** Garanti yalnızca orada gösterilmiştir. Kapsamın her boyutu bütünün kapsamından ya da önceki bileşenlerin garantilerinden çıkmalıdır; birimler yazıldığı gibi karşılaştırılır. Sınanmış noktalar için değişkenin o noktalardan birine eşit olduğu gösterilmelidir. Hedef kapsamı olmayan bir iddia bileşimde kullanılamaz.

3. **Döngü yok.** Her büyüklük ya bütünün girdisidir ya da tek bir bileşenin çıktısıdır (`gives`) ve ancak verildikten sonra kullanılır. Yanlış yazılmış bir ad bu yüzden yeni bir büyüklük sayılmaz, belge reddedilir.

4. **Boş çıkarım kabul edilmez.** İzin verilen her girdi için garantiyi sağlayan bir çıktı bulunmalıdır. Kendi girdisini kısıtlayan ya da bazı girdilerde sağlanamayan bir garanti hükmü `vacuous` yapar ve o girdi gösterilir. Yöntemlerin nicel koşulları da birlikte sağlanabilmelidir.

5. **Kesin karar, görünür gerekçe.** Hesap rasyonel sayılarla yapılır; `0.1` yazıldığı gibi onda birdir. Çıkan her sınır, hangi garantilerin hangi katlarla toplandığını taşır: `position_error <= 0.7 = 0.5 × (accel_error <= 1) + 1 × (position_error - 0.5*accel_error <= 0.2)`. Çıkmayan bir sınır, bütün garantilerin tuttuğu ve sınırın bozulduğu bir noktayla döner. Çözücünün yanıtı verilmeden önce yerine konarak denetlenir.

6. **Hüküm.** `holds`, `open` (çıkarım doğru, bir bileşen iddiası `supported` değil), `not_shown` ya da `vacuous`. `holds` dışındaki hüküm `SE4021`dir: `development`'ta uyarı, `release`'te hata. `ykn verification compositions` çıkarımı yazar ve hepsi `holds` değilse 1 ile çıkar.

7. **İnsanın okuması gerekenler.** Eşitsizliğin iddianın söylediğini söyleyip söylemediğini YKN bilemez. Rapor her iddianın önermesini garantisinin yanına koyar, iddianın hiç sözünü etmediği kapsam boyutlarını (`silent_on`) ve yöntemlerin koşullarını listeler. Bileşenlerin arkasındaki istatistiksel kayıtların hepsinin birden doğru olma olasılığı için alt sınır, güvenilirlik düzeylerinin eksikleri toplanarak verilir. `nees` gibi bir testi geçmek böyle bir olasılık vermediği için toplama girmez ([ADR-0038](ADR-0038-confidence-level.md)).

## Reddedilen seçenekler

- **Bütünün iddiasını kendiliğinden `supported` yapmak:** eşitsizlikler insan yazımıdır ve incelenmemiştir. Bileşim kanıt eklemez, var olan iddialar arasındaki çıkarımı denetler.
- **z3 (`ykn[solver]`):** isteğe bağlı ektir; kurulu olmadığında yanıt `unknown` olurdu. Buradaki problemler küçüktür ve yanıtın yerine konarak denetlenmesi çözücüye güvenmeyi gereksiz kılar.
- **Garantiyi iddia şemasına eklemek:** `claim-1.0` şemasını ve bütün okurlarını değiştirirdi. Aynı iddia farklı bileşimlerde farklı eşitsizliklerle özetlenebilir.
- **Eksik varsayımı hesaplayıp eklemek (Pacti'nin yaptığı gibi):** bütünün hangi koşulda geçerli olduğuna yazar karar verir. YKN yazılan koşulun yetip yetmediğini söyler ve yetmediği noktayı gösterir.

## Kapsam dışı ve açık kalanlar (`pending`)

- Geri beslemeli bileşim: çıktısı kendi girdisini etkileyen parçalar için zaman içinde tümevarım gerekir.
- Doğrusal olmayan garanti. Lipschitz sabiti gibi bir doğrusal sınırla yazılır.
- Garantinin önermeyle eşleşmesi incelenmemiş bir insan beyanıdır; formel ispatlardaki gibi bir inceleme belgesi istenmez.
- Uncertis'in iki fonksiyonuyla denendi ve gerçek bir kapsam açığını buldu ([deneme](../adoption/uncertis_full_audit.md)). Bir projenin kendi yazdığı bileşim yoktur.

## Geri alma

`compositions` anahtarı kullanılmadığında davranış değişmez. Modüller `ykn.evidence.composition` ve `ykn.evidence.linear`; geri alındıklarında rapordan `compositions` bloğu ve `SE4021` kalkar.

## Sonuçlar

- Yeni bağımlılık ve kayıt şeması değişikliği yoktur. İddia satırlarına `proposition` eklendi. Politika tablosu 17 satırdır.
- Kayıt kapsamlarında aralık uçları tam sayıdır (kanonik JSON kayan nokta kabul etmez); küçük büyüklükler birim seçilerek yazılır.
- Kanıt: `tests/unit/test_linear.py`: 1500 rastgele sistemde her yanıt, testin kendi yazdığı toplamla denetlendi; bozulan bir çözücünün yanıtı reddedildi. `tests/unit/test_composition.py`: hata zincirinin kapalı biçimdeki sınırıyla 60 rastgele zincirde birebir eşleşme, her reddin gerekçesi. `tests/integration/test_composition_command.py`: denetim ve komut uçtan uca.
