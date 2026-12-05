import threading
import customtkinter as ctk
import pandas as pd
from sqlalchemy import text
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from src.db import get_engine, ambil_harian_tersimpan
from src.ingestion import ke_mingguan
from src.model import ambil_model_aktif
from src.siklus import jalankan_siklus

ctk.set_appearance_mode("dark")
W = {
    "bg": "#0F0E13", "kartu": "#1A1922", "hover": "#242230",
    "aksen": "#A793F9", "aksen_h": "#937CE8", "gelap": "#0F0E13",
    "teks": "#F4F3F8", "redup": "#8E8B9E", "garis": "#2B2938",
    "ok": "#6EE7B7", "err": "#FCA5A5",
}
F = "Segoe UI"


def fmt_rp(v):
    if v is None or pd.isna(v):
        return "-"
    return f"Rp {float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def muat_db():
    eng = get_engine()
    try:
        harian = ambil_harian_tersimpan(eng)
        mingguan = ke_mingguan(harian) if not harian.empty else pd.DataFrame()
        q = text("SELECT * FROM prediksi ORDER BY tanggal_acuan DESC, id DESC")
        with eng.connect() as conn:
            pred = pd.read_sql_query(q, conn)
        return {"mingguan": mingguan, "prediksi": pred, "model": ambil_model_aktif(eng)}
    finally:
        eng.dispose()


class AplikasiPrediksi(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Prediksi Kurs USD/IDR")
        self.geometry("1080x700")
        self.minsize(960, 640)
        self.configure(fg_color=W["bg"])

        self.data = {"mingguan": pd.DataFrame(), "prediksi": pd.DataFrame(), "model": None}
        self.tab_riwayat = "prediksi"

        self.cover = self._buat_cover()
        self.utama = self._buat_utama()
        self.ke_cover()
        self.muat_ulang()

    # --- Helper UI ringkas ---
    def _btn(self, parent, teks, cmd, primer=False, w=150, h=40):
        return ctk.CTkButton(
            parent, text=teks, width=w, height=h, corner_radius=h // 2, command=cmd,
            fg_color=W["aksen"] if primer else W["kartu"],
            hover_color=W["aksen_h"] if primer else W["hover"],
            text_color=W["gelap"] if primer else W["teks"],
            border_width=0 if primer else 1, border_color=W["garis"],
            font=(F, 12 if h < 44 else 14, "bold"),
        )

    def _kartu(self, parent, judul, col, aksen=False):
        k = ctk.CTkFrame(parent, fg_color=W["aksen"] if aksen else W["kartu"], corner_radius=20)
        k.grid(row=0, column=col, padx=(0 if col == 0 else 8, 0 if col == 2 else 8), sticky="nsew")
        c_teks = W["gelap"] if aksen else W["teks"]
        c_sub = "#2B2446" if aksen else W["redup"]

        ctk.CTkLabel(k, text=judul, font=(F, 12, "bold" if aksen else "normal"), text_color=c_sub).pack(anchor="w", padx=20, pady=(16, 2))
        val = ctk.CTkLabel(k, text="-", font=(F, 24, "bold"), text_color=c_teks)
        val.pack(anchor="w", padx=20)
        sub = ctk.CTkLabel(k, text="-", font=(F, 11), text_color=c_sub)
        sub.pack(anchor="w", padx=20, pady=(2, 16))
        return val, sub

    def _set_aktif(self, btn, aktif):
        btn.configure(
            fg_color=W["aksen"] if aktif else "transparent",
            hover_color=W["aksen_h"] if aktif else W["hover"],
            text_color=W["gelap"] if aktif else W["redup"],
        )

    # --- Halaman Cover ---
    def _buat_cover(self):
        f = ctk.CTkFrame(self, fg_color=W["bg"], corner_radius=0)
        box = ctk.CTkFrame(f, fg_color="transparent")
        box.place(relx=0.5, rely=0.44, anchor="center")

        ctk.CTkLabel(box, text="Prediksi Kurs USD/IDR", font=(F, 40, "bold"), text_color=W["teks"]).pack(pady=(0, 26))
        self._btn(box, "Mulai", lambda: self.buka("dashboard"), primer=True, w=190, h=48).pack()
        return f

    # --- Layout Utama (Navbar + Dashboard + Riwayat) ---
    def _buat_utama(self):
        f = ctk.CTkFrame(self, fg_color=W["bg"], corner_radius=0)

        nav = ctk.CTkFrame(f, fg_color="transparent")
        nav.pack(fill="x", padx=24, pady=(18, 12))
        self._btn(nav, "← Beranda", self.ke_cover, w=105, h=38).pack(side="left")

        pill = ctk.CTkFrame(nav, fg_color=W["kartu"], corner_radius=20)
        pill.pack(side="left", padx=16)
        self.nav_dash = self._btn(pill, "Dashboard", lambda: self.buka("dashboard"), w=125, h=34)
        self.nav_dash.pack(side="left", padx=4, pady=4)
        self.nav_riw = self._btn(pill, "Riwayat Data", lambda: self.buka("riwayat"), w=125, h=34)
        self.nav_riw.pack(side="left", padx=(0, 4), pady=4)

        self.btn_sync = self._btn(nav, "Perbarui Data & Prediksi", self._perbarui, primer=True, w=195, h=38)
        self.btn_sync.pack(side="right")

        area = ctk.CTkFrame(f, fg_color="transparent")
        area.pack(fill="both", expand=True, padx=24, pady=(4, 16))
        self.hal_dash = self._buat_dashboard(area)
        self.hal_riw = self._buat_riwayat(area)
        return f

    def _buat_dashboard(self, parent):
        f = ctk.CTkFrame(parent, fg_color="transparent")
        grid = ctk.CTkFrame(f, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 14))
        for i in range(3):
            grid.columnconfigure(i, weight=1, uniform="k")

        self.v_pred, self.s_pred = self._kartu(grid, "Prediksi Minggu Depan", 0, aksen=True)
        self.v_kurs, self.s_kurs = self._kartu(grid, "Kurs Acuan Terakhir", 1)
        self.v_ubah, self.s_model = self._kartu(grid, "Perubahan Diprediksi", 2)
        self.v_ubah.configure(text_color=W["aksen"])

        box = ctk.CTkFrame(f, fg_color=W["kartu"], corner_radius=20)
        box.pack(fill="both", expand=True)
        hdr = ctk.CTkFrame(box, fg_color="transparent")
        hdr.pack(fill="x", padx=20, pady=(14, 0))
        ctk.CTkLabel(hdr, text="Tren Kurs Mingguan & Prediksi", font=(F, 14, "bold"), text_color=W["teks"]).pack(side="left")
        self.lbl_status = ctk.CTkLabel(hdr, text="Siap", font=(F, 11), text_color=W["redup"])
        self.lbl_status.pack(side="right")

        self.fig = Figure(figsize=(8, 3.8), dpi=100, facecolor=W["kartu"])
        self.ax = self.fig.add_subplot(111, facecolor=W["kartu"])
        self.canvas = FigureCanvasTkAgg(self.fig, master=box)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=14, pady=(6, 14))
        return f

    def _buat_riwayat(self, parent):
        f = ctk.CTkFrame(parent, fg_color="transparent")
        hdr = ctk.CTkFrame(f, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(hdr, text="Riwayat Data & Prediksi", font=(F, 18, "bold"), text_color=W["teks"]).pack(side="left")

        tgl = ctk.CTkFrame(hdr, fg_color=W["kartu"], corner_radius=18)
        tgl.pack(side="right")
        self.t_pred = self._btn(tgl, "Riwayat Prediksi", lambda: self._ganti_tab("prediksi"), w=140, h=32)
        self.t_pred.pack(side="left", padx=4, pady=4)
        self.t_kurs = self._btn(tgl, "Riwayat Kurs", lambda: self._ganti_tab("kurs"), w=130, h=32)
        self.t_kurs.pack(side="left", padx=(0, 4), pady=4)

        self.scroll = ctk.CTkScrollableFrame(f, fg_color=W["kartu"], corner_radius=20, scrollbar_button_color=W["garis"], scrollbar_button_hover_color=W["aksen"])
        self.scroll.pack(fill="both", expand=True)
        return f

    # --- Navigasi & Render Data ---
    def ke_cover(self):
        self.utama.pack_forget()
        self.cover.pack(fill="both", expand=True)

    def buka(self, hal):
        self.cover.pack_forget()
        self.utama.pack(fill="both", expand=True)
        self.hal_dash.pack_forget()
        self.hal_riw.pack_forget()
        (self.hal_dash if hal == "dashboard" else self.hal_riw).pack(fill="both", expand=True)
        self._set_aktif(self.nav_dash, hal == "dashboard")
        self._set_aktif(self.nav_riw, hal == "riwayat")
        if hal == "riwayat":
            self._ganti_tab(self.tab_riwayat)

    def _ganti_tab(self, mode):
        self.tab_riwayat = mode
        self._set_aktif(self.t_pred, mode == "prediksi")
        self._set_aktif(self.t_kurs, mode == "kurs")
        self._render_riwayat()

    def muat_ulang(self):
        try:
            self.data = muat_db()
            self._render_dashboard()
            self._render_riwayat()
            self.lbl_status.configure(text="Tersambung ke PostgreSQL", text_color=W["redup"])
        except Exception as e:
            self.lbl_status.configure(text=f"Gagal memuat DB: {e}", text_color=W["err"])

    def _render_dashboard(self):
        pred, ming, mod = self.data["prediksi"], self.data["mingguan"], self.data["model"]
        if not pred.empty:
            r = pred.iloc[0]
            ret = float(r["return_persen"])
            self.v_pred.configure(text=fmt_rp(r["harga_prediksi"]))
            self.s_pred.configure(text=f"Target: {r['tanggal_target']}  •  {'Rupiah melemah' if ret > 0 else 'Rupiah menguat'}")
            self.v_kurs.configure(text=fmt_rp(r["harga_acuan"]))
            self.s_kurs.configure(text=f"Acuan: {r['tanggal_acuan']}")
            self.v_ubah.configure(text=f"{ret:+.2f}%")
        self.s_model.configure(text=f"Model #{mod['id']} Aktif  •  Kernel {str(mod.get('kernel', 'RBF')).upper()}" if mod else "Belum ada model aktif")

        self.ax.clear()
        self.ax.set_facecolor(W["kartu"])
        if not ming.empty:
            h = ming.tail(14)
            x = [pd.Timestamp(t).strftime("%d %b") for t in h["tanggal"]]
            y = h["close"].astype(float).tolist()
            self.ax.plot(x, y, color=W["aksen"], lw=2.5, marker="o", ms=4, label="Aktual")
            self.ax.fill_between(range(len(x)), y, min(y) * 0.998, color=W["aksen"], alpha=0.12)
            if not pred.empty:
                r = pred.iloc[0]
                self.ax.plot([x[-1], pd.Timestamp(r["tanggal_target"]).strftime("%d %b*")], [y[-1], float(r["harga_prediksi"])], color="#FFFFFF", lw=2.2, ls="--", marker="o", ms=5, label="Prediksi")

        self.ax.tick_params(colors=W["redup"], labelsize=9)
        for s in ["top", "right"]:
            self.ax.spines[s].set_visible(False)
        for s in ["bottom", "left"]:
            self.ax.spines[s].set_color(W["garis"])
        self.ax.grid(True, axis="y", ls=":", alpha=0.35, color=W["garis"])
        self.ax.legend(facecolor=W["kartu"], edgecolor=W["garis"], labelcolor=W["teks"], fontsize=9)
        self.fig.tight_layout()
        self.canvas.draw()

    def _render_riwayat(self):
        for w in self.scroll.winfo_children():
            w.destroy()

        is_pred = self.tab_riwayat == "prediksi"
        df = self.data["prediksi"] if is_pred else self.data["mingguan"].sort_values("tanggal", ascending=False).head(40)
        if df.empty:
            ctk.CTkLabel(self.scroll, text="Belum ada data.", text_color=W["redup"], font=(F, 13)).pack(pady=30)
            return

        for r in df.itertuples(index=False):
            item = ctk.CTkFrame(self.scroll, fg_color=W["bg"], corner_radius=14)
            item.pack(fill="x", padx=8, pady=5)
            kiri = ctk.CTkFrame(item, fg_color="transparent")
            kiri.pack(side="left", padx=16, pady=10)
            kanan = ctk.CTkFrame(item, fg_color="transparent")
            kanan.pack(side="right", padx=16, pady=10)

            if is_pred:
                t1, t2 = f"Target {r.tanggal_target}", f"Acuan {r.tanggal_acuan}  •  {fmt_rp(r.harga_acuan)}"
                k1, k2 = fmt_rp(r.harga_prediksi), (f"Aktual: {fmt_rp(r.harga_aktual)}" if pd.notna(r.harga_aktual) else f"Return: {r.return_persen:+.2f}%")
            else:
                t1, t2 = f"Minggu {pd.Timestamp(r.tanggal).strftime('%Y-%m-%d')}", f"High: {fmt_rp(r.high)}  •  Low: {fmt_rp(r.low)}"
                k1, k2 = fmt_rp(r.close), f"Status: {r.status}"

            ctk.CTkLabel(kiri, text=t1, font=(F, 13, "bold"), text_color=W["teks"]).pack(anchor="w")
            ctk.CTkLabel(kiri, text=t2, font=(F, 11), text_color=W["redup"]).pack(anchor="w")
            ctk.CTkLabel(kanan, text=k1, font=(F, 14, "bold"), text_color=W["aksen"] if is_pred else W["teks"]).pack(anchor="e")
            ctk.CTkLabel(kanan, text=k2, font=(F, 11), text_color=W["redup"]).pack(anchor="e")

    def _perbarui(self):
        self.btn_sync.configure(state="disabled", text="Memperbarui...")
        self.lbl_status.configure(text="Menjalankan siklus Yahoo Finance & SVR...", text_color=W["aksen"])

        def kerja():
            try:
                jalankan_siklus()
                self.after(0, self._selesai, None)
            except Exception as e:
                self.after(0, self._selesai, str(e))

        threading.Thread(target=kerja, daemon=True).start()

    def _selesai(self, err):
        self.btn_sync.configure(state="normal", text="Perbarui Data & Prediksi")
        self.muat_ulang()
        self.lbl_status.configure(text=f"Gagal: {err}" if err else "Data & prediksi berhasil diperbarui", text_color=W["err"] if err else W["ok"])


if __name__ == "__main__":
    AplikasiPrediksi().mainloop()