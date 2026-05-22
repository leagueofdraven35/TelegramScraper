# ⚡ TG Member Scraper & Adder

Telegram gruplarından gelişmiş yöntemlerle üye çekmek (scrape) ve çekilen üyeleri otomatik olarak başka bir hedef gruba eklemek (add) için tasarlanmış, **CustomTkinter** tabanlı, modern ve kullanıcı dostu arayüze sahip profesyonel bir masaüstü uygulamasıdır.

---

## ✨ Özellikler

### 👥 Üye Çekme (Scraper) Seçenekleri
* **Grup Üye Listesinden Çekme:** Hedef gruptaki tüm üyeleri tek tıklamayla veritabanına kaydeder.
* **Mesaj Geçmişi Taraması (Gizli Gruplar):** Üye listesi gizlenmiş gruplarda, son atılan mesajları geriye dönük tarayarak aktif üyeleri tespit eder.
* **Gerçek Zamanlı İzleme (Realtime Monitor):** Belirlenen gruplara yeni mesaj yazan kullanıcıları anında algılar ve canlı olarak veritabanına kaydeder.
* **Zamanlayıcı (Scheduler):** Belirli saat aralıklarında otomatik taramayı otomatik olarak tekrarlar.

### ➕ Üye Ekleme (Adder) & Limit Aşıcı Sistemler
* **Çoklu Hesap Desteği (Multi-Account):** Ekleme işlemini hızlandırmak ve limitleri aşmak için birden fazla Telegram hesabını aynı anda paralel olarak çalıştırır.
* **Güvenli Rehber Yöntemi (Contacts Bypass):** Kullanıcıları geçici olarak rehbere ekleyip gruba davet ettikten sonra rehberden siler. Bu yöntem, Telegram spam algoritmalarını büyük oranda atlatır.
* **Akıllı Bekleme Süreleri (Cooldowns):** Hesapların spam engeli (FloodWait) yememesi için her ekleme arasında rastgele gecikmeler tanımlar ve her 7 başarılı eklemede bir 3-5 dakikalık toplu dinlenme molaları verir.
* **Günlük Ekleme Sınırı (Daily Cap):** Her bir hesap için günlük maksimum işlem limiti belirlenmesini sağlar (örn: hesap başına günlük 20 üye).

### 📊 Veri Yönetimi & Gelişmiş Filtreleme
* **Detaylı Arama & Filtreleme:** Kaynak grup, tarama türü ve sadece kullanıcı adı (username) olanlar gibi detaylı arama kriterleri sunar.
* **CSV Dışa Aktarım:** Çekilen üye listelerini tek tıklamayla CSV formatında kaydedebilirsiniz.
* **Canlı Loglama:** Programın arka planda yaptığı tüm istekleri, gecikmeleri ve durum güncellemelerini detaylı bir terminal ekranından anlık izleyebilirsiniz.

---

## 🛠️ Kurulum ve Gereksinimler

1. **Python Kurulumu:** Bilgisayarınızda Python 3.8 veya üzeri bir sürümün kurulu olduğundan emin olun.
2. **Kütüphanelerin Yüklenmesi:** Terminal veya komut istemcisini (cmd) açıp aşağıdaki komutu çalıştırarak gerekli kütüphaneleri yükleyin:
   ```bash
   pip install telethon customtkinter
   ```

---

## 🔑 Telegram API Bilgilerini Alma

Programın Telegram sunucularına bağlanabilmesi için resmi Telegram API bilgilerine ihtiyacınız vardır:

1. [https://my.telegram.org](https://my.telegram.org) adresine gidin.
2. Telefon numaranızla giriş yapın (Telegram uygulamasına gelen kodu girin).
3. **API development tools** bölümüne tıklayın.
4. Yeni bir uygulama oluşturun (başlık ve kısa ismi dilediğiniz gibi doldurabilirsiniz).
5. Oluşturduktan sonra size verilen `api_id` ve `api_hash` değerlerini kopyalayın.

---

## 🚀 Programın Kullanımı

### 1. Programı Başlatma
Proje dizininde terminali açın ve uygulamayı çalıştırın:
```bash
python main.py
```

### 2. Hesap Girişi Yapma
* Sağ menüdeki **Telegram Girişi** panelinden `API ID` ve `API Hash` bilgilerinizi girin.
* Telefon numaranızı `+905xxxxxxxxx` formatında yazıp **Bağlan & Kod Gönder** butonuna basın.
* Telefonunuza veya Telegram uygulamanıza gelen kodu **Doğrulama Kodu** alanına yazıp (varsa İki Aşamalı Doğrulama şifrenizi girerek) **Giriş Yap** butonuna tıklayın.
* Dilerseniz birden fazla hesap girerek bunları sisteme kaydedebilir, ekleme ekranında hepsini birden seçebilirsiniz.

### 3. Grupları Yükleme ve Üye Çekme
* Başarıyla giriş yaptıktan sonra **Grupları Yükle** butonuna basarak katılmış olduğunuz grupları sol taraftaki listeye getirin.
* Üyelerini çekmek istediğiniz grupları yanındaki kutucukları işaretleyerek seçin.
* **Şimdi Tara** butonuna basarak tarama işlemini başlatın. İlerleme durumunu canlı olarak grafik çubuklarından ve **Log** sekmesinden takip edebilirsiniz.

### 4. Gelişmiş Üye Ekleme
* **Üye Ekle** sekmesine gidin.
* **Hedef Grup Seçimi** kısmından üyelerin ekleneceği kendi grubunuzu seçin.
* **Kaynak Seçimi** üzerinden üyelerin nereden çekileceğini belirleyin:
  * *Üyeler Sekmesinden Seçilenler:* Tablodan manuel işaretlediğiniz spesifik kişiler.
  * *Belirli Gruptan Çekilenlerin Tümü:* Sistemde kayıtlı olan bir grubun tüm üyeleri.
  * *CSV Dosyasından Seç:* Daha önce dışa aktardığınız bir yedek dosyasından yükleme.
* İşlemde kullanılacak hesapları işaretleyin (paralel ekleme için birden çok hesap seçebilirsiniz).
* Güvenliğiniz için **Rehbere Ekle-Sil Yöntemi**'ni aktif tutmanız önerilir.
* **Ekleme İşlemini Başlat** butonuna basarak süreci başlatın.

---

## ⚠️ Önemli Güvenlik Tavsiyeleri & Limitler

Telegram'ın spam koruma algoritmaları oldukça katıdır. Hesaplarınızın kısıtlanmaması veya banlanmaması için aşağıdaki kurallara dikkat etmeniz şiddetle tavsiye edilir:

* **Yeni Hesaplar:** Yeni açılmış Telegram hesaplarını ilk günlerde ekleme işlemlerinde kullanmayın. Isınmış, eski hesaplar her zaman daha yüksek limitlere sahiptir.
* **Gecikme Süresi (Delay):** Ekleme gecikmesini minimum **60 saniye** (tercihen 90-120 saniye) olarak ayarlayın. Çok hızlı yapılan eklemeler hesapların geçici kısıtlama almasına yol açar.
* **Günlük Sınır (Daily Cap):** Hesap başına günlük ekleme sınırını **20-25 kişi** olarak sınırlandırın. Tek bir hesaptan tek seferde yüzlerce kişi eklemeye çalışmak hesabı doğrudan askıya alabilir.
* **Bypass Yöntemi:** Rehbere ekleme-silme yöntemini her zaman aktif tutun. Bu yöntem doğrudan kullanıcı adına istek atmak yerine doğal bir etkileşim gibi göründüğünden oldukça güvenlidir.
