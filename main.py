import customtkinter as ctk
from tkinter import messagebox, filedialog
import threading
import os
import sys
from scraper import TelegramScraper
from database import (
    init_db, get_member_count,
    get_unique_members, export_to_csv, get_recent_logs,
    get_members_by_group, get_all_source_groups
)
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG      = "#0d0f17"
CARD    = "#131726"
CARD2   = "#1a1f30"
ACCENT  = "#5865f2"
ACCENT2 = "#7289da"
SUCCESS = "#57f287"
WARN    = "#fee75c"
DANGER  = "#ed4245"
TEXT    = "#e8eaf6"
MUTED   = "#8890a8"
BORDER  = "#2d3250"


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        init_db()

        self.title("TG Member Scraper")
        self.geometry("1200x780")
        self.minsize(1100, 700)
        self.configure(fg_color=BG)

        self.scraper = TelegramScraper("", "")
        self.scraper.on_log = self._append_log
        self.scraper.on_progress = self._on_progress
        self.scraper.on_status = self._on_status
        self.scraper.on_session_status = self._on_session_status

        self.groups_data = []
        self.group_vars = {}
        self.member_checkbox_vars = {}
        self.accounts_data = []
        self.phone_code_hash = None
        self.is_logged_in = False
        self.api_id = ctk.StringVar(value="2040")
        self.api_hash = ctk.StringVar(value="b18441a1ff607e10a989891a562e6718")
        
        self.current_members = []
        self.all_members = []
        self.filtered_members = []
        self.sort_column = None
        self.sort_reverse = False
        self.header_labels = {}
        self.members_current_page = 0
        self.members_page_size = 100
        self.selected_member_ids = set()

        self._build_ui()
        self.after(200, self._try_auto_login)
    def _build_ui(self):
        header = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0, height=60)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="⚡  TG Member Scraper",
                     font=("Segoe UI", 20, "bold"), text_color=TEXT).pack(side="left", padx=20, pady=15)
        self.btn_logout = ctk.CTkButton(
            header, text="🚪 Çıkış Yap", fg_color=DANGER, hover_color="#c73b3e",
            font=("Segoe UI", 12, "bold"), width=130,
            command=self._logout
        )
        self.btn_logout.pack(side="right", padx=(4, 20))
        self.btn_logout.pack_forget()   # hidden initially

        self.status_badge = ctk.CTkLabel(header, text="● Bağlı Değil",
                                          font=("Segoe UI", 12), text_color=DANGER)
        self.status_badge.pack(side="right", padx=20)
        main = ctk.CTkFrame(self, fg_color=BG)
        main.pack(fill="both", expand=True, padx=0, pady=0)
        sidebar = ctk.CTkFrame(main, fg_color=CARD, width=300, corner_radius=0)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        
        scroll_sidebar = ctk.CTkScrollableFrame(sidebar, fg_color="transparent", corner_radius=0)
        scroll_sidebar.pack(fill="both", expand=True, padx=2, pady=2)
        self._build_sidebar(scroll_sidebar)
        right = ctk.CTkFrame(main, fg_color=BG)
        right.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        self._build_right(right)

    def _build_sidebar(self, parent):
        ctk.CTkLabel(parent, text="TELEGRAM GİRİŞİ", font=("Segoe UI", 11, "bold"),
                     text_color=MUTED).pack(anchor="w", padx=20, pady=(20, 6))

        card = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=12)
        card.pack(fill="x", padx=12, pady=4)

        self.account_var = ctk.StringVar(value="Yeni Hesap Ekle")
        self.combo_account = ctk.CTkComboBox(card, variable=self.account_var, 
                                             values=["Yeni Hesap Ekle"],
                                             command=self._on_account_selected,
                                             fg_color="#0d0f17", border_color=BORDER, text_color=TEXT)
        self.combo_account.pack(fill="x", padx=12, pady=(10, 4))

        self.official_mode_var = ctk.BooleanVar(value=True)
        self.switch_official_mode = ctk.CTkSwitch(
            card, text="Resmi Uygulama Modu (Bypass)", variable=self.official_mode_var,
            font=("Segoe UI", 11, "bold"), text_color=SUCCESS,
            progress_color=SUCCESS, fg_color="#0d0f17",
            command=self._on_official_mode_toggle
        )
        self.switch_official_mode.pack(fill="x", padx=12, pady=(10, 4))

        ctk.CTkLabel(card, text="API ID", font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=12, pady=(4, 0))
        self.entry_api_id = ctk.CTkEntry(card, textvariable=self.api_id, placeholder_text="12345678",
                                          fg_color="#0d0f17", border_color=BORDER, text_color=TEXT, state="disabled")
        self.entry_api_id.pack(fill="x", padx=12, pady=4)

        ctk.CTkLabel(card, text="API Hash", font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=12)
        self.entry_api_hash = ctk.CTkEntry(card, textvariable=self.api_hash, placeholder_text="abc123...",
                                            show="*", fg_color="#0d0f17", border_color=BORDER, text_color=TEXT, state="disabled")
        self.entry_api_hash.pack(fill="x", padx=12, pady=4)

        ctk.CTkLabel(card, text="Telefon Numarası", font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=12)
        self.entry_phone = ctk.CTkEntry(card, placeholder_text="+905xxxxxxxxx",
                                         fg_color="#0d0f17", border_color=BORDER, text_color=TEXT)
        self.entry_phone.pack(fill="x", padx=12, pady=4)

        self.btn_connect = ctk.CTkButton(card, text="Bağlan & Kod Gönder", fg_color=ACCENT,
                                          hover_color=ACCENT2, font=("Segoe UI", 13, "bold"),
                                          command=self._connect_telegram)
        self.btn_connect.pack(fill="x", padx=12, pady=(6, 4))

        ctk.CTkLabel(card, text="Doğrulama Kodu", font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=12)
        self.entry_code = ctk.CTkEntry(card, placeholder_text="12345",
                                        fg_color="#0d0f17", border_color=BORDER, text_color=TEXT)
        self.entry_code.pack(fill="x", padx=12, pady=4)

        ctk.CTkLabel(card, text="2FA Şifresi (varsa)", font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=12)
        self.entry_2fa = ctk.CTkEntry(card, placeholder_text="••••••••", show="*",
                                       fg_color="#0d0f17", border_color=BORDER, text_color=TEXT)
        self.entry_2fa.pack(fill="x", padx=12, pady=4)

        self.btn_login = ctk.CTkButton(card, text="Giriş Yap", fg_color=SUCCESS, text_color="#000",
                                        hover_color="#43c66e", font=("Segoe UI", 13, "bold"),
                                        command=self._sign_in, state="disabled")
        self.btn_login.pack(fill="x", padx=12, pady=(4, 12))
        ctk.CTkLabel(parent, text="ZAMANLAYICI", font=("Segoe UI", 11, "bold"),
                     text_color=MUTED).pack(anchor="w", padx=20, pady=(16, 6))

        scard = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=12)
        scard.pack(fill="x", padx=12, pady=4)

        ctk.CTkLabel(scard, text="Tarama Aralığı (Saat)", font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=12, pady=(10, 0))
        self.interval_var = ctk.StringVar(value="1")
        self.interval_btns = {}  # val -> CTkButton reference
        interval_frame = ctk.CTkFrame(scard, fg_color="transparent")
        interval_frame.pack(fill="x", padx=12, pady=6)
        for val in ["0.5", "1", "2", "4", "6", "12", "24"]:
            b = ctk.CTkButton(interval_frame, text=val, width=38, height=28,
                              fg_color=ACCENT if val == "1" else CARD,
                              hover_color=ACCENT2, font=("Segoe UI", 11),
                              command=lambda v=val: self._set_interval(v))
            b.pack(side="left", padx=2)
            self.interval_btns[val] = b

        self.entry_interval = ctk.CTkEntry(scard, textvariable=self.interval_var, width=80,
                                            fg_color="#0d0f17", border_color=BORDER, text_color=TEXT)
        self.entry_interval.pack(padx=12, pady=(0, 6))

        btn_frame = ctk.CTkFrame(scard, fg_color="transparent")
        btn_frame.pack(fill="x", padx=12, pady=(0, 12))
        self.btn_start_sched = ctk.CTkButton(btn_frame, text="▶ Başlat", fg_color=SUCCESS, text_color="#000",
                                              hover_color="#43c66e", font=("Segoe UI", 12, "bold"),
                                              command=self._start_scheduler, state="disabled")
        self.btn_start_sched.pack(side="left", expand=True, fill="x", padx=(0, 4))
        self.btn_stop_sched = ctk.CTkButton(btn_frame, text="■ Durdur", fg_color=DANGER,
                                             hover_color="#c73b3e", font=("Segoe UI", 12, "bold"),
                                             command=self._stop_scheduler, state="disabled")
        self.btn_stop_sched.pack(side="left", expand=True, fill="x")
        ctk.CTkLabel(parent, text="İSTATİSTİKLER", font=("Segoe UI", 11, "bold"),
                     text_color=MUTED).pack(anchor="w", padx=20, pady=(16, 6))
        stats_card = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=12)
        stats_card.pack(fill="x", padx=12, pady=4)
        self.lbl_members = ctk.CTkLabel(stats_card, text="Toplam Üye: 0",
                                         font=("Segoe UI", 16, "bold"), text_color=SUCCESS)
        self.lbl_members.pack(anchor="w", padx=12, pady=(10, 10))

        ctk.CTkButton(parent, text="📊 İstatistik Güncelle", fg_color=CARD2, hover_color=BORDER,
                       font=("Segoe UI", 11), command=self._refresh_stats).pack(fill="x", padx=12, pady=4)

    def _build_right(self, parent):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", pady=(0, 8))

        self.btn_groups = ctk.CTkButton(top, text="🔄 Grupları Yükle", fg_color=CARD2, hover_color=BORDER,
                                         font=("Segoe UI", 12), command=self._load_groups, state="disabled")
        self.btn_groups.pack(side="left", padx=4)

        self.btn_scrape_now = ctk.CTkButton(top, text="⚡ Şimdi Tara", fg_color=ACCENT, hover_color=ACCENT2,
                                             font=("Segoe UI", 13, "bold"),
                                             command=self._scrape_now, state="disabled")
        self.btn_scrape_now.pack(side="left", padx=4)

        ctk.CTkButton(top, text="📥 CSV Dışa Aktar", fg_color=CARD2, hover_color=BORDER,
                       font=("Segoe UI", 12), command=self._export_csv).pack(side="right", padx=4)

        ctk.CTkButton(top, text="✓ Tümünü Seç", fg_color=CARD2, hover_color=BORDER,
                       font=("Segoe UI", 12), command=self._select_all).pack(side="right", padx=4)

        ctk.CTkButton(top, text="✗ Temizle", fg_color=CARD2, hover_color=BORDER,
                       font=("Segoe UI", 12), command=self._deselect_all).pack(side="right", padx=4)
        self.progress_label = ctk.CTkLabel(parent, text="", font=("Segoe UI", 11), text_color=MUTED)
        self.progress_label.pack(anchor="w")
        self.progress_bar = ctk.CTkProgressBar(parent, fg_color=CARD2, progress_color=ACCENT, height=6)
        self.progress_bar.pack(fill="x", pady=(2, 8))
        self.progress_bar.set(0)
        self.tabs = ctk.CTkTabview(parent, fg_color=CARD, segmented_button_fg_color=CARD2,
                                    segmented_button_selected_color=ACCENT,
                                    segmented_button_selected_hover_color=ACCENT2,
                                    segmented_button_unselected_color=CARD2,
                                    segmented_button_unselected_hover_color=BORDER,
                                    text_color=TEXT)
        self.tabs.pack(fill="both", expand=True)
        self.tabs.add("📋 Gruplar")
        self.tabs.add("👥 Üyeler")
        self.tabs.add("📜 Log")
        self.tabs.add("➕ Üye Ekle")

        self._build_groups_tab(self.tabs.tab("📋 Gruplar"))
        self._build_members_tab(self.tabs.tab("👥 Üyeler"))
        self._build_log_tab(self.tabs.tab("📜 Log"))
        self._build_add_members_tab(self.tabs.tab("➕ Üye Ekle"))

    def _build_groups_tab(self, parent):
        self.groups_scroll = ctk.CTkScrollableFrame(parent, fg_color=CARD, label_text="",
                                                     scrollbar_button_color=BORDER)
        self.groups_scroll.pack(fill="both", expand=True, padx=8, pady=8)
        ctk.CTkLabel(self.groups_scroll, text="Giriş yapın ve 'Grupları Yükle' butonuna basın.",
                     font=("Segoe UI", 13), text_color=MUTED).pack(pady=40)

    def _build_members_tab(self, parent):
        ctrl = ctk.CTkFrame(parent, fg_color="transparent")
        ctrl.pack(fill="x", padx=8, pady=(8, 4))
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *a: self._filter_members())
        ctk.CTkEntry(ctrl, textvariable=self.search_var, placeholder_text="🔍 Kullanıcı ara...",
                     fg_color=CARD2, border_color=BORDER, text_color=TEXT, width=250).pack(side="left", padx=4)
        ctk.CTkButton(ctrl, text="🔄 Yenile", fg_color=CARD2, hover_color=BORDER,
                       font=("Segoe UI", 11), command=self._load_members).pack(side="left", padx=4)
        ctk.CTkButton(ctrl, text="✓ Tümünü Seç", fg_color=CARD2, hover_color=BORDER,
                       font=("Segoe UI", 11), command=self._select_all_members).pack(side="left", padx=4)
        ctk.CTkButton(ctrl, text="✗ Temizle", fg_color=CARD2, hover_color=BORDER,
                       font=("Segoe UI", 11), command=self._deselect_all_members).pack(side="left", padx=4)

        # Gelişmiş Filtreler Paneli
        filters_frame = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=8)
        filters_frame.pack(fill="x", padx=8, pady=(4, 8))
        
        # 1. Kaynak Grup Filtresi
        ctk.CTkLabel(filters_frame, text="Kaynak Grup:", font=("Segoe UI", 11, "bold"), text_color=MUTED).pack(side="left", padx=(12, 4), pady=8)
        self.filter_group_var = ctk.StringVar(value="Tümü")
        self.combo_filter_group = ctk.CTkComboBox(
            filters_frame, variable=self.filter_group_var, values=["Tümü"],
            command=lambda v: self._filter_members(), width=160,
            fg_color="#0d0f17", border_color=BORDER, text_color=TEXT
        )
        self.combo_filter_group.pack(side="left", padx=4, pady=8)
        
        # 2. Tarama Türü Filtresi
        ctk.CTkLabel(filters_frame, text="Tarama Türü:", font=("Segoe UI", 11, "bold"), text_color=MUTED).pack(side="left", padx=(12, 4), pady=8)
        self.filter_type_var = ctk.StringVar(value="Tümü")
        self.combo_filter_type = ctk.CTkComboBox(
            filters_frame, variable=self.filter_type_var, 
            values=["Tümü", "member_list", "message_scan", "realtime"],
            command=lambda v: self._filter_members(), width=130,
            fg_color="#0d0f17", border_color=BORDER, text_color=TEXT
        )
        self.combo_filter_type.pack(side="left", padx=4, pady=8)
        
        # 3. Kullanıcı Adı Filtresi Switch
        self.filter_username_var = ctk.BooleanVar(value=False)
        self.switch_filter_username = ctk.CTkSwitch(
            filters_frame, text="Sadece Kullanıcı Adı Olanlar", variable=self.filter_username_var,
            command=self._filter_members, font=("Segoe UI", 11),
            fg_color=BORDER, progress_color=ACCENT
        )
        self.switch_filter_username.pack(side="left", padx=(20, 12), pady=8)

        cols_frame = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=8, height=32)
        cols_frame.pack(fill="x", padx=8)
        cols_frame.pack_propagate(False)
        
        self.header_labels = {}
        for col, w in [("", 30), ("#", 44), ("User ID", 110), ("Username", 120), ("Ad Soyad", 150),
                       ("Gruplar", 200), ("Tür", 110), ("Tarih", 140)]:
            if col == "" or col == "#":
                lbl = ctk.CTkLabel(cols_frame, text=col, font=("Segoe UI", 11, "bold"),
                                   text_color=MUTED, width=w)
                lbl.pack(side="left", padx=4)
            else:
                lbl = ctk.CTkLabel(cols_frame, text=col + " ↕", font=("Segoe UI", 11, "bold"),
                                   text_color=MUTED, width=w, cursor="hand2")
                lbl.pack(side="left", padx=4)
                lbl.bind("<Button-1>", lambda e, c=col: self._on_header_click(c))
                self.header_labels[col] = lbl

        self.members_scroll = ctk.CTkScrollableFrame(parent, fg_color=CARD, corner_radius=0,
                                                      scrollbar_button_color=BORDER)
        self.members_scroll.pack(fill="both", expand=True, padx=8, pady=(2, 4))
        self.member_rows = []

        # Sayfalama Çubuğu (Pager Frame)
        pager_frame = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=8, height=40)
        pager_frame.pack(fill="x", padx=8, pady=(0, 8))
        pager_frame.pack_propagate(False)
        
        self.btn_prev_page = ctk.CTkButton(
            pager_frame, text="◀ Önceki", fg_color=CARD, hover_color=BORDER,
            font=("Segoe UI", 11, "bold"), width=80, height=26,
            command=self._prev_members_page
        )
        self.btn_prev_page.pack(side="left", padx=12, pady=7)
        
        self.lbl_page_info = ctk.CTkLabel(
            pager_frame, text="Sayfa 1 / 1 (Toplam 0 Üye)",
            font=("Segoe UI", 11, "bold"), text_color=TEXT
        )
        self.lbl_page_info.pack(side="left", expand=True, pady=7)
        
        self.btn_next_page = ctk.CTkButton(
            pager_frame, text="Sonraki ▶", fg_color=CARD, hover_color=BORDER,
            font=("Segoe UI", 11, "bold"), width=80, height=26,
            command=self._next_members_page
        )
        self.btn_next_page.pack(side="right", padx=12, pady=7)

    def _build_log_tab(self, parent):
        self.log_box = ctk.CTkTextbox(parent, fg_color="#0a0c12", text_color=TEXT,
                                       font=("Consolas", 12), wrap="word",
                                       scrollbar_button_color=BORDER)
        self.log_box.pack(fill="both", expand=True, padx=8, pady=8)
        self.log_box.configure(state="disabled")

        ctk.CTkButton(parent, text="🗑 Logu Temizle", fg_color=CARD2, hover_color=BORDER,
                       font=("Segoe UI", 11),
                       command=lambda: (self.log_box.configure(state="normal"),
                                        self.log_box.delete("1.0", "end"),
                                        self.log_box.configure(state="disabled"))).pack(pady=(0, 8))
    def _on_account_selected(self, val):
        if val == "Yeni Hesap Ekle":
            if self.official_mode_var.get():
                self.api_id.set("2040")
                self.api_hash.set("b18441a1ff607e10a989891a562e6718")
                self.entry_api_id.configure(state="disabled")
                self.entry_api_hash.configure(state="disabled")
            else:
                self.api_id.set("")
                self.api_hash.set("")
                self.entry_api_id.configure(state="normal")
                self.entry_api_hash.configure(state="normal")
            self.entry_phone.delete(0, 'end')
            self._set_logged_in(False)
            self._append_log("ℹ️ Yeni hesap eklemek için bilgileri girip 'Bağlan & Kod Gönder' butonuna basın.")
            
            # Disconnect current active client
            def run_disconnect():
                try:
                    self.scraper.disconnect()
                except Exception:
                    pass
            threading.Thread(target=run_disconnect, daemon=True).start()
        else:
            for c in self.accounts_data:
                if c.get("phone") == val:
                    self.api_id.set(c.get("api_id", ""))
                    self.api_hash.set(c.get("api_hash", ""))
                    self.entry_phone.delete(0, 'end')
                    self.entry_phone.insert(0, c.get("phone", ""))
                    
                    api_id = c.get("api_id", "")
                    api_hash = c.get("api_hash", "")
                    
                    if api_id == "2040":
                        self.official_mode_var.set(True)
                        self.entry_api_id.configure(state="disabled")
                        self.entry_api_hash.configure(state="disabled")
                    else:
                        self.official_mode_var.set(False)
                        self.entry_api_id.configure(state="normal")
                        self.entry_api_hash.configure(state="normal")

                    self._append_log(f"🔄 Hesaba geçiş yapılıyor: {val}...")
                    self.status_badge.configure(text="● Bağlanıyor...", text_color=WARN)
                    self._set_logged_in(False)
                    
                    try:
                        api_id_int = int(api_id)
                    except ValueError:
                        self._append_log("❌ Hata: API ID sayısal olmalıdır.")
                        return
                    
                    session_name = val
                    
                    def on_auto(ok, result):
                        if ok:
                            self.after(0, lambda: self._set_logged_in(True, result))
                        else:
                            self.after(0, lambda: self._append_log(
                                f"ℹ️ {val} oturumu bulunamadı veya süresi dolmuş. Giriş yapmak için 'Bağlan & Kod Gönder' butonuna basın."
                            ))
                            self.after(0, lambda: self.status_badge.configure(text="● Bağlı Değil", text_color=DANGER))
                    
                    def run_switch():
                        try:
                            self.scraper.disconnect()
                        except Exception:
                            pass
                        self.scraper.auto_login(api_id_int, api_hash, session_name, on_auto)
                        
                    threading.Thread(target=run_switch, daemon=True).start()
                    break

    def _on_official_mode_toggle(self):
        if self.official_mode_var.get():
            self.api_id.set("2040")
            self.api_hash.set("b18441a1ff607e10a989891a562e6718")
            self.entry_api_id.configure(state="disabled")
            self.entry_api_hash.configure(state="disabled")
            self._append_log("ℹ️ Resmi Android Uygulama Modu aktif: Resmi API kimlikleri zorlanıyor.")
        else:
            self.api_id.set("")
            self.api_hash.set("")
            self.entry_api_id.configure(state="normal")
            self.entry_api_hash.configure(state="normal")
            self._append_log("ℹ️ Özel API Modu aktif: Kendi API ID ve API Hash bilgilerinizi girebilirsiniz.")

    def _update_account_combo(self):
        self.accounts_data = self._load_credentials()
        vals = ["Yeni Hesap Ekle"]
        for c in self.accounts_data:
            if c.get("phone"):
                vals.append(c["phone"])
        self.combo_account.configure(values=vals)
        self.after(0, self._update_add_accounts_list)

    def _update_add_accounts_list(self):
        if not hasattr(self, 'accounts_checkbox_frame'):
            return
            
        for w in self.accounts_checkbox_frame.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass
                
        self.accounts_status_labels = {}
        
        all_phones = []
        primary_phone = self.scraper.session_name
        if primary_phone and primary_phone != "tgscraper":
            all_phones.append(primary_phone)
            
        creds = self._load_credentials()
        for c in creds:
            phone = c.get("phone")
            if phone and phone not in all_phones:
                all_phones.append(phone)
                
        if not all_phones:
            lbl = ctk.CTkLabel(self.accounts_checkbox_frame, text="Kayıtlı hesap bulunamadı. Lütfen önce giriş yapın.", font=("Segoe UI", 11, "italic"), text_color=MUTED)
            lbl.pack(padx=10, pady=10)
            return

        for phone in all_phones:
            var = ctk.BooleanVar(value=True)
            row = ctk.CTkFrame(self.accounts_checkbox_frame, fg_color="transparent")
            row.pack(fill="x", pady=2, padx=5)
            
            suffix = " (Birincil/Aktif)" if phone == primary_phone else " (Yardımcı Hesap)"
            cb = ctk.CTkCheckBox(row, text=f"{phone}{suffix}", variable=var,
                                  font=("Segoe UI", 12), text_color=TEXT,
                                  checkbox_width=18, checkbox_height=18,
                                  fg_color=ACCENT, hover_color=ACCENT2,
                                  border_color=BORDER)
            cb.pack(side="left", padx=5, pady=2)
            self.accounts_checkbox_vars[phone] = var

            # Status Label
            init_status = "Hazır"
            init_color = SUCCESS
            if hasattr(self.scraper, 'restricted_phones') and phone in self.scraper.restricted_phones:
                init_status = "Kısıtlandı"
                init_color = DANGER
                
            status_lbl = ctk.CTkLabel(row, text=init_status, font=("Segoe UI", 11, "bold"), text_color=init_color)
            status_lbl.pack(side="right", padx=10, pady=2)
            self.accounts_status_labels[phone] = status_lbl

    def _try_auto_login(self):
        self._update_account_combo()
        api_id = self.api_id.get().strip()
        api_hash = self.api_hash.get().strip()
        
        if self.accounts_data:
            first = self.accounts_data[-1]
            api_id = api_id or first.get("api_id", "")
            api_hash = api_hash or first.get("api_hash", "")
            if api_id: self.api_id.set(api_id)
            if api_hash: self.api_hash.set(api_hash)
            if first.get("phone"):
                self.entry_phone.delete(0, 'end')
                self.entry_phone.insert(0, first["phone"])
                self.account_var.set(first["phone"])

        if not api_id or not api_hash:
            self._append_log("ℹ️ API ID ve API Hash girin, ardından bağlanın.")
            return

        try:
            api_id_int = int(api_id)
        except ValueError:
            return

        self._append_log("🔄 Kayıtlı oturum kontrol ediliyor...")
        self.status_badge.configure(text="● Kontrol ediliyor...", text_color=WARN)

        phone = self.entry_phone.get().strip()
        session_name = phone if phone else "tgscraper"

        def on_auto(ok, result):
            if ok:
                self._save_credentials(api_id, api_hash, phone)
                self.after(0, lambda: self._set_logged_in(True, result))
            else:
                self.after(0, lambda: self._append_log(
                    "ℹ️ Oturum bulunamadı veya süresi dolmuş. Lütfen giriş yapın."
                ))
                self.after(0, lambda: self.status_badge.configure(text="● Bağlı Değil", text_color=DANGER))

        self.scraper.auto_login(api_id_int, api_hash, session_name, on_auto)

    def _load_credentials(self):
        import json
        cfg_path = os.path.join(os.path.dirname(__file__), ".tg_config.json")
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, "r") as f:
                    data = json.load(f)
                    if isinstance(data, dict): return [data]
                    if isinstance(data, list): return data
            except Exception:
                pass
        return []

    def _save_credentials(self, api_id, api_hash, phone=""):
        import json
        cfg_path = os.path.join(os.path.dirname(__file__), ".tg_config.json")
        creds = self._load_credentials()
        found = False
        for c in creds:
            if c.get("phone") == phone:
                c["api_id"] = str(api_id)
                c["api_hash"] = api_hash
                found = True
                break
        if not found and phone:
            creds.append({"api_id": str(api_id), "api_hash": api_hash, "phone": phone})
        try:
            with open(cfg_path, "w") as f:
                json.dump(creds, f)
        except Exception:
            pass
        self.after(0, self._update_account_combo)

    def _delete_credentials(self):
        import json
        cfg_path = os.path.join(os.path.dirname(__file__), ".tg_config.json")
        phone = self.entry_phone.get().strip()
        creds = self._load_credentials()
        creds = [c for c in creds if c.get("phone") != phone]
        try:
            with open(cfg_path, "w") as f:
                json.dump(creds, f)
        except Exception:
            pass
        self.after(0, self._update_account_combo)
        self.after(0, lambda: self.account_var.set("Yeni Hesap Ekle"))
    def _set_interval(self, val):
        self.interval_var.set(val)
        for v, btn in self.interval_btns.items():
            btn.configure(fg_color=ACCENT if v == val else CARD)

    def _append_log(self, msg):
        self.after(0, self._do_append_log, msg)

    def _do_append_log(self, msg):
        from datetime import datetime
        self.log_box.configure(state="normal")
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_box.insert("end", f"[{ts}] {msg}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _on_progress(self, group, current, total):
        self.after(0, self._do_progress, group, current, total)

    def _do_progress(self, group, current, total):
        if total > 0:
            self.progress_bar.set(current / total)
            self.progress_label.configure(text=f"{group}: {current}/{total}")
        else:
            self.progress_label.configure(text=f"{group}: {current} mesaj tarandı...")

    def _on_status(self, status):
        self.after(0, self._do_status, status)

    def _do_status(self, status):
        if status == "idle":
            self.progress_bar.set(0)
            self.progress_label.configure(text="")
            self.btn_start_add.configure(state="normal")
            self.btn_stop_add.configure(state="disabled")
            self._refresh_stats()
            self._load_members()

    def _on_session_status(self, phone, status):
        self.after(0, self._do_session_status, phone, status)

    def _do_session_status(self, phone, status):
        if hasattr(self, 'accounts_status_labels') and phone in self.accounts_status_labels:
            lbl = self.accounts_status_labels[phone]
            if status == "ready":
                lbl.configure(text="Hazır", text_color=SUCCESS)
            elif status == "connecting":
                lbl.configure(text="Bağlanıyor...", text_color=WARN)
            elif status == "limited":
                lbl.configure(text="Kısıtlandı", text_color=DANGER)
            elif status == "wait":
                lbl.configure(text="Limit Aşımı", text_color=WARN)
            elif status == "cap_reached":
                lbl.configure(text="Limit Doldu", text_color=MUTED)
            elif status == "devre_disi":
                lbl.configure(text="Devre Dışı", text_color=DANGER)
            elif status == "hata":
                lbl.configure(text="Hata", text_color=DANGER)
            else:
                lbl.configure(text=status, text_color=TEXT)

    def _connect_telegram(self):
        api_id = self.api_id.get().strip()
        api_hash = self.api_hash.get().strip()
        phone = self.entry_phone.get().strip()
        if not api_id or not api_hash or not phone:
            messagebox.showerror("Hata", "API ID, API Hash ve telefon numarası zorunludur!")
            return
        try:
            api_id = int(api_id)
        except ValueError:
            messagebox.showerror("Hata", "API ID sayısal olmalıdır!")
            return
        self.btn_connect.configure(state="disabled", text="Bağlanıyor...")
        self._append_log(f"Telegram'a bağlanılıyor ({phone})...")

        def _reset_connect_btn():
            self.btn_connect.configure(state="normal", text="Bağlan & Kod Gönder")

        def on_connect(ok, authorized, err):
            if not ok:
                self.after(0, _reset_connect_btn)
                self.after(0, lambda: messagebox.showerror("Bağlantı Hatası", str(err)))
                return
            if authorized:
                self._save_credentials(str(api_id), api_hash, phone)
                self.after(0, lambda: self._already_authorized())
            else:
                self.after(0, _reset_connect_btn)
                self.scraper.send_code(phone, self._on_code_sent)

        session_name = phone if phone else "tgscraper"
        self.scraper.connect(api_id, api_hash, session_name, on_connect)

    def _already_authorized(self):
        self._append_log("✅ Zaten giriş yapılmış!")
        self._set_logged_in(True)
        self.btn_connect.configure(state="normal", text="Bağlan & Kod Gönder")

    def _on_code_sent(self, ok, result):
        if ok:
            self.phone_code_hash = result
            self.after(0, lambda: self._append_log("📱 Doğrulama kodu gönderildi! Kodu girin ve 'Giriş Yap' butonuna basın."))
            self.after(0, lambda: self.btn_login.configure(state="normal"))
            self.after(0, lambda: self.btn_connect.configure(state="normal", text="Bağlan & Kod Gönder"))
        else:
            self.after(0, lambda: messagebox.showerror("Hata", str(result)))
            self.after(0, lambda: self.btn_connect.configure(state="normal", text="Bağlan & Kod Gönder"))

    def _sign_in(self):
        code = self.entry_code.get().strip()
        phone = self.entry_phone.get().strip()
        password = self.entry_2fa.get().strip() or None
        if not code:
            messagebox.showerror("Hata", "Doğrulama kodunu girin!")
            return
        self.btn_login.configure(state="disabled", text="Giriş yapılıyor...")

        def on_signed(ok, result):
            if ok:
                name = result.first_name or "Kullanıcı"
                api_id = self.api_id.get().strip()
                api_hash = self.api_hash.get().strip()
                self._save_credentials(api_id, api_hash, phone)
                self.after(0, lambda: self._append_log(f"✅ Giriş başarılı: {name}"))
                self.after(0, lambda: self._set_logged_in(True, result))
            else:
                err = str(result)
                if "2FA_REQUIRED" in err:
                    self.after(0, lambda: messagebox.showinfo("2FA", "2FA şifresi girin ve tekrar deneyin!"))
                else:
                    self.after(0, lambda: messagebox.showerror("Giriş Hatası", err))
                self.after(0, lambda: self.btn_login.configure(state="normal", text="Giriş Yap"))

        self.scraper.sign_in(phone, code, self.phone_code_hash, password, on_signed)

    def _set_logged_in(self, val, me=None):
        self.is_logged_in = val
        if val:
            name = ""
            if me and hasattr(me, "first_name"):
                name = f" ({me.first_name or me.username or ''})"
            self.status_badge.configure(text=f"● Bağlandı{name}", text_color=SUCCESS)
            self.btn_groups.configure(state="normal")
            self.btn_scrape_now.configure(state="normal")
            self.btn_start_sched.configure(state="normal")
            self.btn_login.configure(state="disabled", text="✅ Giriş Yapıldı")
            self.btn_logout.pack(side="right", padx=(4, 20))
            self._load_groups()
        else:
            self.status_badge.configure(text="● Bağlı Değil", text_color=DANGER)
            self.btn_groups.configure(state="disabled")
            self.btn_scrape_now.configure(state="disabled")
            self.btn_start_sched.configure(state="disabled")
            self.btn_login.configure(state="normal", text="Giriş Yap")
            self.btn_connect.configure(state="normal", text="Bağlan & Kod Gönder")
            self.btn_logout.pack_forget()
        self.after(0, self._update_add_accounts_list)
    def _logout(self):
        if not messagebox.askyesno("Çıkış", "Oturumdan çıkmak istiyor musunuz?\nSession dosyası silinecek, tekrar giriş yapmanız gerekecek."):
            return
        self._append_log("🚪 Çıkış yapılıyor...")
        self._delete_credentials()

        def on_logout(ok, err):
            if not ok and err:
                self.after(0, lambda: self._append_log(f"⚠️ Çıkış hatası: {err}"))
            self.after(0, lambda: self._set_logged_in(False))
            self.after(0, lambda: self._append_log("✅ Başarıyla çıkış yapıldı."))

        self.scraper.logout(on_logout)
    def _build_add_members_tab(self, parent):
        container = ctk.CTkScrollableFrame(parent, fg_color="transparent", corner_radius=0)
        container.pack(fill="both", expand=True)

        ctk.CTkLabel(container, text="Kişileri Ekleme (Add to Group)", font=("Segoe UI", 16, "bold"), text_color=TEXT).pack(anchor="w", padx=20, pady=(20, 10))
        
        # 1. Target Group
        ctk.CTkLabel(container, text="Hedef Grup Seçimi:", font=("Segoe UI", 13, "bold"), text_color=MUTED).pack(anchor="w", padx=20, pady=(10, 5))
        self.target_group_var = ctk.StringVar()
        self.combo_target_group = ctk.CTkComboBox(container, variable=self.target_group_var, values=["Önce grupları yükleyin..."], width=300)
        self.combo_target_group.pack(anchor="w", padx=20, pady=5)
        
        # 2. Source Selection (Checkbox vs Group vs CSV)
        ctk.CTkLabel(container, text="Kaynak Seçimi:", font=("Segoe UI", 13, "bold"), text_color=MUTED).pack(anchor="w", padx=20, pady=(10, 5))
        self.source_type_var = ctk.StringVar(value="checkbox")
        
        source_frame = ctk.CTkFrame(container, fg_color="transparent")
        source_frame.pack(anchor="w", padx=20, pady=5)
        
        self.radio_checkbox = ctk.CTkRadioButton(source_frame, text="Üyeler Sekmesinden Seçilenler", variable=self.source_type_var, value="checkbox", command=self._on_source_type_changed)
        self.radio_checkbox.pack(side="left", padx=(0, 20))
        
        self.radio_group = ctk.CTkRadioButton(source_frame, text="Belirli Gruptan Çekilenlerin Tümü", variable=self.source_type_var, value="group", command=self._on_source_type_changed)
        self.radio_group.pack(side="left", padx=(0, 20))

        self.radio_csv = ctk.CTkRadioButton(source_frame, text="CSV Dosyasından Seç", variable=self.source_type_var, value="csv", command=self._on_source_type_changed)
        self.radio_csv.pack(side="left")
        
        # 3. Source Group Frame (Initially Hidden)
        self.source_group_frame = ctk.CTkFrame(container, fg_color="transparent")
        
        ctk.CTkLabel(self.source_group_frame, text="Kaynak Grup Seçimi:", font=("Segoe UI", 13, "bold"), text_color=MUTED).pack(anchor="w", pady=(10, 5))
        self.source_group_var = ctk.StringVar()
        self.combo_source_group = ctk.CTkComboBox(self.source_group_frame, variable=self.source_group_var, values=["Önce üyeleri yükleyin..."], width=300)
        self.combo_source_group.pack(anchor="w", pady=5)

        # 3b. Source CSV Frame (Initially Hidden)
        self.source_csv_frame = ctk.CTkFrame(container, fg_color="transparent")
        
        ctk.CTkLabel(self.source_csv_frame, text="Kaynak CSV Dosyası:", font=("Segoe UI", 13, "bold"), text_color=MUTED).pack(anchor="w", pady=(10, 5))
        csv_file_frame = ctk.CTkFrame(self.source_csv_frame, fg_color="transparent")
        csv_file_frame.pack(anchor="w", fill="x", pady=5)
        
        self.csv_path_var = ctk.StringVar()
        self.entry_csv_path = ctk.CTkEntry(csv_file_frame, textvariable=self.csv_path_var, placeholder_text="Dosya seçilmedi...", width=350, state="readonly", fg_color="#0d0f17", border_color=BORDER, text_color=TEXT)
        self.entry_csv_path.pack(side="left", padx=(0, 10))
        
        self.btn_select_csv = ctk.CTkButton(csv_file_frame, text="📂 Dosya Seç", fg_color=CARD2, hover_color=BORDER, font=("Segoe UI", 12), width=100, command=self._select_source_csv)
        self.btn_select_csv.pack(side="left")
        
        # 3c. Accounts Selection Frame
        self.accounts_label = ctk.CTkLabel(container, text="İşlemde Kullanılacak Hesaplar:", font=("Segoe UI", 13, "bold"), text_color=MUTED)
        self.accounts_label.pack(anchor="w", padx=20, pady=(10, 5))
        
        self.accounts_checkbox_frame = ctk.CTkScrollableFrame(container, height=100, width=450, fg_color=CARD, border_color=BORDER, border_width=1)
        self.accounts_checkbox_frame.pack(anchor="w", padx=20, pady=5)
        
        self.accounts_checkbox_vars = {}
        self._update_add_accounts_list()
 
        # 3d. Contacts Bypass Switch
        self.contacts_bypass_var = ctk.BooleanVar(value=True)
        self.switch_contacts_bypass = ctk.CTkSwitch(
            container, text="Rehbere Ekle-Sil Yöntemiyle Ekle (Çok Daha Güvenli)",
            variable=self.contacts_bypass_var,
            font=("Segoe UI", 12), text_color=TEXT,
            progress_color=SUCCESS, fg_color=CARD2
        )
        self.switch_contacts_bypass.pack(anchor="w", padx=20, pady=(10, 5))

        # 4. Settings Frame (for delay and daily limit side-by-side)
        settings_frame = ctk.CTkFrame(container, fg_color="transparent")
        settings_frame.pack(anchor="w", padx=20, pady=10)
        
        # Delay Setting
        delay_col = ctk.CTkFrame(settings_frame, fg_color="transparent")
        delay_col.pack(side="left", padx=(0, 20))
        ctk.CTkLabel(delay_col, text="Kişi Ekleme Gecikmesi (Saniye):", font=("Segoe UI", 13, "bold"), text_color=MUTED).pack(anchor="w", pady=(0, 5))
        self.entry_delay = ctk.CTkEntry(delay_col, width=150)
        self.entry_delay.insert(0, "60")
        self.entry_delay.pack(anchor="w")

        # Daily Cap Setting
        cap_col = ctk.CTkFrame(settings_frame, fg_color="transparent")
        cap_col.pack(side="left")
        ctk.CTkLabel(cap_col, text="Hesap Başı Günlük Limit (Kişi):", font=("Segoe UI", 13, "bold"), text_color=MUTED).pack(anchor="w", pady=(0, 5))
        self.entry_daily_cap = ctk.CTkEntry(cap_col, width=150)
        self.entry_daily_cap.insert(0, "20")
        self.entry_daily_cap.pack(anchor="w")

        btn_frame = ctk.CTkFrame(container, fg_color="transparent")
        btn_frame.pack(anchor="w", padx=20, pady=20)
        
        self.btn_start_add = ctk.CTkButton(btn_frame, text="▶ Ekleme İşlemini Başlat", fg_color=SUCCESS, text_color="#000", hover_color="#43c66e", font=("Segoe UI", 13, "bold"), command=self._start_add_members)
        self.btn_start_add.pack(side="left", padx=(0, 10))
        
        self.btn_stop_add = ctk.CTkButton(btn_frame, text="■ Durdur", fg_color=DANGER, hover_color="#c73b3e", font=("Segoe UI", 13, "bold"), command=self._stop_add_members, state="disabled")
        self.btn_stop_add.pack(side="left")

        ctk.CTkLabel(container, text="Not: Spam filtresine takılmamak için gecikmeyi yüksek tutun (Örn: 60-120s).\nÖnce 'Üyeler' sekmesinden kişileri seçebilir veya direkt gruptan gruba aktarabilirsiniz.", font=("Segoe UI", 11), text_color=WARN).pack(anchor="w", padx=20, pady=(20, 0))

    def _on_source_type_changed(self):
        val = self.source_type_var.get()
        if val == "group":
            self.source_csv_frame.pack_forget()
            self.source_group_frame.pack(anchor="w", padx=20, before=self.accounts_label)
            self._update_source_groups_combo()
        elif val == "csv":
            self.source_group_frame.pack_forget()
            self.source_csv_frame.pack(anchor="w", padx=20, before=self.accounts_label)
        else:
            self.source_group_frame.pack_forget()
            self.source_csv_frame.pack_forget()

    def _update_source_groups_combo(self):
        groups_list = get_all_source_groups()
        if groups_list:
            self.combo_source_group.configure(values=groups_list)
            if not self.source_group_var.get() or self.source_group_var.get() not in groups_list:
                self.source_group_var.set(groups_list[0])
        else:
            self.combo_source_group.configure(values=["Veritabanında grup bulunamadı..."])
            self.source_group_var.set("Veritabanında grup bulunamadı...")

    def _select_source_csv(self):
        path = filedialog.askopenfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")]
        )
        if path:
            self.csv_path_var.set(path)
            self._append_log(f"📂 CSV dosyası seçildi: {path}")

    def _on_member_checkbox_changed(self, uid, var):
        if var.get():
            self.selected_member_ids.add(uid)
        else:
            self.selected_member_ids.discard(uid)

    def _select_all_members(self):
        for m in self.filtered_members:
            self.selected_member_ids.add(m["user_id"])
        for uid, (var, m) in self.member_checkbox_vars.items():
            var.set(True)

    def _deselect_all_members(self):
        for m in self.filtered_members:
            self.selected_member_ids.discard(m["user_id"])
        for uid, (var, m) in self.member_checkbox_vars.items():
            var.set(False)

    def _get_selected_members(self):
        lookup = {m["user_id"]: m for m in self.all_members}
        selected = []
        for uid in self.selected_member_ids:
            if uid in lookup:
                selected.append(lookup[uid])
        return selected

    def _start_add_members(self):
        source_type = self.source_type_var.get()
        selected = []
        
        if source_type == "checkbox":
            selected = self._get_selected_members()
            if not selected:
                messagebox.showwarning("Uyarı", "Üyeler sekmesinden eklenecek kişileri seçin!")
                return
            src_desc = "Seçilen Kişiler"
        elif source_type == "group":
            src_group = self.source_group_var.get()
            if not src_group or src_group == "Veritabanında grup bulunamadı..." or src_group == "Önce üyeleri yükleyin...":
                messagebox.showwarning("Uyarı", "Lütfen geçerli bir kaynak grup seçin!")
                return
            
            selected = [dict(m) for m in get_members_by_group(src_group)]
            if not selected:
                messagebox.showwarning("Uyarı", f"'{src_group}' grubundan çekilmiş hiç üye bulunamadı!")
                return
            src_desc = f"Grup ({src_group})"
        else:
            # CSV Option
            import csv
            csv_path = self.csv_path_var.get()
            if not csv_path or not os.path.exists(csv_path):
                messagebox.showwarning("Uyarı", "Lütfen geçerli bir CSV dosyası seçin!")
                return
            
            try:
                # Detect delimiter
                with open(csv_path, "r", encoding="utf-8") as f:
                    first_line = f.readline()
                    delim = ";" if ";" in first_line else ","
                    f.seek(0)
                    
                    reader = csv.DictReader(f, delimiter=delim)
                    for row in reader:
                        # Extract user_id
                        user_id_str = row.get("user_id") or row.get("User ID")
                        if not user_id_str:
                            continue
                        try:
                            user_id = int(user_id_str)
                        except ValueError:
                            continue
                        
                        username = row.get("username") or row.get("Username") or ""
                        first_name = row.get("first_name") or row.get("Ad Soyad") or ""
                        last_name = row.get("last_name") or ""
                        
                        selected.append({
                            "user_id": user_id,
                            "username": username.replace("@", "").strip() if username else "",
                            "first_name": first_name,
                            "last_name": last_name
                        })
            except Exception as e:
                messagebox.showerror("Hata", f"CSV dosyası okunurken hata oluştu:\n{e}")
                return
                
            if not selected:
                messagebox.showwarning("Uyarı", "Seçilen CSV dosyasından geçerli üye okunamadı!")
                return
            src_desc = f"CSV Dosyası ({os.path.basename(csv_path)})"
            
        target_name = self.target_group_var.get()
        target_entity = None
        target_id = None
        for g in self.groups_data:
            if g["name"] == target_name:
                target_entity = g["entity"]
                target_id = g["id"]
                break
                
        if not target_entity:
            messagebox.showwarning("Uyarı", "Lütfen geçerli bir hedef grup seçin!")
            return
            
        try:
            delay = int(self.entry_delay.get())
        except ValueError:
            messagebox.showerror("Hata", "Gecikme süresi sayısal olmalıdır!")
            return

        try:
            daily_cap = int(self.entry_daily_cap.get())
            if daily_cap <= 0:
                raise ValueError()
        except ValueError:
            messagebox.showerror("Hata", "Günlük limit pozitif bir sayı olmalıdır!")
            return
            
        # Collect selected accounts
        selected_phones = []
        for phone, var in self.accounts_checkbox_vars.items():
            if var.get():
                selected_phones.append(phone)
                
        if not selected_phones:
            messagebox.showwarning("Uyarı", "Lütfen ekleme işleminde kullanılacak en az bir hesap seçin!")
            return
            
        use_contacts_bypass = self.contacts_bypass_var.get()

        self.btn_start_add.configure(state="disabled")
        self.btn_stop_add.configure(state="normal")
        self._append_log(f"➕ Üye ekleme başlatılıyor... Hedef: {target_name}, Kaynak: {src_desc}, Kişi sayısı: {len(selected)}")
        
        self.scraper.add_members_to_group(
            target_entity, target_id, target_name, selected,
            delay_seconds=delay, selected_phones=selected_phones,
            use_contacts_bypass=use_contacts_bypass,
            daily_cap=daily_cap
        )

    def _stop_add_members(self):
        self.scraper.stop_adding_members()
        self.btn_start_add.configure(state="normal")
        self.btn_stop_add.configure(state="disabled")

    def _load_groups(self):
        self._append_log("Gruplar yükleniyor...")
        def on_groups(ok, result):
            if ok:
                self.groups_data = result
                self.after(0, self._render_groups)
            else:
                self.after(0, lambda: messagebox.showerror("Hata", str(result)))
        self.scraper.get_dialogs(on_groups)

    def _render_groups(self):
        for w in self.groups_scroll.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass
        self.group_vars = {}
        self._append_log(f"✅ {len(self.groups_data)} grup/kanal bulundu")
        
        target_group_names = [str(g["name"] or g["id"]) for g in self.groups_data if g.get("name")]
        if target_group_names:
            self.combo_target_group.configure(values=target_group_names)
            self.target_group_var.set(target_group_names[0])
            
        for g in self.groups_data:
            try:
                name = str(g.get("name") or f"Grup ({g.get('id')})")
                var = ctk.BooleanVar(value=False)
                row = ctk.CTkFrame(self.groups_scroll, fg_color=CARD2, corner_radius=8, height=44)
                row.pack(fill="x", pady=3, padx=4)
                row.pack_propagate(False)
                cb = ctk.CTkCheckBox(row, text=name, variable=var,
                                      font=("Segoe UI", 13), text_color=TEXT,
                                      checkbox_width=20, checkbox_height=20,
                                      fg_color=ACCENT, hover_color=ACCENT2,
                                      border_color=BORDER)
                cb.pack(side="left", padx=12, pady=10)
                icon = "📢" if g.get("is_channel") else "👥"
                ctk.CTkLabel(row, text=icon, font=("Segoe UI", 16)).pack(side="right", padx=12)
                self.group_vars[g["id"]] = (var, g)
            except Exception as e:
                self._append_log(f"⚠️ Grup render hatası: {e}")

    def _get_selected_groups(self):
        return [g for gid, (var, g) in self.group_vars.items() if var.get()]

    def _select_all(self):
        for gid, (var, g) in self.group_vars.items():
            var.set(True)

    def _deselect_all(self):
        for gid, (var, g) in self.group_vars.items():
            var.set(False)
    def _scrape_now(self):
        selected = self._get_selected_groups()
        if not selected:
            messagebox.showwarning("Uyarı", "En az bir grup seçin!")
            return
        self._append_log(f"⚡ Manuel tarama başlatıldı ({len(selected)} grup)")
        self.scraper.scrape_now(selected)

    def _start_scheduler(self):
        selected = self._get_selected_groups()
        if not selected:
            messagebox.showwarning("Uyarı", "En az bir grup seçin!")
            return
        try:
            interval = float(self.interval_var.get())
            if interval <= 0:
                raise ValueError()
        except ValueError:
            messagebox.showerror("Hata", "Geçerli bir süre girin (saat)!")
            return
        self.scraper.start_scheduler(selected, interval)
        self.btn_start_sched.configure(state="disabled")
        self.btn_stop_sched.configure(state="normal")
        self.status_badge.configure(text="⏰ Zamanlayıcı Aktif", text_color=WARN)

    def _stop_scheduler(self):
        self.scraper.stop_scheduler()
        self.btn_start_sched.configure(state="normal")
        self.btn_stop_sched.configure(state="disabled")
        self.status_badge.configure(text="● Bağlandı", text_color=SUCCESS)
    def _refresh_stats(self):
        total = get_member_count()
        self.lbl_members.configure(text=f"Toplam Üye: {total:,}")

    def _load_members(self):
        self.all_members = [dict(m) for m in get_unique_members()]
        
        # Populate source group filter combobox values
        groups_list = ["Tümü"] + get_all_source_groups()
        self.combo_filter_group.configure(values=groups_list)
        
        self.members_current_page = 0
        self._filter_and_render_members()
        self._refresh_stats()
        self._update_source_groups_combo()

    def _filter_members(self):
        self.members_current_page = 0
        self._filter_and_render_members()

    def _prev_members_page(self):
        if self.members_current_page > 0:
            self.members_current_page -= 1
            self._filter_and_render_members()

    def _next_members_page(self):
        total_filtered = len(self.filtered_members)
        max_pages = (total_filtered + self.members_page_size - 1) // self.members_page_size
        if self.members_current_page < max_pages - 1:
            self.members_current_page += 1
            self._filter_and_render_members()

    def _filter_and_render_members(self):
        members = list(self.all_members)
        
        # 1. Search Query filter
        q = self.search_var.get().strip().lower()
        if q:
            filtered = []
            for m in members:
                uid = str(m.get("user_id") or "")
                username = (m.get("username") or "").lower()
                first = (m.get("first_name") or "").lower()
                last = (m.get("last_name") or "").lower()
                fullname = f"{first} {last}".strip()
                if q in uid or q in username or q in first or q in last or q in fullname:
                    filtered.append(m)
            members = filtered
            
        # 2. Source Group filter
        grp = self.filter_group_var.get()
        if grp and grp != "Tümü":
            filtered = []
            for m in members:
                src_grps_str = m.get("source_groups") or ""
                src_grps = [g.strip() for g in src_grps_str.split(",") if g.strip()]
                if grp in src_grps:
                    filtered.append(m)
            members = filtered
            
        # 3. Source Type filter
        t = self.filter_type_var.get()
        if t and t != "Tümü":
            members = [m for m in members if m.get("source_type") == t]
            
        # 4. Has Username filter
        if self.filter_username_var.get():
            members = [m for m in members if m.get("username")]
            
        self.filtered_members = members
        self._sort_filtered_members()
        
        total_filtered = len(self.filtered_members)
        page_size = self.members_page_size
        max_pages = max(1, (total_filtered + page_size - 1) // page_size)
        
        if self.members_current_page >= max_pages:
            self.members_current_page = max_pages - 1
        if self.members_current_page < 0:
            self.members_current_page = 0
            
        self.lbl_page_info.configure(text=f"Sayfa {self.members_current_page + 1} / {max_pages} (Toplam {total_filtered:,} Üye)")
        
        if self.members_current_page == 0:
            self.btn_prev_page.configure(state="disabled", fg_color=CARD2)
        else:
            self.btn_prev_page.configure(state="normal", fg_color=CARD)
            
        if self.members_current_page >= max_pages - 1:
            self.btn_next_page.configure(state="disabled", fg_color=CARD2)
        else:
            self.btn_next_page.configure(state="normal", fg_color=CARD)
            
        offset = self.members_current_page * page_size
        sliced_members = self.filtered_members[offset : offset + page_size]
        
        for w in self.members_scroll.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass
                
        self._render_member_rows(sliced_members, offset)

    def _on_header_click(self, col):
        if self.sort_column == col:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = col
            self.sort_reverse = False

        for c, lbl in self.header_labels.items():
            if c == col:
                lbl.configure(text=c + (" ↓" if self.sort_reverse else " ↑"), text_color=SUCCESS)
            else:
                lbl.configure(text=c + " ↕", text_color=MUTED)

        self._filter_and_render_members()

    def _sort_filtered_members(self):
        col = self.sort_column
        if not col:
            return

        def get_val(m):
            if col == "User ID":
                try:
                    return int(m.get("user_id") or 0)
                except ValueError:
                    return 0
            elif col == "Username":
                return (m.get("username") or "").lower()
            elif col == "Ad Soyad":
                fn = m.get("first_name") or ""
                ln = m.get("last_name") or ""
                return f"{fn} {ln}".strip().lower()
            elif col == "Gruplar":
                return (m.get("source_groups") or "").lower()
            elif col == "Tür":
                return (m.get("source_type") or "").lower()
            elif col == "Tarih":
                return (m.get("scraped_at") or "").lower()
            return ""

        self.filtered_members.sort(key=get_val, reverse=self.sort_reverse)

    def _render_member_rows(self, members, offset=0):
        type_colors = {"member_list": SUCCESS, "message_scan": WARN, "realtime": ACCENT2}
        self.member_checkbox_vars.clear()
        for i, m in enumerate(members):
            bg = CARD2 if i % 2 == 0 else "#161b2a"
            row = ctk.CTkFrame(self.members_scroll, fg_color=bg, corner_radius=4, height=30)
            row.pack(fill="x", pady=1)
            row.pack_propagate(False)
            
            var = ctk.BooleanVar(value=(m["user_id"] in self.selected_member_ids))
            cb = ctk.CTkCheckBox(row, text="", variable=var, width=20, height=20,
                                 fg_color=ACCENT, hover_color=ACCENT2, border_color=BORDER,
                                 command=lambda uid=m["user_id"], v=var: self._on_member_checkbox_changed(uid, v))
            cb.pack(side="left", padx=(8, 4))
            self.member_checkbox_vars[m["user_id"]] = (var, m)

            src_type = m["source_type"] or "message_scan"
            clr = type_colors.get(src_type, TEXT)
            groups_str = (m["source_groups"] or "—")[:35]
            fullname = f"{m['first_name'] or ''} {m['last_name'] or ''}".strip() or "—"
            for val, w in [
                (str(offset + i + 1), 44),
                (str(m["user_id"]), 110),
                (f"@{m['username']}" if m["username"] else "—", 120),
                (fullname[:22], 150),
                (groups_str, 200),
                (src_type, 110),
                ((m["scraped_at"] or "")[:16], 140),
            ]:
                c = clr if val == src_type else TEXT
                ctk.CTkLabel(row, text=val, font=("Segoe UI", 11),
                             text_color=c, width=w, anchor="w").pack(side="left", padx=4)
        if not members:
            ctk.CTkLabel(self.members_scroll, text="Arama kriterlerine uygun üye bulunamadı.",
                         font=("Segoe UI", 13), text_color=MUTED).pack(pady=40)

    def _export_csv(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile="tg_members.csv"
        )
        if path:
            count = export_to_csv(path)
            self._append_log(f"📥 {count} kayıt CSV olarak dışa aktarıldı: {path}")
            messagebox.showinfo("Başarılı", f"{count} kayıt dışa aktarıldı!\n{path}")

    def on_close(self):
        self.scraper.disconnect()
        self.destroy()


if __name__ == "__main__":
    app = App()
    app.protocol("WM_DELETE_WINDOW", app.on_close)
    app.after(100, app._refresh_stats)
    app.mainloop()
