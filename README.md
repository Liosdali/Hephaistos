# Hephaistos

ELEGOO reçine yazıcıları (öncelikle **Saturn 3 Ultra**) için baskı hazırlama ve dilimleme uygulaması.
Modeli açar, onarır, yönlendirir, boşaltır, destekler ve **doğrudan yazıcı dosyası (.goo)** üretir —
ayrı bir dilimleyiciye gerek yoktur. Arayüz VOXELDANCE Tango düzenini izler; dil Türkçedir.

> **Durum:** Saturn 3 Ultra çıktısı, Tango ile dilimlenmiş referans baskılarla karşılaştırılarak doğrulandı
> (katman sayısı, görüntü %99.9, süre ±1.5 s). Uygulama henüz **gerçek bir baskıyla denenmedi** —
> ilk baskıdan önce [kullanım kılavuzundaki](docs/KULLANIM.md) "İlk baskı kontrol listesi"ni uygulayın.

---

## Hızlı başlangıç

### Hazır paket (önerilen)

```
dist\Hephaistos\Hephaistos.exe
```

`dist\Hephaistos` klasörünün tamamı (~780 MB) taşınabilir; istediğiniz yere kopyalayıp çalıştırabilirsiniz.
Python kurulumu gerekmez. Kurulumu doğrulamak için:

```
dist\Hephaistos\Hephaistos.exe --selftest      →  "selftest OK"
```

### Kaynaktan çalıştırma

Python 3.12 gerekir.

```
py -3.12 -m venv .venv
.venv\Scripts\pip install -e .[dev]
Hephaistos.bat                                  (veya: .venv\Scripts\python -m hephaistos.app)
```

---

## Özellikler

| Alan | Neler var |
|---|---|
| **Dosyalar** | STL, OBJ, 3MF, PLY açma · Hephaistos projesi (.hep) · **Tango projesi (.vxp)** plakaları ve destekleriyle · parça dışa aktarma |
| **Hazırlık** | otomatik onarım ve mesh azaltma · taşı/döndür/ölçekle · otomatik yönlendirme · plakaya dizme (çoklu plaka) · ölçüm |
| **Modelleme** | boşaltma (gyroid / bal peteği dolgu) · drenaj delikleri · reçine tuzağı/vantuz denetimi · etiket (kabartma/oyma) · Boolean |
| **Destek** | çubuk ve ağaç destek · taban · elle nokta ekleme/silme · çıkıntı renklendirme · desteksiz kalan bölge raporu |
| **Dilimleme** | çok çekirdekli dilimleyici · katman önizleme · ada ve ani alan uyarıları · kenar yumuşatma (2×/4×) · fil ayağı telafisi |
| **Çıktı** | `.goo` (yazıcı ekranı için 3B önizleme resmiyle) · tüm plakaları tek seferde dışa aktarma · PNG katmanları (.zip) |
| **Profiller** | 6 yazıcı, 6 reçine · kullanıcı profilleri · kalibrasyon parçası · reçine maliyeti |
| **Kullanım** | sınırsız geri al / geçmiş paneli · otomatik kayıt ve çökme kurtarma · son projeler · klavye kısayolları |

### Yazıcı ve reçine profilleri

| Yazıcı | Durum |
|---|---|
| Saturn 3 Ultra | ✅ Tango baskılarıyla doğrulandı |
| Mars 5, Mars 5 Ultra, Saturn 4, Saturn 4 Ultra, Saturn 4 Ultra 16K | ⚠️ Üretici ölçüleriyle eklendi, doğrulanmadı |

Reçineler: **Normal** (kanıtlanmış ayar) · ABS-like · Suyla yıkanabilir · 8K · Bitki bazlı · Tough.
Normal dışındakiler başlangıç değeridir; kalibrasyon parçasıyla ayarlayın.

---

## Komut satırı

```
hephaistos slice model.stl -o cikti.goo [--supports] [--tree] [--repair] [--printer saturn3ultra] [--resin normal]
hephaistos slice proje.hep -o cikti.goo --all      # her dolu plaka ayrı dosya
hephaistos slice tango.vxp -o cikti.goo --plate 2
hephaistos info cikti.goo
hephaistos printers | resins
hephaistos calibration -o kalibrasyon.stl
```

Çıktı uzantısı biçimi belirler: `.goo`, `.zip` (PNG katmanları), `.stl` / `.3mf` / `.obj` (destekli model).

---

## Veri konumları

| Ne | Nerede |
|---|---|
| Ayarlar, kullanıcı profilleri, otomatik kayıt | `%LOCALAPPDATA%\Hephaistos` (`HEPHAISTOS_DATA` ile değiştirilebilir) |
| Dahili yazıcı / reçine profilleri | `hephaistos/profiles/` |

---

## Geliştirme

```
.venv\Scripts\python -m pytest                 # tüm testler
.venv\Scripts\python -m pytest -m "not slow"   # büyük referans dosyaları olmadan
.venv\Scripts\python tools\build_exe.py        # exe paketini yeniden üret → dist\Hephaistos
.venv\Scripts\python tools\smoke_all.py        # tüm Tango projeleriyle uçtan uca deneme (çok bellek ister)
```

### Proje yapısı

```
hephaistos/
  core/            mesh işlemleri, sahne, geri-al komutları, profiller
    formats/       .goo okuma/yazma, .vxp (Tango) okuma
    slicing/       dilimleyici, rasterleştirme, .goo dışa aktarma
    supports/      destek noktaları ve destek üretimi
  app/             PySide6 arayüzü (ana pencere, 3B görünüm, araç panelleri, dilimleme görünümü)
  profiles/        yazıcı ve reçine JSON profilleri
  cli.py           komut satırı
tests/             pytest testleri
tools/             paketleme ve deneme betikleri
docs/              kılavuz, tasarım, plan, ilerleme ve geliştirme günlüğü
```

### Belgeler

- [Kullanım kılavuzu](docs/KULLANIM.md) — uygulamadaki **?** düğmesi de bunu açar
- [Tasarım](docs/03-tasarim.md) · [Uygulama planı](docs/02-uygulama-plani.md) · [Pazar araştırması](docs/01-pazar-arastirmasi-ve-ozellikler.md)
- [İlerleme](docs/PROGRESS.md) · [Geliştirme günlüğü](docs/DEVLOG.md)

> `3D print/` klasöründeki .vxp ve .goo dosyaları testlerde **salt okunur referans** olarak kullanılır; değiştirmeyin.

Kişisel kullanım içindir.
