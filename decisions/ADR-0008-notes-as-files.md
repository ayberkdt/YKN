# ADR-0008: Notlar dosyadır, dizin türevdir

Durum: Önerildi · Tarih: 2026-12-11 · Karar sahibi: depo sahibi

## Bağlam

Özgün bellek paketi yetkili kaydı SQLite'ta tutuyor, olay günlüğü, sürüm tabloları ve içerik adresli dosya deposu öngörüyordu. Kullanıcı 20–50 kayıtla başlayacak. Paketin referans kodunda her kayıt ayrı işlemle yazıldığında 10.000 kayıt bu makinede 471 saniye sürdü; arama ise hedefin çok altındaydı ([ölçüm](../memory/04_deferred.md)).

## Seçenekler

1. Yetkili kayıt SQLite; notlar veritabanı satırıdır. Sürüm, olay günlüğü ve dışa aktarma elle yazılır.
2. Yetkili kayıt Git'teki düz metin dosyaları; SQLite yalnızca yeniden kurulabilen arama ve dayanak dizinidir.
3. Hazır bir not ya da çizge aracı kullanmak.

## Öneri

İkinci seçenek.

- Sürüm geçmişi, fark, geri alma, dallanma ve yedek Git'ten gelir; yeniden yazılmaz.
- Not, hiçbir araç olmadan okunur ve düzenlenir. Dışa aktarma dosya kopyalamaktır; sağlayıcıya bağımlılık yoktur.
- İnceleme, kod incelemesiyle aynı yoldan yapılır: önerilen not bir fark olarak görülür.
- Dizin bozulursa silinir ve yeniden kurulur; veri kaybı olmaz.
- Lean'deki kaynak dosya ve derleme çıktısı ayrımıyla aynı biçimdedir.

Üçüncü seçenek değerlendirilmemiştir: hangi hazır aracın sürüm sabitlemeli dayanak ve türetilmiş durum kurallarını karşıladığı araştırılmadı. [M0 ölçümü](../memory/02_capture.md) sırasında en az bir hazır araçla karşılaştırma yapılması önerilir.

## Sonuçlar

Eşzamanlı yazma Git'in birleştirme kurallarına kalır; tek kullanıcı için sorun değildir. Çok büyük not sayılarında dizin kurma süresi ölçülmelidir. Notun anlamı değiştiğinde `rev` alanını artırmak insana kalır; unutulursa bayatlama görülmez. Bunu azaltmak için `check`, ifadesi değişmiş ama `rev` değeri aynı kalmış notu Git farkından bulup uyarmalıdır; bu denetim henüz yazılmamıştır.

## Kabul testi

Dizin silinip yeniden kurulduğunda bütün sorgular aynı yanıtı verir. Bir not dosyası elle bozulduğunda `check` kusuru dosya adıyla bildirir.
