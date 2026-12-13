# ADR-0009: Önce Python; yerel dil yalnızca ölçülen darboğaz için

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-11 · Karar sahibi: depo sahibi

## Bağlam

Özgün bellek paketi iki şeyi birlikte söylüyordu: "temel karar yerel dil öncelikli, Rust çekirdek" ve "ölçmeden taşıma". Yol haritası ilk üç fazın "Python ile ya da Rust içinde" yapılabileceğini yazıyordu; bir uygulayıcı ikisini de seçebilirdi.

## Bulgular

Paketin kendi referans koduyla bu makinede yapılan ölçümde 10.000 kayıtta kimlikle arama yüzde 95'lik dilimde 1,3 ms sürdü; paketin hedefi 20 ms'ydi. Yavaş olan yazmaydı ve nedeni dil değil, her kaydın ayrı işlemle diske yazılmasıydı. Ölçümün sınırları [ertelenenler](../memory/04_deferred.md) belgesindedir.

Paketin Rust kapısı "üç sıcak iş yükünde ölçüm" istiyordu. 20–50 notluk gerçek bellek sıcak iş yükü üretmez; kapı ya hiç açılmaz ya da paketin fayda kanıtı saymadığı sentetik yükle açılır.

## Seçenekler

1. Baştan Rust çekirdek ve Python bağlayıcı.
2. Python ve SQLite; yerel dil, gerçek notlarla ölçülen ve Python'da giderilemeyen bir darboğaz için, yalnızca o yol için.
3. Yerel dili kalıcı olarak dışlamak.

## Öneri

İkinci seçenek. [ADR-0005](ADR-0005-python-support.md) içindeki Python matrisi bellek katmanı için de geçerlidir.

Bir yol yerel dile taşınmadan önce dört şey yazılır: gerçek notlarla ölçülen süre ve hedef, darboğazın Python döngüsünde olduğunu gösteren profil, denenmiş Python çözümü (toplu işlem, dizin, algoritma) ve Python uygulamasının başvuru olarak kalacağı fark testi.

## Sonuçlar

Derleme zinciri, çok platformlu tekerlek ve bağlayıcı bakımı yükü gelmez. Çok büyük belleklerde bazı sorgular yavaş kalabilir; o gün ölçümle yeniden açılır.

## Kabul testi

Yerel dil eklenmesini öneren her değişiklik yukarıdaki dört kaydı taşır; taşımıyorsa reddedilir.

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Rust çalışma alanının bu karar karşısındaki yeri [ADR-0010](ADR-0010-native-workspace.md) içindedir; bu kabul ADR-0010'u değiştirmez.
