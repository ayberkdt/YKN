# ADR-0008: Notlar dosyadır, dizin türevdir

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-11 · Karar sahibi: depo sahibi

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

Eşzamanlı yazma Git'in birleştirme kurallarına kalır; tek kullanıcı için sorun değildir. Çok büyük not sayılarında dizin kurma süresi ölçülmelidir. Her sürüm ayrı ve değişmez bir kayıttır; eski sürümler silinmez, dosya sayısı sürüm sayısıyla büyür. Yeni sürüm açmak insana kalır: var olan bir sürümün ifadesi yerinde değiştirilirse bayatlama görülmez. Bunu azaltmak için `check`, işlenmiş bir sürüm dosyasının Git farkında değiştiğini bulup reddetmelidir; bu denetim henüz yazılmamıştır.

## Kabul testi

Dizin silinip yeniden kurulduğunda bütün sorgular aynı yanıtı verir. Bir not dosyası elle bozulduğunda `check` kusuru dosya adıyla bildirir.

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Uygulamadaki karşılığı: notlar Git'teki dosyalardır; `src/ykn/memory/index.py` SQLite dizinini bu dosyalardan yeniden kurar. Rust çalışma alanının ayrı depolama kararı [ADR-0010](ADR-0010-native-workspace.md) içindedir; bu kabul onu değiştirmez.
