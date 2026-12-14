"""Antarmuka grafis (Tkinter) untuk aplikasi ISBN.

Fitur:
- periksa ISBN, hitung check digit, konversi ISBN-10 dan ISBN-13
- cari data buku lewat internet (judul, penulis, penerbit, deskripsi, cover)
- koleksi buku dengan cover yang tersimpan di komputer

Latar jendela (assets/latar.png) bernuansa pink soft dengan dua kartu terang:
kartu kiri berisi tab input, kartu kanan menampilkan cover dan info buku.

Cover berformat JPEG, sehingga butuh Pillow:  pip install pillow
Tanpa Pillow aplikasi tetap jalan, hanya covernya yang tidak tampil.

Jalankan: python gui.py
"""

import io
import os
import queue
import threading
import traceback
import tkinter as tk
from tkinter import messagebox, ttk

import isbn_core
import katalog
import storage

try:
    from PIL import Image, ImageTk

    ADA_PILLOW = True
except ImportError:  # pragma: no cover
    ADA_PILLOW = False

FOLDER = os.path.dirname(os.path.abspath(__file__))
BERKAS_LATAR = os.path.join(FOLDER, "assets", "latar.png")

LEBAR, TINGGI = 1100, 680
CONTOH_ISBN = "9786024246945"  # Laut Bercerita, Leila S. Chudori

# Palet warna selaras dengan latar
KARTU = "#fffafc"
KOLOM = "#fdeaf1"
TEKS = "#5a3a48"
REDUP = "#9b7887"
AKSEN = "#e48aaf"
AKSEN_TERANG = "#c25d87"
TOMBOL = "#e48aaf"
TOMBOL_TERANG = "#d9769f"
OK = "#2f9a68"
SALAH = "#d64a5c"
GARIS = "#f3d3df"

UKURAN_COVER = (170, 255)


class Aplikasi(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Pengelola ISBN")
        self.resizable(False, False)
        x = max(0, (self.winfo_screenwidth() - LEBAR) // 2)
        y = max(0, (self.winfo_screenheight() - TINGGI) // 2 - 20)
        self.geometry(f"{LEBAR}x{TINGGI}+{x}+{y}")

        self._token = 0              # menandai pencarian terbaru, hasil lama diabaikan
        self._antrean = queue.Queue()  # hasil dari thread latar belakang
        self._foto_cover = None      # referensi PhotoImage agar tidak dihapus Python
        self._buku_terakhir = None   # hasil pencarian terakhir di tab Periksa

        self._pasang_gaya()
        self._pasang_latar()
        self._bangun_kartu_kiri()
        self._bangun_kartu_kanan()
        self.muat_koleksi()
        self.tampilkan_kosong("Masukkan ISBN untuk melihat cover dan info buku.")
        self.after(100, self._kuras_antrean)

    # ---------- Gaya & latar ----------
    def _pasang_gaya(self):
        s = ttk.Style(self)
        s.theme_use("clam")

        s.configure(".", background=KARTU, foreground=TEKS, fieldbackground=KOLOM)
        s.configure("TFrame", background=KARTU)
        s.configure("TLabel", background=KARTU, foreground=TEKS)
        s.configure("Redup.TLabel", foreground=REDUP)
        s.configure("Tebal.TLabel", font=("TkDefaultFont", 11, "bold"))
        s.configure("Judul.TLabel", font=("TkDefaultFont", 13, "bold"), foreground=TEKS)

        # Notebook tanpa garis tepi terang, dan tab terpilih tidak "melompat" lebih tinggi
        s.configure(
            "TNotebook", background=KARTU, borderwidth=0, tabmargins=(0, 0, 0, 0),
            bordercolor=GARIS, lightcolor=KARTU, darkcolor=KARTU,
        )
        s.configure(
            "TNotebook.Tab", background=KOLOM, foreground=REDUP, padding=(16, 8), borderwidth=0,
            bordercolor=KARTU, lightcolor=KOLOM, darkcolor=KOLOM,
        )
        s.map(
            "TNotebook.Tab",
            background=[("selected", TOMBOL), ("active", "#f9d6e3")],
            foreground=[("selected", "#ffffff"), ("active", TEKS)],
            lightcolor=[("selected", TOMBOL)],
            darkcolor=[("selected", TOMBOL)],
            expand=[("selected", (0, 0, 0, 0))],
            padding=[("selected", (16, 8))],
        )
        s.configure("Kecil.TLabel", foreground=REDUP, font=("TkDefaultFont", 9))

        s.configure(
            "TEntry", fieldbackground=KOLOM, foreground=TEKS, insertcolor=TEKS,
            bordercolor="#efc3d4", lightcolor="#efc3d4", darkcolor="#efc3d4", padding=4,
        )
        s.map("TEntry", bordercolor=[("focus", AKSEN)], lightcolor=[("focus", AKSEN)])

        s.configure("TButton", background=TOMBOL, foreground="#ffffff", padding=(12, 5), borderwidth=0)
        s.map(
            "TButton",
            background=[("disabled", "#f6dbe5"), ("active", TOMBOL_TERANG)],
            foreground=[("disabled", "#c4a3b1")],
        )
        s.configure("Bahaya.TButton", background="#d9667a")
        s.map("Bahaya.TButton", background=[("active", "#c9566b")])
        s.configure("Samar.TButton", background="#fbe1ea", foreground=AKSEN_TERANG)
        s.map("Samar.TButton", background=[("active", "#f7cfdd")])

        s.configure(
            "Treeview", background=KOLOM, fieldbackground=KOLOM, foreground=TEKS,
            rowheight=24, borderwidth=0, bordercolor=GARIS, lightcolor=KOLOM, darkcolor=KOLOM,
        )
        s.map("Treeview", background=[("selected", TOMBOL)], foreground=[("selected", "#ffffff")])
        s.configure(
            "Treeview.Heading", background="#f7cfdd", foreground=AKSEN_TERANG, relief="flat",
            bordercolor=GARIS, lightcolor="#f7cfdd", darkcolor="#f7cfdd",
        )
        s.configure("Vertical.TScrollbar", background=KOLOM, troughcolor=KARTU, bordercolor=KARTU, arrowcolor=REDUP)
        s.map("Treeview.Heading", background=[("active", "#f2bfd2")])

    def _pasang_latar(self):
        self.kanvas = tk.Canvas(self, width=LEBAR, height=TINGGI, highlightthickness=0, bg="#fdeef3")
        self.kanvas.pack(fill="both", expand=True)
        try:
            self.latar = tk.PhotoImage(file=BERKAS_LATAR)
            self.kanvas.create_image(0, 0, image=self.latar, anchor="nw")
        except tk.TclError:
            pass  # gambar tidak ditemukan: pakai warna polos

        # Judul dengan bayangan pink lembut
        for dx, dy, warna in [(2, 2, "#f6c2d6"), (0, 0, "#b14f78")]:
            self.kanvas.create_text(
                44 + dx, 44 + dy, text="Pengelola ISBN", anchor="w",
                font=("TkDefaultFont", 28, "bold"), fill=warna,
            )
        subjudul = "Periksa ISBN, temukan bukunya, lihat covernya"
        self.kanvas.create_text(46, 92, text=subjudul, anchor="w", font=("TkDefaultFont", 12, "bold"), fill="#8a5a6e")

    # ---------- Kartu kiri: tab input ----------
    def _bangun_kartu_kiri(self):
        kiri = tk.Frame(self.kanvas, bg=KARTU)
        self.kanvas.create_window(46, 154, anchor="nw", width=528, height=484, window=kiri)

        notebook = ttk.Notebook(kiri)
        notebook.pack(fill="both", expand=True)
        self.tab_periksa = ttk.Frame(notebook, padding=(4, 16))
        self.tab_digit = ttk.Frame(notebook, padding=(4, 16))
        self.tab_koleksi = ttk.Frame(notebook, padding=(4, 12))
        notebook.add(self.tab_periksa, text="Periksa & Cari Buku")
        notebook.add(self.tab_digit, text="Check Digit")
        notebook.add(self.tab_koleksi, text="Koleksi Buku")

        self._bangun_tab_periksa()
        self._bangun_tab_digit()
        self._bangun_tab_koleksi()

    # ----- Tab 1: periksa, konversi, cari buku -----
    def _bangun_tab_periksa(self):
        f = self.tab_periksa
        ttk.Label(f, text="Masukkan ISBN (boleh pakai tanda hubung):").pack(anchor="w")
        baris = ttk.Frame(f)
        baris.pack(fill="x", pady=8)
        self.var_isbn = tk.StringVar()
        entri = ttk.Entry(baris, textvariable=self.var_isbn, width=30)
        entri.pack(side="left")
        entri.bind("<Return>", lambda e: self.aksi_periksa())
        ttk.Button(baris, text="Periksa & Cari", command=self.aksi_periksa).pack(side="left", padx=(10, 0))
        ttk.Button(baris, text="Contoh", style="Samar.TButton", command=self.aksi_contoh).pack(
            side="left", padx=(8, 0)
        )

        self.var_status = tk.StringVar()
        self.lbl_status = ttk.Label(f, textvariable=self.var_status, style="Tebal.TLabel", wraplength=490)
        self.lbl_status.pack(anchor="w", pady=(16, 8))

        self.var_isbn10 = tk.StringVar(value="ISBN-10 : -")
        self.var_isbn13 = tk.StringVar(value="ISBN-13 : -")
        ttk.Label(f, textvariable=self.var_isbn10).pack(anchor="w")
        ttk.Label(f, textvariable=self.var_isbn13).pack(anchor="w")

        # Langkah perhitungan (digit x bobot, lalu total mod 10 / mod 11)
        ttk.Label(f, text="Langkah perhitungan", style="Tebal.TLabel").pack(anchor="w", pady=(16, 4))
        self.kotak_langkah = tk.Frame(f, bg=KOLOM, padx=8, pady=8)
        self.kotak_langkah.pack(fill="x")
        self.var_rumus = tk.StringVar()
        self.lbl_rumus = ttk.Label(f, textvariable=self.var_rumus, wraplength=490)
        self.lbl_rumus.pack(anchor="w", pady=(6, 0))
        self.tampilkan_langkah(None)

        bawah = ttk.Frame(f)
        bawah.pack(fill="x", side="bottom")
        self.btn_simpan = ttk.Button(
            bawah, text="Simpan ke koleksi", command=self.aksi_simpan_hasil, state="disabled"
        )
        self.btn_simpan.pack(side="left")
        ttk.Label(
            bawah, text="Data & cover buku butuh internet.", style="Redup.TLabel"
        ).pack(side="left", padx=(12, 0))

    def tampilkan_langkah(self, rincian):
        """Isi kotak langkah: baris Digit, Bobot, dan Hasil untuk setiap posisi."""
        for anak in self.kotak_langkah.winfo_children():
            anak.destroy()
        if not rincian:
            tk.Label(
                self.kotak_langkah, text="Tabel digit × bobot muncul setelah ISBN diperiksa.",
                bg=KOLOM, fg=REDUP, anchor="w",
            ).grid(row=0, column=0, sticky="w")
            self.var_rumus.set("")
            return
        for r, judul in enumerate(("Digit", "Bobot", "Hasil")):
            tk.Label(self.kotak_langkah, text=judul, bg=KOLOM, fg=AKSEN_TERANG, anchor="w",
                     font=("TkDefaultFont", 9, "bold")).grid(row=r, column=0, sticky="w", padx=(0, 6))
        for c, baris in enumerate(rincian["baris"], start=1):
            for r, kunci in enumerate(("digit", "bobot", "hasil")):
                tk.Label(self.kotak_langkah, text=str(baris[kunci]), bg=KOLOM,
                         fg=TEKS if r != 2 else AKSEN_TERANG, width=3,
                         font=("TkDefaultFont", 9, "bold" if r == 2 else "normal")).grid(row=r, column=c)
        valid = rincian["sisa"] == 0
        self.var_rumus.set(
            f"Total = {rincian['total']}   →   {rincian['total']} mod {rincian['modulus']} = {rincian['sisa']}"
            + ("   →   habis dibagi, ISBN valid" if valid else "   →   tidak habis dibagi, ISBN tidak valid")
        )
        self.lbl_rumus.configure(foreground=OK if valid else SALAH)

    def aksi_contoh(self):
        self.var_isbn.set(CONTOH_ISBN)
        self.aksi_periksa()

    def aksi_periksa(self):
        hasil = isbn_core.periksa(self.var_isbn.get())
        self.tampilkan_langkah(isbn_core.langkah_perhitungan(hasil["bersih"]))
        self._token += 1
        token = self._token
        self._buku_terakhir = None
        self.btn_simpan.configure(state="disabled")

        if not hasil["valid"]:
            self.var_status.set(hasil["pesan"])
            self.lbl_status.configure(foreground=SALAH)
            self.var_isbn10.set("ISBN-10 : -")
            self.var_isbn13.set("ISBN-13 : -")
            self.tampilkan_kosong("ISBN tidak valid, jadi buku tidak dicari.")
            return

        k = isbn_core.konversi(hasil["bersih"])
        self.var_isbn10.set(f"ISBN-10 : {k['isbn10'] or '(tidak ada padanan)'}")
        self.var_isbn13.set(f"ISBN-13 : {k['isbn13']}")
        self.var_status.set(f"{hasil['pesan']} Sedang mencari data buku...")
        self.lbl_status.configure(foreground=AKSEN_TERANG)
        self.tampilkan_kosong("Mencari data buku...")

        isbn13 = k["isbn13"]
        self._jalankan_latar(
            lambda: self._ambil_data_dan_cover(isbn13),
            lambda hasil_cari: self._setelah_cari(token, isbn13, hasil_cari),
            lambda galat: self._galat_cari(token, galat),
        )

    def _setelah_cari(self, token, isbn13, hasil_cari):
        if token != self._token:
            return  # sudah ada pencarian yang lebih baru
        info, cover = hasil_cari
        if not info:
            self.var_status.set("ISBN valid, tetapi buku tidak ditemukan di katalog online.")
            self.lbl_status.configure(foreground=SALAH)
            self.tampilkan_kosong("Buku tidak ditemukan di Google Books maupun Open Library.")
            return
        self._buku_terakhir = (isbn13, info)
        self.var_status.set(f"ISBN valid. Buku ditemukan di {info['sumber']}.")
        self.lbl_status.configure(foreground=OK)
        self.tampilkan_buku(info, cover)
        self.btn_simpan.configure(state="normal")

    def _galat_cari(self, token, galat):
        if token != self._token:
            return
        self.var_status.set(f"ISBN valid, tetapi data buku gagal diambil: {galat}")
        self.lbl_status.configure(foreground=SALAH)
        self.tampilkan_kosong("Data buku tidak bisa diambil.")

    def aksi_simpan_hasil(self):
        if not self._buku_terakhir:
            return
        isbn13, info = self._buku_terakhir
        try:
            storage.tambah(isbn13, info["judul"], info["penulis"], info["tahun"], info["penerbit"])
        except ValueError as e:
            messagebox.showerror("Gagal menyimpan", str(e))
            return
        self.muat_koleksi()
        messagebox.showinfo("Tersimpan", f"'{info['judul']}' ditambahkan ke koleksi.")

    # ----- Tab 2: check digit -----
    def _bangun_tab_digit(self):
        f = self.tab_digit
        ttk.Label(f, text="Masukkan 9 digit (ISBN-10) atau 12 digit (ISBN-13) pertama:").pack(anchor="w")
        baris = ttk.Frame(f)
        baris.pack(fill="x", pady=8)
        self.var_tanpa_check = tk.StringVar()
        entri = ttk.Entry(baris, textvariable=self.var_tanpa_check, width=30)
        entri.pack(side="left")
        entri.bind("<Return>", lambda e: self.aksi_check_digit())
        ttk.Button(baris, text="Hitung", command=self.aksi_check_digit).pack(side="left", padx=(10, 0))
        self.var_hasil_digit = tk.StringVar()
        self.lbl_digit = ttk.Label(f, textvariable=self.var_hasil_digit, style="Tebal.TLabel", wraplength=490)
        self.lbl_digit.pack(anchor="w", pady=(18, 6))
        self.var_rincian_digit = tk.StringVar()
        ttk.Label(f, textvariable=self.var_rincian_digit, wraplength=490, justify="left").pack(anchor="w")

        ttk.Label(f, text="Rumus", style="Tebal.TLabel").pack(anchor="w", pady=(22, 4))
        rumus = tk.Frame(f, bg=KOLOM, padx=12, pady=10)
        rumus.pack(fill="x")
        for teks in (
            "ISBN-10 : bobot 10, 9, ..., 2  →  check digit = (11 − total mod 11) mod 11  (10 ditulis X)",
            "ISBN-13 : bobot 1, 3, 1, 3, ...  →  check digit = (10 − total mod 10) mod 10",
        ):
            tk.Label(rumus, text=teks, bg=KOLOM, fg=TEKS, anchor="w", justify="left", wraplength=470).pack(anchor="w", pady=2)

    def aksi_check_digit(self):
        try:
            r = isbn_core.rincian_check_digit(self.var_tanpa_check.get())
            lengkap = isbn_core.bersihkan(self.var_tanpa_check.get()) + r["digit"]
            self.var_hasil_digit.set(f"Check digit: {r['digit']}   →   ISBN lengkap: {isbn_core.format_ringkas(lengkap)}")
            self.lbl_digit.configure(foreground=OK)
            self.var_rincian_digit.set(
                f"Total digit × bobot ({r['bobot']}) = {r['total']}\n{r['rumus']} = {r['digit']}"
            )
        except ValueError as e:
            self.var_hasil_digit.set(str(e))
            self.lbl_digit.configure(foreground=SALAH)
            self.var_rincian_digit.set("")

    # ----- Tab 3: koleksi -----
    def _bangun_tab_koleksi(self):
        f = self.tab_koleksi

        form = ttk.Frame(f)
        form.pack(fill="x")
        form.columnconfigure(0, weight=2)
        form.columnconfigure(1, weight=3)
        self.var_k_isbn = tk.StringVar()
        self.var_k_judul = tk.StringVar()
        self.var_k_penulis = tk.StringVar()
        self.var_k_penerbit = tk.StringVar()
        self.var_k_tahun = tk.StringVar()

        ttk.Label(form, text="ISBN").grid(row=0, column=0, sticky="w")
        ttk.Label(form, text="Judul").grid(row=0, column=1, sticky="w", padx=(10, 0))
        ttk.Entry(form, textvariable=self.var_k_isbn, width=10).grid(row=1, column=0, sticky="ew")
        ttk.Entry(form, textvariable=self.var_k_judul, width=10).grid(row=1, column=1, sticky="ew", padx=(10, 0))

        ttk.Label(form, text="Penulis").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Label(form, text="Penerbit").grid(row=2, column=1, sticky="w", padx=(10, 0), pady=(6, 0))
        ttk.Entry(form, textvariable=self.var_k_penulis, width=10).grid(row=3, column=0, sticky="ew")
        ttk.Entry(form, textvariable=self.var_k_penerbit, width=10).grid(row=3, column=1, sticky="ew", padx=(10, 0))

        baris = ttk.Frame(form)
        baris.grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(baris, text="Tahun").pack(side="left")
        ttk.Entry(baris, textvariable=self.var_k_tahun, width=6).pack(side="left", padx=(6, 14))
        ttk.Button(baris, text="Isi otomatis dari ISBN", style="Samar.TButton", command=self.aksi_isi_otomatis).pack(
            side="left"
        )
        ttk.Button(baris, text="Tambah", command=self.aksi_tambah).pack(side="left", padx=(10, 0))

        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(12, 6))
        ttk.Label(bar, text="Cari:").pack(side="left")
        self.var_cari = tk.StringVar()
        entri = ttk.Entry(bar, textvariable=self.var_cari, width=24)
        entri.pack(side="left", padx=8)
        entri.bind("<KeyRelease>", lambda e: self.muat_koleksi())
        ttk.Button(bar, text="Hapus terpilih", style="Bahaya.TButton", command=self.aksi_hapus).pack(side="right")

        self.tabel = ttk.Treeview(f, columns=("isbn", "judul", "penulis", "tahun"), show="headings", height=5)
        for kode, teks, lebar, lentur in [
            ("isbn", "ISBN-13", 142, False),
            ("judul", "Judul", 160, True),
            ("penulis", "Penulis", 104, True),
            ("tahun", "Tahun", 56, False),
        ]:
            self.tabel.heading(kode, text=teks, anchor="w")
            self.tabel.column(kode, width=lebar, minwidth=lebar if not lentur else 60, anchor="w", stretch=lentur)
        self.tabel.pack(fill="x")
        self.tabel.bind("<<TreeviewSelect>>", lambda e: self.aksi_pilih_buku())

        self.var_info = tk.StringVar()
        ttk.Label(f, textvariable=self.var_info, style="Redup.TLabel").pack(anchor="w", pady=(6, 0))

    def muat_koleksi(self):
        for baris in self.tabel.get_children():
            self.tabel.delete(baris)
        kata = self.var_cari.get().strip()
        daftar = storage.cari(kata) if kata else storage.semua()
        for b in daftar:
            # iid = ISBN-13 polos, supaya mudah dipakai saat memilih atau menghapus
            self.tabel.insert(
                "", "end", iid=b["isbn13"],
                values=(isbn_core.format_ringkas(b["isbn13"]), b["judul"], b["penulis"], b["tahun"]),
            )
        s = storage.statistik()
        self.var_info.set(f"Total koleksi: {s['jumlah_buku']} buku, {s['jumlah_penulis']} penulis")

    def aksi_tambah(self):
        try:
            storage.tambah(
                self.var_k_isbn.get(),
                self.var_k_judul.get(),
                self.var_k_penulis.get(),
                self.var_k_tahun.get(),
                self.var_k_penerbit.get(),
            )
        except ValueError as e:
            messagebox.showerror("Gagal menambah", str(e))
            return
        for var in (self.var_k_isbn, self.var_k_judul, self.var_k_penulis, self.var_k_penerbit, self.var_k_tahun):
            var.set("")
        self.muat_koleksi()

    def aksi_isi_otomatis(self):
        hasil = isbn_core.periksa(self.var_k_isbn.get())
        if not hasil["valid"]:
            messagebox.showerror("ISBN belum benar", hasil["pesan"])
            return
        isbn13 = isbn_core.ke_isbn13(hasil["bersih"])
        self._token += 1
        token = self._token
        self.tampilkan_kosong("Mencari data buku...")
        self._jalankan_latar(
            lambda: self._ambil_data_dan_cover(isbn13),
            lambda hasil_cari: self._setelah_isi_otomatis(token, hasil_cari),
            lambda galat: self._galat_isi_otomatis(token, galat),
        )

    def _setelah_isi_otomatis(self, token, hasil_cari):
        if token != self._token:
            return
        info, cover = hasil_cari
        if not info:
            self.tampilkan_kosong("Buku tidak ditemukan. Isi data secara manual.")
            return
        self.var_k_judul.set(info["judul"])
        self.var_k_penulis.set(info["penulis"])
        self.var_k_penerbit.set(info["penerbit"])
        self.var_k_tahun.set(info["tahun"])
        self.tampilkan_buku(info, cover)

    def _galat_isi_otomatis(self, token, galat):
        if token != self._token:
            return
        self.tampilkan_kosong("Data buku tidak bisa diambil.")
        messagebox.showwarning("Isi otomatis gagal", str(galat))

    def aksi_pilih_buku(self):
        terpilih = self.tabel.selection()
        if not terpilih:
            return
        isbn13 = terpilih[0]
        rekam = next((b for b in storage.semua() if b["isbn13"] == isbn13), None)
        if not rekam:
            return
        info = {
            "judul": rekam["judul"],
            "penulis": rekam["penulis"],
            "penerbit": rekam.get("penerbit", ""),
            "tahun": rekam["tahun"],
            "halaman": "",
            "deskripsi": "",
            "sumber": "Koleksi",
        }
        self._token += 1
        token = self._token
        cover = storage.baca_cover(isbn13)
        self.tampilkan_buku(info, cover)
        if cover is None:
            # cover belum pernah diunduh: coba ambil diam-diam di latar belakang
            self._jalankan_latar(
                lambda: self._ambil_data_dan_cover(isbn13),
                lambda hasil_cari: self._setelah_pilih(token, info, hasil_cari),
                lambda galat: None,
            )

    def _setelah_pilih(self, token, info, hasil_cari):
        if token != self._token:
            return
        data, cover = hasil_cari
        if data:
            # lengkapi deskripsi dan halaman dari katalog, data koleksi tetap dipakai
            info = dict(info, deskripsi=data["deskripsi"], halaman=data["halaman"])
            self.tampilkan_buku(info, cover)

    def aksi_hapus(self):
        terpilih = self.tabel.selection()
        if not terpilih:
            messagebox.showinfo("Hapus", "Pilih dulu buku yang ingin dihapus.")
            return
        if messagebox.askyesno("Konfirmasi", "Hapus buku ini dari koleksi?"):
            storage.hapus(terpilih[0])
            self.muat_koleksi()
            self.tampilkan_kosong("Buku dihapus dari koleksi.")

    # ---------- Kartu kanan: cover dan info buku ----------
    def _bangun_kartu_kanan(self):
        kanan = tk.Frame(self.kanvas, bg=KARTU)
        self.kanvas.create_window(636, 154, anchor="nw", width=418, height=484, window=kanan)

        bingkai = tk.Frame(kanan, bg=KOLOM, width=UKURAN_COVER[0], height=UKURAN_COVER[1])
        bingkai.pack(pady=(8, 10))
        bingkai.pack_propagate(False)
        self.lbl_cover = tk.Label(
            bingkai, bg=KOLOM, fg=REDUP, wraplength=UKURAN_COVER[0] - 20, justify="center"
        )
        self.lbl_cover.pack(fill="both", expand=True)

        self.var_judul = tk.StringVar()
        self.var_penulis = tk.StringVar()
        self.var_meta = tk.StringVar()
        self.var_sumber = tk.StringVar()
        ttk.Label(kanan, textvariable=self.var_judul, style="Judul.TLabel", wraplength=390, justify="center").pack()
        ttk.Label(kanan, textvariable=self.var_penulis, foreground=AKSEN_TERANG, wraplength=390, justify="center").pack(
            pady=(2, 0)
        )
        ttk.Label(kanan, textvariable=self.var_meta, style="Redup.TLabel", wraplength=390, justify="center").pack(
            pady=(2, 8)
        )

        self.teks_deskripsi = tk.Text(
            kanan, height=4, wrap="word", bg=KOLOM, fg=TEKS, relief="flat", padx=8, pady=6,
            highlightthickness=0, font=("TkDefaultFont", 9), state="disabled",
        )
        self._pak_deskripsi = dict(fill="x", padx=6)
        self.lbl_sumber = ttk.Label(kanan, textvariable=self.var_sumber, style="Redup.TLabel")
        self.lbl_sumber.pack(anchor="e", padx=8, pady=(4, 0))

    def _atur_deskripsi(self, teks):
        if teks:
            self.teks_deskripsi.pack(**self._pak_deskripsi, before=self.lbl_sumber)
        else:
            self.teks_deskripsi.pack_forget()
        self.teks_deskripsi.configure(state="normal")
        self.teks_deskripsi.delete("1.0", "end")
        self.teks_deskripsi.insert("1.0", teks)
        self.teks_deskripsi.configure(state="disabled")

    def _atur_cover(self, data, pesan_kosong):
        """Tampilkan cover dari bytes gambar, atau pesan bila tidak ada."""
        self._foto_cover = None
        if data and ADA_PILLOW:
            try:
                gambar = Image.open(io.BytesIO(data)).convert("RGB")
                skala = min(UKURAN_COVER[0] / gambar.width, UKURAN_COVER[1] / gambar.height)
                ukuran = (max(1, int(gambar.width * skala)), max(1, int(gambar.height * skala)))
                self._foto_cover = ImageTk.PhotoImage(gambar.resize(ukuran, getattr(Image, "Resampling", Image).LANCZOS))
                self.lbl_cover.configure(image=self._foto_cover, text="")
                return
            except Exception:
                pesan_kosong = "Cover tidak bisa dibaca."
        elif data and not ADA_PILLOW:
            pesan_kosong = "Pasang Pillow untuk menampilkan cover:\npip install pillow"
        self.lbl_cover.configure(image="", text=pesan_kosong)

    def tampilkan_kosong(self, pesan):
        self._atur_cover(None, pesan)
        self.var_judul.set("")
        self.var_penulis.set("")
        self.var_meta.set("")
        self.var_sumber.set("")
        self._atur_deskripsi("")

    def tampilkan_buku(self, info, cover):
        self._atur_cover(cover, "Cover tidak tersedia")
        self.var_judul.set(info["judul"])
        self.var_penulis.set(info["penulis"] or "Penulis tidak diketahui")
        bagian = [info.get("penerbit"), str(info.get("tahun") or ""), f"{info['halaman']} hlm" if info.get("halaman") else ""]
        self.var_meta.set("  •  ".join(x for x in bagian if x))
        self.var_sumber.set(f"Sumber: {info['sumber']}")
        self._atur_deskripsi(info.get("deskripsi") or "")

    # ---------- Kerja di latar belakang (agar jendela tidak macet) ----------
    @staticmethod
    def _ambil_data_dan_cover(isbn13):
        """Dipanggil di thread: ambil data buku lalu cover (dari cache atau internet)."""
        info = katalog.cari_buku(isbn13)
        cover = storage.baca_cover(isbn13)
        if info and cover is None and info.get("cover_url"):
            try:
                cover = katalog.unduh_cover(info["cover_url"])
            except katalog.KatalogError:
                cover = None
            if cover:
                storage.simpan_cover(isbn13, cover)
        return info, cover

    def _jalankan_latar(self, kerja, sukses, gagal):
        def jalankan():
            try:
                hasil = kerja()
            except Exception as e:  # noqa: BLE001 - semua galat dilaporkan ke antarmuka
                self._antrean.put((gagal, e))
            else:
                self._antrean.put((sukses, hasil))

        threading.Thread(target=jalankan, daemon=True).start()

    def _kuras_antrean(self):
        """Dijalankan di thread utama tiap 100 ms: ambil hasil dari thread latar."""
        try:
            while True:
                panggil, argumen = self._antrean.get_nowait()
                try:
                    panggil(argumen)
                except Exception:  # noqa: BLE001 - satu galat tidak boleh menghentikan pembaruan layar
                    traceback.print_exc()
        except queue.Empty:
            pass
        self.after(100, self._kuras_antrean)


def main():
    Aplikasi().mainloop()


if __name__ == "__main__":
    main()
