import asyncio
import threading
from telethon import TelegramClient, events
from telethon.errors import (
    FloodWaitError,
    ChatAdminRequiredError,
    ChannelPrivateError,
    UserDeactivatedBanError,
    AuthKeyUnregisteredError,
    SessionRevokedError,
)
from database import (
    upsert_member, add_log,
    add_added_member, get_added_member_ids
)
import time

_REQ_DELAY = 0.4
_BATCH_PAUSE = 1.5
_BATCH_SIZE = 200


async def _safe_sleep(scraper, seconds, reason=""):
    if reason:
        scraper._log(f"⏳ Rate-limit bekleniyor: {seconds}s ({reason})")
    await asyncio.sleep(seconds)


def _get_client_params(phone):
    import random
    if phone:
        clean_phone = "".join(c for c in str(phone) if c.isdigit())
        try:
            seed_val = int(clean_phone)
        except ValueError:
            seed_val = hash(str(phone))
        r = random.Random(seed_val)
    else:
        r = random.Random()

    devices = [
        ("Samsung SM-S918B", "Android 13", "Telegram 10.3.2"),
        ("Samsung SM-G998B", "Android 13", "Telegram 10.3.0"),
        ("Xiaomi M2102J20SG", "Android 12", "Telegram 10.2.9"),
        ("Redmi Note 12 Pro", "Android 13", "Telegram 10.3.2"),
        ("Xiaomi 13 Pro", "Android 13", "Telegram 10.3.1"),
        ("Google Pixel 7 Pro", "Android 13", "Telegram 10.3.2"),
        ("POCO F5", "Android 13", "Telegram 10.3.0"),
        ("OnePlus 11", "Android 13", "Telegram 10.3.2")
    ]
    device, os_ver, app_ver = r.choice(devices)
    return {
        "device_model": device,
        "system_version": os_ver,
        "app_version": app_ver,
        "lang_code": "tr",
        "system_lang_code": "tr-TR"
    }


class TelegramScraper:
    def __init__(self, api_id, api_hash, session_name="tgscraper"):
        self.api_id = api_id
        self.api_hash = api_hash
        self.session_name = session_name
        self.client = None
        self.loop = None
        self.thread = None
        self.is_running = False
        self.scheduler_active = False
        self.scheduler_thread = None
        self.monitored_groups = []
        self.schedule_interval_hours = 1
        self.on_log = None
        self.on_progress = None
        self.on_status = None
        self.on_session_status = None
        self.is_adding_members = False
        self.restricted_phones = set()

    async def _warm_up_client(self, client, phone, target_id=None):
        import random
        self._log(f"⚙️ [{phone}] Hesap ısındırma ve simülasyon başlatılıyor...")
        try:
            # 1. Profil bilgisi çekme simülasyonu
            me = await client.get_me()
            name = f"{me.first_name or ''} {me.last_name or ''}".strip()
            self._log(f"👤 [{phone}] Hesap sahibi: {name}")
            
            # 2. Sohbet listesi çekme simülasyonu (Hafif ve güvenli)
            self._log(f"💬 [{phone}] Sohbet listesi yükleniyor...")
            try:
                dialogs = await client.get_dialogs(limit=3)
                self._log(f"✅ [{phone}] {len(dialogs)} sohbet başarıyla yüklendi.")
            except Exception as d_err:
                self._log(f"⚠️ [{phone}] Sohbet listesi yüklenirken hata (atlanıyor): {d_err}")
            
            # 3. Kısa açılış beklemesi
            delay = random.uniform(2.0, 4.0)
            self._log(f"⏳ [{phone}] Uygulama açılış simülasyonu: {delay:.1f}s bekleniyor...")
            await asyncio.sleep(delay)
            
            # 4. Hedef grup içeriğini okuma simülasyonu
            if target_id:
                self._log(f"🔍 [{phone}] Hedef gruptaki son mesajlar okunuyor...")
                try:
                    entity = await client.get_entity(target_id)
                    messages = await client.get_messages(entity, limit=2)
                    self._log(f"👁️ [{phone}] Hedef gruptan {len(messages)} mesaj okundu.")
                    
                    # Okuma sonrası bekleme
                    read_delay = random.uniform(1.5, 3.5)
                    await asyncio.sleep(read_delay)
                except Exception as ge_err:
                    self._log(f"⚠️ [{phone}] Hedef grup okuma simülasyonu başarısız: {ge_err}")
                    
            self._log(f"✨ [{phone}] Hesap başarıyla ısındırıldı ve hazır duruma getirildi.")
        except Exception as e:
            self._log(f"⚠️ [{phone}] Isındırma işlemi sırasında beklenmeyen durum: {e}")

    def _log(self, msg):
        if self.on_log:
            self.on_log(msg)

    def _run_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def start_thread(self):
        if self.thread and self.thread.is_alive():
            return
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def run_coroutine(self, coro):
        if self.loop is None or not self.thread or not self.thread.is_alive():
            self.start_thread()
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def _get_session_path(self):
        import os
        return os.path.join(os.path.dirname(__file__), self.session_name)

    async def _connect(self, api_id, api_hash):
        self._log("[1/3] Session dosyası hazırlanıyor...")
        session_path = self._get_session_path()
        self._log(f"[2/3] TelegramClient oluşturuluyor (API ID: {api_id})")
        params = _get_client_params(self.session_name)
        self.client = TelegramClient(session_path, api_id, api_hash, **params)
        self._log("[3/3] Telegram sunucusuna bağlanılıyor...")
        try:
            await asyncio.wait_for(self.client.connect(), timeout=30)
        except asyncio.TimeoutError:
            raise Exception("Bağlantı zaman aşımına uğradı (30s). İnternet bağlantınızı kontrol edin.")
        self._log("✅ Sunucuya bağlandı, oturum kontrol ediliyor...")
        authorized = await self.client.is_user_authorized()
        self._log(f"Oturum durumu: {'Zaten giriş yapılmış' if authorized else 'Giriş gerekli'}")
        return authorized

    def connect(self, api_id, api_hash, session_name, callback):
        self.api_id = api_id
        self.api_hash = api_hash
        self.session_name = session_name
        self.start_thread()
        fut = self.run_coroutine(self._connect(api_id, api_hash))
        def done(f):
            try:
                result = f.result()
                callback(True, result, None)
            except Exception as e:
                callback(False, False, str(e))
        fut.add_done_callback(done)

    async def _auto_login(self, api_id, api_hash):
        self._log("💾 Kayıtlı oturum kontrol ediliyor...")
        session_path = self._get_session_path()
        import os
        session_file = session_path + ".session"
        if not os.path.exists(session_file):
            self._log("ℹ️ Kayıtlı oturum bulunamadı.")
            return False, "no_session"
        params = _get_client_params(self.session_name)
        self.client = TelegramClient(session_path, api_id, api_hash, **params)
        try:
            await asyncio.wait_for(self.client.connect(), timeout=30)
        except asyncio.TimeoutError:
            raise Exception("Bağlantı zaman aşımına uğradı.")
        authorized = await self.client.is_user_authorized()
        if not authorized:
            self._log("ℹ️ Oturum süresi dolmuş, tekrar giriş gerekli.")
            return False, "session_expired"
        me = await self.client.get_me()
        name = f"{me.first_name or ''} {me.last_name or ''}".strip() or me.username or str(me.id)
        self._log(f"✅ Otomatik giriş başarılı: {name}")
        return True, me

    def auto_login(self, api_id, api_hash, session_name, callback):
        self.api_id = api_id
        self.api_hash = api_hash
        self.session_name = session_name
        self.start_thread()
        fut = self.run_coroutine(self._auto_login(api_id, api_hash))
        def done(f):
            try:
                ok, result = f.result()
                callback(ok, result)
            except Exception as e:
                callback(False, str(e))
        fut.add_done_callback(done)

    async def _send_code(self, phone):
        self._log(f"Doğrulama kodu gönderiliyor: {phone}")
        try:
            result = await asyncio.wait_for(
                self.client.send_code_request(phone), timeout=30
            )
        except asyncio.TimeoutError:
            raise Exception("Kod gönderme zaman aşımına uğradı. Telefon numaranızı kontrol edin.")
        self._log("✅ Kod başarıyla gönderildi!")
        return result.phone_code_hash

    def send_code(self, phone, callback):
        fut = self.run_coroutine(self._send_code(phone))
        def done(f):
            try:
                callback(True, f.result())
            except Exception as e:
                callback(False, str(e))
        fut.add_done_callback(done)

    async def _sign_in(self, phone, code, phone_code_hash, password=None):
        try:
            await self.client.sign_in(phone, code, phone_code_hash=phone_code_hash)
        except Exception as e:
            if "two" in str(e).lower() or "2fa" in str(e).lower() or "password" in str(e).lower():
                if password:
                    await self.client.sign_in(password=password)
                else:
                    raise Exception("2FA_REQUIRED")
            else:
                raise e
        return await self.client.get_me()

    def sign_in(self, phone, code, phone_code_hash, password, callback):
        fut = self.run_coroutine(self._sign_in(phone, code, phone_code_hash, password))
        def done(f):
            try:
                me = f.result()
                callback(True, me)
            except Exception as e:
                callback(False, str(e))
        fut.add_done_callback(done)

    async def _logout(self):
        import os
        self._log("🚪 Oturumdan çıkılıyor...")
        if self.client:
            try:
                await self.client.log_out()
            except Exception:
                pass
            try:
                await self.client.disconnect()
            except Exception:
                pass
        session_path = self._get_session_path() + ".session"
        if os.path.exists(session_path):
            os.remove(session_path)
            self._log("🗑️ Session dosyası silindi.")
        self._log("✅ Çıkış yapıldı.")

    def logout(self, callback=None):
        self.stop_scheduler()
        fut = self.run_coroutine(self._logout())
        def done(f):
            try:
                f.result()
                if callback:
                    callback(True, None)
            except Exception as e:
                if callback:
                    callback(False, str(e))
        fut.add_done_callback(done)

    async def _get_dialogs(self):
        dialogs = []
        async for dialog in self.client.iter_dialogs():
            if dialog.is_group or dialog.is_channel:
                dialogs.append({
                    "id": dialog.id,
                    "name": dialog.name,
                    "entity": dialog.entity,
                    "is_channel": dialog.is_channel,
                    "is_group": dialog.is_group,
                })
        return dialogs

    def get_dialogs(self, callback):
        fut = self.run_coroutine(self._get_dialogs())
        def done(f):
            try:
                callback(True, f.result())
            except Exception as e:
                callback(False, str(e))
        fut.add_done_callback(done)

    async def _scrape_group_members(self, entity, group_name):
        total_saved = 0

        try:
            self._log(f"[{group_name}] 👥 Üye listesi çekiliyor...")
            all_participants = await self.client.get_participants(entity, aggressive=True)
            total = len(all_participants)
            self._log(f"[{group_name}] Üye listesi: {total} üye")
            count = 0
            for i, user in enumerate(all_participants):
                if getattr(user, 'bot', False):
                    continue
                upsert_member(
                    user_id=user.id,
                    username=user.username,
                    first_name=user.first_name,
                    last_name=user.last_name,
                    phone=user.phone,
                    source_group=group_name,
                    source_type="member_list"
                )
                count += 1
                if self.on_progress and i % 10 == 0:
                    self.on_progress(group_name, i + 1, total)
                await asyncio.sleep(_REQ_DELAY * 0.1)
            add_log(group_name, count, total, "member_list")
            self._log(f"[{group_name}] ✅ {count} üye kaydedildi (üye listesi)")
            total_saved += count
        except (ChatAdminRequiredError, ChannelPrivateError):
            self._log(f"[{group_name}] ⚠️ Üye listesi gizli — yalnızca mesaj taraması yapılacak")
        except FloodWaitError as e:
            await _safe_sleep(self, e.seconds + 5, "üye listesi")
        except Exception as e:
            self._log(f"[{group_name}] ⚠️ Üye listesi alınamadı: {e}")

        msg_count = await self._scrape_from_messages(entity, group_name)
        total_saved += msg_count

        self._log(f"[{group_name}] 🏁 Toplam bu turda {total_saved} kayıt işlendi")
        return total_saved

    async def _scrape_from_messages(self, entity, group_name, limit=None):
        count = 0
        seen_in_this_run = set()
        total_fetched = 0

        self._log(f"[{group_name}] 💬 Mesajlar taranıyor {'(tümü)' if not limit else f'(son {limit})'}...")

        try:
            kwargs = {}
            if limit:
                kwargs["limit"] = limit

            async for message in self.client.iter_messages(entity, **kwargs):
                total_fetched += 1
                sender = message.sender
                if sender is None:
                    continue
                if getattr(sender, 'bot', False):
                    continue
                uid = sender.id
                if uid in seen_in_this_run:
                    continue
                seen_in_this_run.add(uid)

                upsert_member(
                    user_id=uid,
                    username=getattr(sender, 'username', None),
                    first_name=getattr(sender, 'first_name', None),
                    last_name=getattr(sender, 'last_name', None),
                    phone=getattr(sender, 'phone', None),
                    source_group=group_name,
                    source_type="message_scan"
                )
                count += 1

                if self.on_progress and total_fetched % 100 == 0:
                    self.on_progress(group_name, total_fetched, limit or total_fetched)

                if total_fetched % 500 == 0:
                    self._log(f"[{group_name}] 💬 {total_fetched} mesaj tarandı, {count} yeni kullanıcı bulundu...")

                if total_fetched % _BATCH_SIZE == 0:
                    await asyncio.sleep(_BATCH_PAUSE)
                else:
                    await asyncio.sleep(_REQ_DELAY * 0.02)

        except FloodWaitError as e:
            wait = e.seconds + 5
            await _safe_sleep(self, wait, "mesaj tarama")
        except (ChannelPrivateError, ChatAdminRequiredError) as e:
            self._log(f"[{group_name}] ⚠️ Mesaj erişimi yok: {e}")
        except Exception as e:
            self._log(f"[{group_name}] ❌ Mesaj tarama hatası: {e}")

        add_log(group_name, count, total_fetched, "message_scan")
        self._log(
            f"[{group_name}] ✅ {count} benzersiz kullanıcı mesajlardan kaydedildi "
            f"({total_fetched} mesaj tarandı)"
        )
        return count

    async def _run_scrape_all(self, groups):
        self._log("=" * 50)
        self._log(f"🚀 Scrape başladı - {len(groups)} grup")
        self._log("=" * 50)
        for g in groups:
            try:
                entity = g["entity"]
                name = g["name"]
                self._log(f"\n📋 İşleniyor: {name}")
                await self._scrape_group_members(entity, name)
                await asyncio.sleep(3)
            except FloodWaitError as e:
                wait = e.seconds + 5
                await _safe_sleep(self, wait, f"grup arası [{g['name']}]")
            except Exception as e:
                self._log(f"❌ Grup hatası [{g['name']}]: {e}")
        self._log("\n✅ Tüm gruplar tamamlandı!")
        if self.on_status:
            self.on_status("idle")

    def scrape_now(self, groups):
        if self.on_status:
            self.on_status("scraping")
        self.run_coroutine(self._run_scrape_all(groups))

    def start_scheduler(self, groups, interval_hours):
        self.monitored_groups = groups
        self.schedule_interval_hours = interval_hours
        self.scheduler_active = True

        def scheduler_loop():
            self._log(f"⏰ Zamanlayıcı aktif: her {interval_hours} saatte bir çalışacak")
            while self.scheduler_active:
                self.scrape_now(list(self.monitored_groups))
                wait_seconds = int(interval_hours * 3600)
                elapsed = 0
                while elapsed < wait_seconds and self.scheduler_active:
                    time.sleep(1)
                    elapsed += 1

        self.scheduler_thread = threading.Thread(target=scheduler_loop, daemon=True)
        self.scheduler_thread.start()

    def stop_scheduler(self):
        self.scheduler_active = False
        self._log("⏹ Zamanlayıcı durduruldu")

    async def _start_message_monitor(self, groups):
        group_entities = {g["id"]: g["name"] for g in groups}

        @self.client.on(events.NewMessage)
        async def handler(event):
            chat_id = event.chat_id
            if chat_id not in group_entities:
                return
            group_name = group_entities[chat_id]
            sender = await event.get_sender()
            if sender is None:
                return
            if hasattr(sender, 'bot') and sender.bot:
                return
            upsert_member(
                user_id=sender.id,
                username=getattr(sender, 'username', None),
                first_name=getattr(sender, 'first_name', None),
                last_name=getattr(sender, 'last_name', None),
                phone=getattr(sender, 'phone', None),
                source_group=group_name,
                source_type="realtime"
            )
        self._log("👁️ Gerçek zamanlı izleme aktif")
        await self.client.run_until_disconnected()

    def start_realtime_monitor(self, groups):
        self.run_coroutine(self._start_message_monitor(groups))

    async def _disconnect(self):
        if self.client:
            await self.client.disconnect()

    def disconnect(self):
        self.stop_scheduler()
        self.run_coroutine(self._disconnect())

    def add_members_to_group(self, target_entity, target_id, target_name, users, delay_seconds=60, selected_phones=None, use_contacts_bypass=False, daily_cap=20):
        if self.on_status:
            self.on_status("adding_members")
        self.is_adding_members = True
        
        fut = self.run_coroutine(self._add_members_to_group(target_entity, target_id, target_name, users, delay_seconds, selected_phones, use_contacts_bypass, daily_cap))
        def done(f):
            self.is_adding_members = False
            if self.on_status:
                self.on_status("idle")
            try:
                f.result()
            except Exception as e:
                self._log(f"❌ Üye ekleme işlemi hatayla sonlandı: {e}")
        fut.add_done_callback(done)

    def stop_adding_members(self):
        self.is_adding_members = False
        self._log("⏹ Üye ekleme durduruldu.")

    async def _add_members_to_group(self, target_entity, target_id, target_name, users, delay_seconds, selected_phones, use_contacts_bypass, daily_cap):
        from telethon import TelegramClient
        from telethon.tl.functions.channels import InviteToChannelRequest
        from telethon.errors import (
            UserPrivacyRestrictedError,
            UserChannelsTooMuchError,
            UserNotMutualContactError,
            PeerIdInvalidError,
            FloodWaitError,
            ChatAdminRequiredError,
            ChannelPrivateError,
            PeerFloodError
        )
        import asyncio
        import os
        import json
        
        target_id = target_id or getattr(target_entity, 'id', None)
        target_name = target_name or getattr(target_entity, 'title', 'Bilinmeyen Grup')
        
        # --- Multi-Account Initialization & Loading ---
        self._log("👥 Aktif hesaplar kontrol ediliyor...")
        cfg_path = os.path.join(os.path.dirname(__file__), ".tg_config.json")
        accounts_data = []
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, "r") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        accounts_data = [data]
                    elif isinstance(data, list):
                        accounts_data = data
            except Exception as e:
                self._log(f"⚠️ Oturum dosyası (.tg_config.json) okunamadı: {e}")

        # List of secondary clients that we open in this method
        secondary_clients = []
        # List of worker dictionaries: {"client": TelegramClient, "phone": str, "target_entity": resolved_entity}
        active_workers = []

        try:
            # First, check primary client (if connected)
            primary_phone = self.session_name
            if selected_phones is None or primary_phone in selected_phones:
                if primary_phone in self.restricted_phones:
                    self._log(f"ℹ️ [{primary_phone}] Daha önce kısıtlandığı tespit edildi. Güvenlik nedeniyle atlanıyor.")
                    if self.on_session_status:
                        self.on_session_status(primary_phone, "limited")
                elif self.client and await self.client.is_user_authorized():
                    active_workers.append({
                        "client": self.client,
                        "phone": primary_phone,
                        "target_entity": target_entity
                    })
                    self._log(f"✅ Birincil hesap aktif worker olarak eklendi: {primary_phone}")
                    if self.on_session_status:
                        self.on_session_status(primary_phone, "ready")
            else:
                self._log(f"ℹ️ Birincil hesap ({primary_phone}) kullanıcı tarafından seçilmediği için atlandı.")

            # Connect other accounts from configuration
            for acc in accounts_data:
                phone = acc.get("phone")
                if not phone or phone == primary_phone:
                    continue

                if selected_phones is not None and phone not in selected_phones:
                    self._log(f"ℹ️ Yardımcı hesap ({phone}) kullanıcı tarafından seçilmediği için atlandı.")
                    continue

                if phone in self.restricted_phones:
                    self._log(f"ℹ️ [{phone}] Daha önce kısıtlandığı tespit edildi. Güvenlik nedeniyle atlanıyor.")
                    if self.on_session_status:
                        self.on_session_status(phone, "limited")
                    continue

                self._log(f"🔄 Yardımcı hesap bağlanıyor: {phone}...")
                if self.on_session_status:
                    self.on_session_status(phone, "connecting")
                try:
                    session_path = os.path.join(os.path.dirname(__file__), phone)
                    params = _get_client_params(phone)
                    w_client = TelegramClient(session_path, int(acc["api_id"]), acc["api_hash"], **params)
                    await asyncio.wait_for(w_client.connect(), timeout=15)
                    if await w_client.is_user_authorized():
                        secondary_clients.append(w_client)
                        
                        # Yardımcı hesabı ısındır
                        await self._warm_up_client(w_client, phone, target_id)
                        
                        # Resolve target entity for this secondary account
                        self._log(f"🔍 {phone} için hedef grup ({target_name}) aranıyor...")
                        w_target_entity = None
                        try:
                            w_target_entity = await w_client.get_entity(target_id)
                        except Exception:
                            # Direct get_entity failed, let's search in dialogs
                            try:
                                async for d in w_client.iter_dialogs():
                                    if d.id == target_id or str(d.id).replace("-100", "") == str(target_id).replace("-100", ""):
                                        w_target_entity = d.entity
                                        break
                            except Exception:
                                pass
                        
                        if w_target_entity:
                            active_workers.append({
                                "client": w_client,
                                "phone": phone,
                                "target_entity": w_target_entity
                            })
                            self._log(f"✅ Yardımcı hesap başarıyla bağlandı ve gruba erişebildi: {phone}")
                            if self.on_session_status:
                                self.on_session_status(phone, "ready")
                        else:
                            self._log(f"⚠️ {phone} hesabı hedef grubu göremiyor! Grupta olduğundan emin olun. Bu hesap atlanıyor.")
                            if self.on_session_status:
                                self.on_session_status(phone, "devre_disi")
                            await w_client.disconnect()
                    else:
                        self._log(f"⚠️ {phone} hesabı yetkisiz (oturum süresi dolmuş veya geçersiz). Atlanıyor.")
                        if self.on_session_status:
                            self.on_session_status(phone, "devre_disi")
                        await w_client.disconnect()
                except Exception as e:
                    self._log(f"❌ {phone} hesabı bağlanırken hata oluştu: {e}")
                    if self.on_session_status:
                        self.on_session_status(phone, "hata")

            if not active_workers:
                self._log("❌ Ekleme işlemi için aktif ve yetkili hesap bulunamadı! İşlem iptal edildi.")
                return

            self._log(f"👥 Toplam {len(active_workers)} aktif hesap ile paralel işlem yürütülecek.")

            # --- Target Group Membership Verification ---
            # Try to fetch current members of the target group
            target_members = set()
            fetched_success = False
            for w in active_workers:
                try:
                    self._log(f"🔍 Hedef grubun ({target_name}) mevcut üyeleri taranıyor ({w['phone']} ile)...")
                    async for participant in w["client"].iter_participants(w["target_entity"]):
                        if participant.id:
                            target_members.add(participant.id)
                    fetched_success = True
                    self._log(f"✅ Hedef grubun {len(target_members)} mevcut üyesi başarıyla tespit edildi.")
                    break # successfully fetched, no need to ask other clients
                except (ChatAdminRequiredError, ChannelPrivateError):
                    self._log(f"⚠️ {w['phone']} hesabı ile üye listesi gizli olduğu için taranamadı.")
                except Exception as e:
                    self._log(f"⚠️ {w['phone']} hesabı ile üye listesi taranamadı: {e}")

            if not fetched_success:
                self._log("⚠️ Hedef grubun üye listesi hiçbir hesaptan çekilemedi (gizli veya yetki yetersiz). Mevcut üye kontrolü atlanıyor (yalnızca DB kontrolü yapılacak).")

            # DB Check
            already_added = get_added_member_ids(target_id) if target_id else set()
            
            # Filter users
            filtered_users = []
            skipped_db_count = 0
            skipped_already_in_group = 0

            for u in users:
                try:
                    ud = dict(u)
                except Exception:
                    ud = u
                uid = ud.get("user_id")
                if not uid:
                    continue
                
                # Check if already in target group (retrieved from live telegram check)
                if uid in target_members:
                    skipped_already_in_group += 1
                    # Save to db as already_in_group so we don't scan it next time
                    if target_id:
                        add_added_member(uid, target_id, target_name, status="already_in_group")
                # Check if already attempted/added according to database
                elif uid in already_added:
                    skipped_db_count += 1
                else:
                    filtered_users.append(u)

            if skipped_already_in_group > 0:
                self._log(f"ℹ️ {skipped_already_in_group} kişi zaten hedef grupta olduğu için atlandı.")
            if skipped_db_count > 0:
                self._log(f"ℹ️ {skipped_db_count} kişi daha önce bu gruba eklenmeye çalışıldığı için atlandı.")
                
            users = filtered_users
            total = len(users)
            
            if total == 0:
                self._log("🏁 Eklenecek yeni kişi kalmadı. İşlem tamamlandı.")
                return

            self._log(f"➕ Ekleme işlemi başladı. Toplam Eklenecek Kişi: {total}, Gecikme: {delay_seconds}s")

            # Shared progress variables
            progress_lock = asyncio.Lock()
            global_added = 0
            global_failed = 0
            global_index = 0 # tracks index in the user list

            # Worker function
            async def worker_loop(worker_info):
                nonlocal global_added, global_failed, global_index
                client = worker_info["client"]
                phone = worker_info["phone"]
                w_target_entity = worker_info["target_entity"]

                # Each worker processes user list index where index % len(active_workers) == worker's position
                worker_idx = active_workers.index(worker_info)
                worker_users = [users[i] for i in range(len(users)) if i % len(active_workers) == worker_idx]
                w_total = len(worker_users)

                if w_total == 0:
                    self._log(f"ℹ️ [{phone}] Bu hesaba düşen görev bulunmuyor.")
                    return

                self._log(f"🚀 [{phone}] Çalışmaya başladı. Hedef sayısı: {w_total}")

                local_success_count = 0
                worker_retired = False

                for local_i, u in enumerate(worker_users):
                    if not self.is_adding_members or worker_retired:
                        break

                    if local_success_count >= daily_cap:
                        self._log(f"ℹ️ [{phone}] Günlük güvenli limit sınırına ({daily_cap} kişi) ulaştı. Bu hesap için işlem durduruluyor.")
                        if self.on_session_status:
                            self.on_session_status(phone, "cap_reached")
                        break

                    try:
                        u = dict(u)
                    except Exception:
                        pass

                    username = u.get("username")
                    user_id = u.get("user_id")
                    first_name = u.get("first_name") or ""
                    last_name = u.get("last_name") or ""
                    name_str = f"{first_name} {last_name}".strip() or username or str(user_id)

                    async with progress_lock:
                        global_index += 1
                        current_step = global_index

                    self._log(f"[{phone}] [{current_step}/{total}] {name_str} eklenmeye çalışılıyor...")

                    # Retry loop for FloodWait
                    added_successfully = False
                    user_failed = False
                    
                    while not added_successfully and not user_failed and self.is_adding_members:
                        contact_added = False
                        try:
                            # 1. Resolve user entity
                            user_entity = None
                            if username:
                                try:
                                    user_entity = await client.get_input_entity(username)
                                except Exception:
                                    pass
                            
                            if not user_entity and user_id:
                                try:
                                    user_entity = await client.get_input_entity(user_id)
                                except Exception:
                                    pass

                            if not user_entity:
                                self._log(f"❌ [{phone}] {name_str} için uygun Telegram varlığı bulunamadı.")
                                async with progress_lock:
                                    global_failed += 1
                                if target_id and user_id:
                                    add_added_member(user_id, target_id, target_name, status="no_entity")
                                user_failed = True
                                break

                            # --- 1. Target Group Details Fetching Sim ---
                            from telethon.tl.types import Channel, Chat
                            from telethon.tl.functions.channels import GetFullChannelRequest
                            from telethon.tl.functions.messages import GetFullChatRequest
                            try:
                                if isinstance(w_target_entity, Channel):
                                    await client(GetFullChannelRequest(channel=w_target_entity))
                                elif isinstance(w_target_entity, Chat):
                                    await client(GetFullChatRequest(chat_id=w_target_entity.id))
                                await asyncio.sleep(random.uniform(1.0, 3.0))
                            except Exception as ge:
                                pass

                            # --- 2. Search & View Profile Sim ---
                            from telethon.tl.functions.users import GetFullUserRequest
                            from telethon.tl.functions.contacts import ResolveUsernameRequest
                            try:
                                if username:
                                    await client(ResolveUsernameRequest(username=username))
                                    await asyncio.sleep(random.uniform(1.5, 4.0))
                                
                                await client(GetFullUserRequest(id=user_entity))
                                await asyncio.sleep(random.uniform(2.5, 6.0))
                            except Exception as ue:
                                pass

                            # Add to contacts if bypass is enabled
                            if use_contacts_bypass:
                                from telethon.tl.functions.contacts import AddContactRequest
                                try:
                                    self._log(f"👤 [{phone}] {name_str} geçici olarak rehbere ekleniyor...")
                                    import random
                                    random_suffix = random.randint(100, 999)
                                    fake_first = first_name if first_name else "TG"
                                    fake_last = f"{last_name} {random_suffix}" if last_name else f"Scraper {random_suffix}"
                                    
                                    await client(AddContactRequest(
                                        id=user_entity,
                                        first_name=fake_first,
                                        last_name=fake_last,
                                        phone="",
                                        add_phone_privacy_exception=False
                                    ))
                                    contact_added = True
                                    
                                    # Simulation delay 1: Profil loading simulation
                                    sim_delay_1 = random.uniform(5.0, 10.0)
                                    self._log(f"⏳ [{phone}] Profil simülasyon gecikmesi: {sim_delay_1:.1f} saniye...")
                                    await asyncio.sleep(sim_delay_1)
                                except Exception as ce:
                                    self._log(f"⚠️ [{phone}] Rehbere ekleme başarısız (doğrudan denenecek): {ce}")

                            # 2. Invite user to target group
                            await client(InviteToChannelRequest(
                                channel=w_target_entity,
                                users=[user_entity]
                            ))

                            self._log(f"✅ [{phone}] Başarıyla eklendi: {name_str}")
                            
                            # Simulation delay 2: Action approval simulation
                            if use_contacts_bypass and contact_added:
                                import random
                                sim_delay_2 = random.uniform(4.0, 9.0)
                                self._log(f"⏳ [{phone}] Onay simülasyon gecikmesi: {sim_delay_2:.1f} saniye...")
                                await asyncio.sleep(sim_delay_2)

                            local_success_count += 1
                            async with progress_lock:
                                global_added += 1
                            if target_id and user_id:
                                add_added_member(user_id, target_id, target_name, status="success")
                            added_successfully = True

                        except UserPrivacyRestrictedError:
                            self._log(f"⚠️ [{phone}] {name_str} eklenemedi: Kullanıcının gizlilik ayarları engelliyor.")
                            async with progress_lock:
                                global_failed += 1
                            if target_id and user_id:
                                add_added_member(user_id, target_id, target_name, status="privacy_restricted")
                            user_failed = True
                        except UserChannelsTooMuchError:
                            self._log(f"⚠️ [{phone}] {name_str} eklenemedi: Kullanıcı çok fazla grupta bulunuyor.")
                            async with progress_lock:
                                global_failed += 1
                            if target_id and user_id:
                                add_added_member(user_id, target_id, target_name, status="too_many_channels")
                            user_failed = True
                        except UserNotMutualContactError:
                            self._log(f"⚠️ [{phone}] {name_str} eklenemedi: Karşılıklı kişi olunması gerekiyor.")
                            async with progress_lock:
                                global_failed += 1
                            if target_id and user_id:
                                add_added_member(user_id, target_id, target_name, status="mutual_contact_required")
                            user_failed = True
                        except PeerIdInvalidError:
                            self._log(f"⚠️ [{phone}] {name_str} eklenemedi: Peer ID geçersiz.")
                            async with progress_lock:
                                global_failed += 1
                            if target_id and user_id:
                                add_added_member(user_id, target_id, target_name, status="invalid_peer")
                            user_failed = True
                        except PeerFloodError:
                            self._log(f"🚨 [{phone}] Telegram Hesap Limiti (PeerFloodError) - Spam Engeli! Bu hesap güvenlik nedeniyle devre dışı bırakılıyor.")
                            self.restricted_phones.add(phone)
                            if target_id and user_id:
                                add_added_member(user_id, target_id, target_name, status="peer_flood_retired")
                            worker_retired = True
                            if self.on_session_status:
                                self.on_session_status(phone, "limited")
                            user_failed = True
                            break
                        except FloodWaitError as e:
                            wait_time = e.seconds
                            self._log(f"🚨 [{phone}] Telegram Limit Aşımı (FloodWaitError): {wait_time} saniye bekleniyor...")
                            if self.on_session_status:
                                self.on_session_status(phone, "wait")
                            
                            slept = 0
                            while slept < wait_time and self.is_adding_members:
                                await asyncio.sleep(1)
                                slept += 1
                                if slept % 30 == 0:
                                    self._log(f"⏳ [{phone}] FloodWait Bekleniyor: Kalan Süre: {wait_time - slept} saniye...")
                            
                            if not self.is_adding_members:
                                self._log(f"⏹ [{phone}] Ekleme işlemi bekleme sırasında durduruldu.")
                                break
                            
                            if self.on_session_status:
                                self.on_session_status(phone, "ready")
                            self._log(f"🔄 [{phone}] Bekleme süresi doldu. Son kullanıcı ({name_str}) tekrar deneniyor...")
                        except Exception as e:
                            self._log(f"❌ [{phone}] {name_str} eklenirken beklenmeyen hata: {e}")
                            async with progress_lock:
                                global_failed += 1
                            if target_id and user_id:
                                add_added_member(user_id, target_id, target_name, status=f"error: {str(e)[:50]}")
                            user_failed = True
                        finally:
                            # Delete contact from address book if added
                            if use_contacts_bypass and contact_added:
                                from telethon.tl.functions.contacts import DeleteContactsRequest
                                try:
                                    await asyncio.sleep(random.uniform(2.0, 6.0))
                                    self._log(f"👤 [{phone}] {name_str} rehberden siliniyor...")
                                    await client(DeleteContactsRequest(id=[user_entity]))
                                except Exception as de:
                                    self._log(f"⚠️ [{phone}] Rehberden silme başarısız: {de}")

                    # Sleep if this is not the last user for this worker and worker successfully finished this task
                    if local_i < w_total - 1 and self.is_adding_members and not worker_retired:
                        import random
                        actual_delay = random.uniform(delay_seconds * 0.7, delay_seconds * 1.6)
                        
                        # Batch cooldown: Every random 5 to 9 successful adds, sleep for 2-6 minutes
                        cooldown_batch = random.randint(5, 9)
                        if local_success_count > 0 and local_success_count % cooldown_batch == 0:
                            cooldown_time = random.uniform(120, 360) # 2 to 6 minutes
                            self._log(f"⏳ [{phone}] Toplu dinlenme molası başladı ({cooldown_batch} kişide bir): {int(cooldown_time)} saniye bekleniyor...")
                            slept = 0
                            while slept < cooldown_time and self.is_adding_members:
                                await asyncio.sleep(1)
                                slept += 1
                        else:
                            self._log(f"⏳ [{phone}] {actual_delay:.1f} saniye bekleniyor...")
                            await asyncio.sleep(actual_delay)

                self._log(f"🏁 [{phone}] Görevini tamamladı.")
                if self.on_session_status and not worker_retired:
                    if local_success_count >= daily_cap:
                        self.on_session_status(phone, "cap_reached")
                    else:
                        self.on_session_status(phone, "ready")

            # Run all worker loops concurrently
            await asyncio.gather(*(worker_loop(w) for w in active_workers))

            self._log(f"🏁 Üye ekleme tamamlandı. Toplam Eklenen: {global_added}, Başarısız/Atlanan: {global_failed}")

        finally:
            # Clean up all secondary clients
            for w_client in secondary_clients:
                try:
                    self._log("🔌 Yardımcı hesap bağlantısı kapatılıyor...")
                    await w_client.disconnect()
                except Exception:
                    pass
