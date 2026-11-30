import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import io
import os
import json
import random
import html as html_lib
from datetime import date, datetime
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ==========================================
# KONFIGURASI HALAMAN STREAMLIT
# ==========================================
st.set_page_config(
    page_title="Kalkulator APILL PKJI",
    page_icon="🚦",
    layout="wide"
)

HISTORY_FILE = ".pkji_history.json"
SEMUA_PENDEKAT = ["Utara", "Selatan", "Timur", "Barat"]
PERIODE_BAWAAN = ["Pagi", "Siang", "Sore"]

QUOTES_ANTI_BURNOUT = [
    "Sinyal hijau pasti datang setelah fase merah dan kuning—istirahat sebentar bukan berarti menyerah, tarik napas lalu lanjutkan satu langkah lagi.",
    "Derajat kejenuhan boleh tinggi di jam puncak, tapi kapasitas belajarmu selalu bisa diperluas pelan-pelan. Jangan lupa minum air dan regangkan badan.",
    "Satu perhitungan yang selesai hari ini jauh lebih berharga daripada menuntut kesempurnaan sampai begadang tanpa henti.",
    "Seperti simpang yang butuh waktu hilang agar pergerakan tertib, otakmu juga butuh jeda singkat supaya tetap jernih.",
    "Angka dan rumus hanyalah alat bantu; ketekunanmu memahami prosesnya adalah bekal utama yang nggak akan sia-sia.",
    "Kalau mulai pusing menatap layar dan tabel, menjauh 5 menit dari laptop lalu kembali dengan kepala dingin sering kali mempercepat segalanya.",
    "Progres kecil yang konsisten mengalahkan kelelahan akibat memforsir diri sekaligus. Kamu sudah melangkah sejauh ini—keren!",
    "Satu fase selesai, satu langkah tercapai. Nggak perlu ngebut sampai kehabisan napas—yang penting terus jalan."
]

DEFAULT_IDENTITAS = {
    "nama_simpang": "",
    "ruas_jalan": "",
    "kota": "",
    "tanggal": date.today().isoformat(),
    "jam_survei": "07.00 - 08.00 WIB",
    "cuaca": "Cerah",
    "surveyor": ""
}

DEFAULT_INPUT = {
    "Utara": {"tipe": "P", "L": 7.0, "L_BKiJT": 0.0, "L_E_manual": None, "w_H": 25.0, "MP": 700, "KB": 50, "SM": 1800, "KTB": 0},
    "Selatan": {"tipe": "P", "L": 7.0, "L_BKiJT": 0.0, "L_E_manual": None, "w_H": 25.0, "MP": 700, "KB": 50, "SM": 1800, "KTB": 0},
    "Timur": {"tipe": "P", "L": 6.0, "L_BKiJT": 0.0, "L_E_manual": None, "w_H": 25.0, "MP": 500, "KB": 30, "SM": 1400, "KTB": 0},
    "Barat": {"tipe": "P", "L": 6.0, "L_BKiJT": 0.0, "L_E_manual": None, "w_H": 25.0, "MP": 500, "KB": 30, "SM": 1400, "KTB": 0},
}

DEFAULT_INTERVAL_CFG = {
    "pilihan_menit": "15 menit",
    "menit_kustom": 15,
    "jumlah_interval": 4,
    "metode_agregasi": "Jumlahkan seluruh interval (Total Periode)"
}


def parse_angka_aman(val, default_val: float, min_val: float = None, max_val: float = None) -> float:
    if val is None:
        res = float(default_val)
    elif isinstance(val, (int, float)):
        res = float(default_val) if (np.isnan(val) or np.isinf(val)) else float(val)
    else:
        teks = str(val).strip().replace(",", ".")
        if not teks:
            res = float(default_val)
        else:
            try:
                parsed = float(teks)
                res = float(default_val) if (np.isnan(parsed) or np.isinf(parsed)) else parsed
            except (ValueError, TypeError):
                res = float(default_val)

    if min_val is not None and res < min_val:
        res = float(min_val)
    if max_val is not None and res > max_val:
        res = float(max_val)
    return res



def aman_dict(val) -> dict:
    return val if isinstance(val, dict) else {}


def aman_float(val, default_val: float = 0.0, min_val: float = None, max_val: float = None) -> float:
    return parse_angka_aman(val, default_val, min_val=min_val, max_val=max_val)


def aman_label_pendekat(arah_val, ket_map: dict, mode: str = "inline", fallback: str = "-") -> str:
    if arah_val is None:
        return fallback
    s = str(arah_val).strip()
    if not s or s == "-":
        return fallback
    ket_d = aman_dict(ket_map)
    if s in SEMUA_PENDEKAT:
        return format_label_pendekat(s, ket_d, mode=mode)
    ket = str(ket_d.get(s, "") or "").strip()
    if not ket:
        return s
    if mode == "newline":
        return f"{s}\n({ket})"
    return f"{s} — {ket}"


def aman_penentu_fase_label(apill_obj: dict, f_idx: int, ket_map: dict) -> str:
    res_d = aman_dict(apill_obj)
    pf_d = aman_dict(res_d.get("penentu_fase"))
    ras_v = aman_float(res_d.get("ras"), 0.0, min_val=0.0)
    raw_p = None
    for k in (f_idx, str(f_idx)):
        if k in pf_d and pf_d.get(k) not in (None, ""):
            raw_p = pf_d.get(k)
            break
    if raw_p is None or str(raw_p).strip() in ("", "-"):
        return "Jenuh (RAS ≥ 0,95)" if ras_v >= 0.95 else "-"
    return aman_label_pendekat(raw_p, ket_map, mode="inline", fallback="-")


def normalisasi_nama_kolom(col_name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(col_name).strip().lower()).strip("_")


def get_emp_pkji(tipe_pendekat):
    if str(tipe_pendekat).upper() == "P":
        return {"MP": 1.0, "KB": 1.3, "SM": 0.2, "KTB": 0.0}
    return {"MP": 1.0, "KB": 1.3, "SM": 0.4, "KTB": 0.0}


def hitung_le_efektif(L_val: float, bk_val: float, l_e_manual=None) -> float:
    if l_e_manual is not None:
        return parse_angka_aman(l_e_manual, max(0.5, L_val - bk_val), min_val=0.5)
    return max(0.5, float(L_val) - float(bk_val))


def buat_default_interval_data(jumlah_interval=4, faktor_periode=1.0):
    data = {}
    for p in SEMUA_PENDEKAT:
        base = DEFAULT_INPUT[p]
        baris_list = []
        for idx_i in range(jumlah_interval):
            gelombang = 1.0 + (0.06 if idx_i in (1, 2) else -0.04)
            skala = (faktor_periode * gelombang) / max(1, jumlah_interval)
            baris_list.append({
                "MP": max(0, int(round(base["MP"] * skala))),
                "KB": max(0, int(round(base["KB"] * skala))),
                "SM": max(0, int(round(base["SM"] * skala))),
                "KTB": max(0, int(round(base["KTB"] * skala))),
            })
        data[p] = baris_list
    return data


def buat_paket_dataset_periode(nama_periode: str, faktor_periode: float = 1.0):
    cfg = dict(DEFAULT_INTERVAL_CFG)
    pendekat_map = {}
    for p in SEMUA_PENDEKAT:
        base = dict(DEFAULT_INPUT[p])
        base["MP"] = max(0.0, round(base["MP"] * faktor_periode, 1))
        base["KB"] = max(0.0, round(base["KB"] * faktor_periode, 1))
        base["SM"] = max(0.0, round(base["SM"] * faktor_periode, 1))
        base["KTB"] = max(0.0, round(base["KTB"] * faktor_periode, 1))
        pendekat_map[p] = base

    return {
        "nama": nama_periode,
        "interval_cfg": cfg,
        "interval_data": buat_default_interval_data(cfg["jumlah_interval"], faktor_periode=faktor_periode),
        "pendekat": pendekat_map,
        "emp_custom": {},
        "le_manual_aktif": False,
        "mode_slot_puncak": "Semua Interval Aktif (Total)",
        "slot_terpilih": 0,
        "sumber_upload_info": None,
    }


def muat_riwayat_disk():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            return []
    return []


def simpan_riwayat_disk(riwayat_list):
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(riwayat_list[-25:], f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def pilih_quote_berbeda(quote_saat_ini=None):
    kandidat = [q for q in QUOTES_ANTI_BURNOUT if q != quote_saat_ini] or QUOTES_ANTI_BURNOUT
    return random.choice(kandidat)


def get_pendekat_aktif(tipe_simpang: str, lengan_nonaktif: str):
    if tipe_simpang == "Simpang 3 Lengan":
        return [p for p in SEMUA_PENDEKAT if p != lengan_nonaktif]
    return list(SEMUA_PENDEKAT)


def format_label_pendekat(arah: str, ket_map: dict, mode: str = "inline") -> str:
    ket = str(ket_map.get(arah, "") or "").strip()
    if not ket:
        return arah
    if mode == "newline":
        return f"{arah}\n({ket})"
    return f"{arah} — {ket}"


def get_param_pendekat_aman(data_input: dict, pendekat: str, field: str, default_val: float) -> float:
    p_dict = data_input.get(pendekat, {})
    if isinstance(p_dict, dict) and field in p_dict and p_dict[field] is not None:
        return parse_angka_aman(p_dict[field], default_val)
    saved_dict = st.session_state.get("pendekat_tersimpan", {}).get(pendekat, {})
    if isinstance(saved_dict, dict) and field in saved_dict and saved_dict[field] is not None:
        return parse_angka_aman(saved_dict[field], default_val)
    return parse_angka_aman(DEFAULT_INPUT.get(pendekat, {}).get(field, default_val), default_val)


def sinkronkan_dataset_ke_state(nama_dataset: str):
    datasets = st.session_state.get("datasets_survei", {})
    if not isinstance(datasets, dict) or not datasets:
        datasets = {
            "Pagi": buat_paket_dataset_periode("Pagi", faktor_periode=1.0),
            "Siang": buat_paket_dataset_periode("Siang", faktor_periode=0.88),
            "Sore": buat_paket_dataset_periode("Sore", faktor_periode=1.08),
        }
        st.session_state.datasets_survei = datasets

    if nama_dataset not in datasets:
        nama_dataset = list(datasets.keys())[0]
    st.session_state.dataset_aktif = nama_dataset

    ds = datasets[nama_dataset]
    cfg_new = dict(DEFAULT_INTERVAL_CFG)
    cfg_new.update(ds.get("interval_cfg", {}))
    cfg_new["metode_agregasi"] = DEFAULT_INTERVAL_CFG["metode_agregasi"]
    cfg_new["jumlah_interval"] = max(1, min(24, int(round(parse_angka_aman(cfg_new.get("jumlah_interval"), 4, min_val=1, max_val=24)))))
    cfg_new["menit_kustom"] = max(1, min(60, int(round(parse_angka_aman(cfg_new.get("menit_kustom"), 15, min_val=1, max_val=60)))))

    st.session_state.interval_cfg = cfg_new
    st.session_state["m1_pilihan_menit"] = cfg_new["pilihan_menit"]
    st.session_state["m1_menit_kustom"] = int(cfg_new["menit_kustom"])
    st.session_state["m1_jml_interval"] = int(cfg_new["jumlah_interval"])
    st.session_state["m1_ds_select"] = nama_dataset
    st.session_state["m1_rename_ds_inp"] = nama_dataset

    raw_int = ds.get("interval_data", buat_default_interval_data(cfg_new["jumlah_interval"]))
    int_bersih = {}
    for p in SEMUA_PENDEKAT:
        baris_p = raw_int.get(p, []) if isinstance(raw_int, dict) else []
        list_bersih = []
        for idx_i in range(cfg_new["jumlah_interval"]):
            b_src = baris_p[idx_i] if idx_i < len(baris_p) and isinstance(baris_p[idx_i], dict) else {}
            list_bersih.append({
                "MP": max(0, int(round(parse_angka_aman(b_src.get("MP", 0), 0.0, min_val=0.0)))),
                "KB": max(0, int(round(parse_angka_aman(b_src.get("KB", 0), 0.0, min_val=0.0)))),
                "SM": max(0, int(round(parse_angka_aman(b_src.get("SM", 0), 0.0, min_val=0.0)))),
                "KTB": max(0, int(round(parse_angka_aman(b_src.get("KTB", 0), 0.0, min_val=0.0)))),
            })
        int_bersih[p] = list_bersih
    st.session_state.interval_data = int_bersih

    p_new = {}
    for p in SEMUA_PENDEKAT:
        base = dict(DEFAULT_INPUT[p])
        if isinstance(ds.get("pendekat"), dict) and isinstance(ds["pendekat"].get(p), dict):
            base.update(ds["pendekat"][p])
        tipe_clean = "O" if str(base.get("tipe", "P")).upper() == "O" else "P"
        l_clean = round(parse_angka_aman(base.get("L"), DEFAULT_INPUT[p]["L"], min_val=0.5), 2)
        bk_clean = round(parse_angka_aman(base.get("L_BKiJT"), 0.0, min_val=0.0), 2)
        wh_clean = round(parse_angka_aman(base.get("w_H"), 25.0, min_val=0.0), 1)
        base.update({
            "tipe": tipe_clean,
            "L": l_clean,
            "L_BKiJT": bk_clean,
            "w_H": wh_clean,
        })
        p_new[p] = base
        st.session_state[f"tipe_{p}"] = tipe_clean
        st.session_state[f"L_{p}"] = l_clean
        st.session_state[f"bk_{p}"] = bk_clean
        st.session_state[f"wH_{p}"] = wh_clean

    st.session_state.pendekat_tersimpan = p_new
    st.session_state.emp_custom_tersimpan = json.loads(json.dumps(ds.get("emp_custom", {})))
    st.session_state.le_manual_aktif = bool(ds.get("le_manual_aktif", False))
    st.session_state.hasil_pertama_df = None
    st.session_state.hasil_pertama_detail = None


def simpan_state_ke_dataset_aktif():
    datasets = st.session_state.setdefault("datasets_survei", {})
    if not datasets:
        datasets["Pagi"] = buat_paket_dataset_periode("Pagi", faktor_periode=1.0)
    aktif = st.session_state.get("dataset_aktif")
    if aktif not in datasets:
        aktif = list(datasets.keys())[0]
        st.session_state.dataset_aktif = aktif

    ds = datasets.setdefault(aktif, buat_paket_dataset_periode(aktif))
    ds["nama"] = aktif
    ds["interval_cfg"] = dict(st.session_state.get("interval_cfg", DEFAULT_INTERVAL_CFG))
    ds["interval_data"] = json.loads(json.dumps(st.session_state.get("interval_data", buat_default_interval_data(4))))
    ds["pendekat"] = {
        p: dict(st.session_state.get("pendekat_tersimpan", {}).get(p, DEFAULT_INPUT[p]))
        for p in SEMUA_PENDEKAT
    }
    ds["emp_custom"] = json.loads(json.dumps(st.session_state.get("emp_custom_tersimpan", {})))
    ds["le_manual_aktif"] = bool(st.session_state.get("le_manual_aktif", False))


# ==========================================
# CALLBACK HANDLER (AMAN DARI WIDGET INSTANTIATED ERROR)
# ==========================================
def cb_pilih_dataset():
    simpan_state_ke_dataset_aktif()
    pilihan = st.session_state.get("m1_ds_select")
    if pilihan:
        sinkronkan_dataset_ke_state(pilihan)


def cb_tambah_periode():
    simpan_state_ke_dataset_aktif()
    datasets = st.session_state.setdefault("datasets_survei", {})
    base_idx = len(datasets) + 1
    nama_baru = f"Periode {base_idx}"
    while nama_baru in datasets:
        base_idx += 1
        nama_baru = f"Periode {base_idx}"
    datasets[nama_baru] = buat_paket_dataset_periode(nama_baru, faktor_periode=1.0)
    sinkronkan_dataset_ke_state(nama_baru)


def cb_duplikasi_periode():
    simpan_state_ke_dataset_aktif()
    datasets = st.session_state.setdefault("datasets_survei", {})
    aktif = st.session_state.get("dataset_aktif")
    if aktif not in datasets:
        aktif = list(datasets.keys())[0]
    salinan = json.loads(json.dumps(datasets[aktif]))
    nama_dup = f"{aktif} (Salinan)"
    k_dup = 2
    while nama_dup in datasets:
        nama_dup = f"{aktif} (Salinan {k_dup})"
        k_dup += 1
    salinan["nama"] = nama_dup
    datasets[nama_dup] = salinan
    sinkronkan_dataset_ke_state(nama_dup)


def cb_reset_periode_bawaan():
    st.session_state.datasets_survei = {
        "Pagi": buat_paket_dataset_periode("Pagi", faktor_periode=1.0),
        "Siang": buat_paket_dataset_periode("Siang", faktor_periode=0.88),
        "Sore": buat_paket_dataset_periode("Sore", faktor_periode=1.08),
    }
    sinkronkan_dataset_ke_state("Pagi")


def cb_hapus_periode():
    datasets = st.session_state.setdefault("datasets_survei", {})
    if len(datasets) <= 1:
        return
    aktif = st.session_state.get("dataset_aktif")
    if aktif in datasets:
        datasets.pop(aktif, None)
    sisa = list(datasets.keys())[0]
    sinkronkan_dataset_ke_state(sisa)


def cb_rename_periode():
    simpan_state_ke_dataset_aktif()
    datasets = st.session_state.setdefault("datasets_survei", {})
    lama = st.session_state.get("dataset_aktif")
    nama_bersih = str(st.session_state.get("m1_rename_ds_inp", "") or "").strip()
    if nama_bersih and lama in datasets and nama_bersih != lama:
        if nama_bersih in datasets:
            nama_bersih = f"{nama_bersih} (Baru)"
        paket = datasets.pop(lama)
        paket["nama"] = nama_bersih
        datasets[nama_bersih] = paket
        sinkronkan_dataset_ke_state(nama_bersih)


def cb_set_inspektur_param(param_nama: str):
    st.session_state["inspektur_param_terpilih"] = param_nama
    st.session_state["inspektur_param_sel"] = param_nama


def cb_sync_inspektur_dropdown():
    st.session_state["inspektur_param_terpilih"] = st.session_state.get("inspektur_param_sel", "DJ")


# ==========================================
# INISIALISASI SESSION STATE
# ==========================================
if "quote_sesi_ini" not in st.session_state:
    riwayat_q = muat_riwayat_disk()
    quote_terakhir = riwayat_q[-1].get("last_quote") if riwayat_q else None
    st.session_state.quote_sesi_ini = pilih_quote_berbeda(quote_terakhir)

if "tema_gelap" not in st.session_state:
    st.session_state.tema_gelap = False

if "riwayat_penggunaan" not in st.session_state:
    st.session_state.riwayat_penggunaan = muat_riwayat_disk()

last_snap = st.session_state.riwayat_penggunaan[-1] if st.session_state.riwayat_penggunaan else None

if "identitas_tersimpan" not in st.session_state:
    st.session_state.identitas_tersimpan = bool(
        last_snap and last_snap.get("identitas", {}).get("nama_simpang")
    )

if "data_identitas" not in st.session_state:
    if last_snap and "identitas" in last_snap:
        id_raw = dict(DEFAULT_IDENTITAS)
        id_raw.update(last_snap["identitas"])
        st.session_state.data_identitas = id_raw
    else:
        st.session_state.data_identitas = dict(DEFAULT_IDENTITAS)

if "tipe_simpang" not in st.session_state:
    st.session_state.tipe_simpang = last_snap.get("tipe_simpang", "Simpang 4 Lengan") if last_snap else "Simpang 4 Lengan"

if "lengan_nonaktif" not in st.session_state:
    st.session_state.lengan_nonaktif = last_snap.get("lengan_nonaktif", "Barat") if last_snap else "Barat"

if "keterangan_pendekat" not in st.session_state:
    ket_init = {p: "" for p in SEMUA_PENDEKAT}
    if last_snap and "keterangan_pendekat" in last_snap:
        ket_init.update(last_snap["keterangan_pendekat"])
    st.session_state.keterangan_pendekat = ket_init

if "sinyal_tersimpan" not in st.session_state:
    st.session_state.sinyal_tersimpan = (
        last_snap.get("sinyal", {"fase": 4, "w_MS": 3.0, "w_K": 3.0, "ukuran_kota": "1.0 - 3.0"})
        if last_snap else {"fase": 4, "w_MS": 3.0, "w_K": 3.0, "ukuran_kota": "1.0 - 3.0"}
    )

if "datasets_survei" not in st.session_state:
    if last_snap and "datasets_survei" in last_snap and isinstance(last_snap["datasets_survei"], dict) and last_snap["datasets_survei"]:
        st.session_state.datasets_survei = json.loads(json.dumps(last_snap["datasets_survei"]))
    else:
        ds_init = {
            "Pagi": buat_paket_dataset_periode("Pagi", faktor_periode=1.0),
            "Siang": buat_paket_dataset_periode("Siang", faktor_periode=0.88),
            "Sore": buat_paket_dataset_periode("Sore", faktor_periode=1.08),
        }
        if last_snap:
            cfg_l = dict(DEFAULT_INTERVAL_CFG)
            cfg_l.update(last_snap.get("interval_cfg", {}))
            p_l = {}
            for p in SEMUA_PENDEKAT:
                bp = dict(DEFAULT_INPUT[p])
                bp.update(last_snap.get("pendekat", {}).get(p, {}))
                p_l[p] = bp
            ds_init["Pagi"]["interval_cfg"] = cfg_l
            ds_init["Pagi"]["interval_data"] = json.loads(json.dumps(last_snap.get("interval_data", buat_default_interval_data(cfg_l["jumlah_interval"]))))
            ds_init["Pagi"]["pendekat"] = p_l
            ds_init["Pagi"]["emp_custom"] = json.loads(json.dumps(last_snap.get("emp_custom", {})))
        st.session_state.datasets_survei = ds_init

if "dataset_aktif" not in st.session_state:
    nama_ds_awal = last_snap.get("dataset_aktif", "Pagi") if last_snap else "Pagi"
    if nama_ds_awal not in st.session_state.datasets_survei:
        nama_ds_awal = list(st.session_state.datasets_survei.keys())[0]
    st.session_state.dataset_aktif = nama_ds_awal

if "pendekat_tersimpan" not in st.session_state:
    ds_curr = st.session_state.datasets_survei[st.session_state.dataset_aktif]
    st.session_state.pendekat_tersimpan = {
        p: dict(DEFAULT_INPUT[p], **ds_curr.get("pendekat", {}).get(p, {}))
        for p in SEMUA_PENDEKAT
    }

if "interval_cfg" not in st.session_state:
    ds_curr = st.session_state.datasets_survei[st.session_state.dataset_aktif]
    cfg_c = dict(DEFAULT_INTERVAL_CFG)
    cfg_c.update(ds_curr.get("interval_cfg", {}))
    if "Ekspansi" in str(cfg_c.get("metode_agregasi", "")):
        cfg_c["metode_agregasi"] = DEFAULT_INTERVAL_CFG["metode_agregasi"]
    st.session_state.interval_cfg = cfg_c

if "interval_data" not in st.session_state:
    ds_curr = st.session_state.datasets_survei[st.session_state.dataset_aktif]
    st.session_state.interval_data = json.loads(json.dumps(
        ds_curr.get("interval_data", buat_default_interval_data(st.session_state.interval_cfg["jumlah_interval"]))
    ))

if "emp_custom_tersimpan" not in st.session_state:
    ds_curr = st.session_state.datasets_survei[st.session_state.dataset_aktif]
    st.session_state.emp_custom_tersimpan = json.loads(json.dumps(ds_curr.get("emp_custom", {})))

if "le_manual_aktif" not in st.session_state:
    ds_curr = st.session_state.datasets_survei[st.session_state.dataset_aktif]
    st.session_state.le_manual_aktif = bool(ds_curr.get("le_manual_aktif", False))

if "hasil_pertama_df" not in st.session_state:
    st.session_state.hasil_pertama_df = None

if "hasil_pertama_detail" not in st.session_state:
    st.session_state.hasil_pertama_detail = None

if "rumus_terpilih" not in st.session_state:
    st.session_state.rumus_terpilih = "Derajat Kejenuhan (DJ)"

if "inspektur_param_terpilih" not in st.session_state:
    st.session_state.inspektur_param_terpilih = "DJ"

if "last_uploaded_token" not in st.session_state:
    st.session_state.last_uploaded_token = None

if "upload_preview_df" not in st.session_state:
    st.session_state.upload_preview_df = None

if "upload_status_msg" not in st.session_state:
    st.session_state.upload_status_msg = None


# ==========================================
# TEMA WARNA KONTRAS TINGGI (MODE TERANG & GELAP)
# ==========================================
def terapkan_tema(is_dark: bool):
    if is_dark:
        palet = {
            "bg_main": "#0B1324",
            "bg_secondary": "#111D36",
            "bg_card": "#162238",
            "bg_card_alt": "#1E2E4A",
            "bg_input": "#0F192E",
            "bg_calc": "#132038",
            "calc_text": "#F8FAFC",
            "border": "#2A3B59",
            "primary": "#38BDF8",
            "primary_hover": "#0EA5E9",
            "primary_text": "#081120",
            "text_main": "#F8FAFC",
            "text_muted": "#CBD5E1",
            "placeholder": "#94A3B8",
            "alert_bg": "#172A46",
            "alert_text": "#F8FAFC",
            "alert_border": "#38BDF8",
            "table_head_bg": "#1D3557",
            "table_head_text": "#F8FAFC",
            "table_row_even": "#162238",
            "table_row_odd": "#1B2A44",
            "table_hover": "#24395C",
            "chart_bg": "#162238",
            "chart_text": "#F8FAFC",
            "chart_grid": "#334155",
            "chart_bar_alt": "#34D399",
            "road_line": "rgba(148, 163, 184, 0.05)",
            "road_dash": "rgba(248, 250, 252, 0.035)",
            "frame_stroke": "rgba(148, 163, 184, 0.16)",
            "frame_road": "rgba(56, 189, 248, 0.14)"
        }
    else:
        palet = {
            "bg_main": "#F0F6FC",
            "bg_secondary": "#E2ECF7",
            "bg_card": "#FFFFFF",
            "bg_card_alt": "#EBF3FA",
            "bg_input": "#FFFFFF",
            "bg_calc": "#F8FAFC",
            "calc_text": "#0F172A",
            "border": "#CBD5E1",
            "primary": "#0F4C81",
            "primary_hover": "#0B3961",
            "primary_text": "#FFFFFF",
            "text_main": "#0F172A",
            "text_muted": "#334155",
            "placeholder": "#64748B",
            "alert_bg": "#E6F0FA",
            "alert_text": "#0F172A",
            "alert_border": "#0F4C81",
            "table_head_bg": "#0F4C81",
            "table_head_text": "#FFFFFF",
            "table_row_even": "#FFFFFF",
            "table_row_odd": "#F4F8FC",
            "table_hover": "#E2ECF7",
            "chart_bg": "#FFFFFF",
            "chart_text": "#0F172A",
            "chart_grid": "#CBD5E1",
            "chart_bar_alt": "#15803D",
            "road_line": "rgba(15, 76, 129, 0.045)",
            "road_dash": "rgba(15, 23, 42, 0.03)",
            "frame_stroke": "rgba(15, 76, 129, 0.14)",
            "frame_road": "rgba(15, 76, 129, 0.12)"
        }

    st.markdown(
        f"""
        <style>
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
            background-color: {palet['bg_main']} !important;
            background-image:
                linear-gradient(90deg, transparent 49.5%, {palet['road_dash']} 49.5%, {palet['road_dash']} 50.5%, transparent 50.5%),
                linear-gradient(0deg, transparent 49.5%, {palet['road_dash']} 49.5%, {palet['road_dash']} 50.5%, transparent 50.5%),
                linear-gradient(to right, {palet['road_line']} 1px, transparent 1px),
                linear-gradient(to bottom, {palet['road_line']} 1px, transparent 1px) !important;
            background-size: 240px 240px, 240px 240px, 60px 60px, 60px 60px !important;
            color: {palet['text_main']} !important;
        }}

        [data-testid="stAppViewContainer"] > .main {{
            position: relative;
            z-index: 1;
            background-color: transparent !important;
        }}

        .transport-frame-border {{
            position: fixed;
            top: 10px;
            right: 10px;
            bottom: 10px;
            left: 10px;
            border: 1.5px dashed {palet['frame_road']};
            border-radius: 16px;
            pointer-events: none;
            z-index: 0;
        }}
        .transport-lane-bottom {{
            position: fixed;
            left: 24px;
            right: 24px;
            bottom: 14px;
            height: 12px;
            border-top: 1px solid {palet['frame_road']};
            border-bottom: 1px solid {palet['frame_road']};
            background-image: repeating-linear-gradient(
                to right,
                {palet['frame_stroke']} 0px,
                {palet['frame_stroke']} 16px,
                transparent 16px,
                transparent 32px
            );
            background-position: left center;
            background-size: 32px 2px;
            background-repeat: repeat-x;
            pointer-events: none;
            z-index: 0;
        }}

        [data-testid="stHeader"], [data-testid="stToolbar"] {{
            background-color: transparent !important;
            color: {palet['text_main']} !important;
        }}

        [data-testid="stSidebar"], [data-testid="stSidebar"] > div, [data-testid="stSidebarContent"] {{
            background-color: {palet['bg_secondary']} !important;
            color: {palet['text_main']} !important;
            border-right: 1.5px solid {palet['border']} !important;
            z-index: 2;
        }}

        h1, h2, h3, h4, h5, h6,
        .stApp p, .stApp label, .stApp li,
        [data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label,
        [data-testid="stMarkdownContainer"], [data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li,
        [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p,
        .stCheckbox label, .stCheckbox label p,
        .stRadio label, .stRadio label p,
        [data-testid="stSlider"] label, [data-testid="stSlider"] label p, [data-testid="stSlider"] div {{
            color: {palet['text_main']} !important;
        }}

        [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{
            color: {palet['text_muted']} !important;
        }}

        .stApp span:not(.badge):not([data-testid="stMetricDelta"] span):not(.calc-line *) {{
            color: inherit;
        }}

        input::placeholder, textarea::placeholder {{
            color: {palet['placeholder']} !important;
            opacity: 1 !important;
            -webkit-text-fill-color: {palet['placeholder']} !important;
        }}

        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input,
        [data-testid="stDateInput"] input,
        [data-testid="stDateInput"] > div > div,
        [data-baseweb="input"], [data-baseweb="input"] > div,
        [data-baseweb="select"], [data-baseweb="select"] > div, [data-baseweb="select"] > div > div {{
            background-color: {palet['bg_input']} !important;
            color: {palet['text_main']} !important;
            border-color: {palet['border']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}

        [data-testid="stFileUploader"], [data-testid="stFileUploader"] section,
        [data-testid="stFileUploaderDropzone"] {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            border-color: {palet['border']} !important;
            border-radius: 12px !important;
        }}
        [data-testid="stFileUploader"] span, [data-testid="stFileUploader"] small, [data-testid="stFileUploader"] div {{
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}

        [data-baseweb="select"] > div:hover,
        [data-baseweb="select"] > div:focus-within,
        [data-baseweb="input"]:focus-within,
        [data-testid="stTextInput"] input:focus,
        [data-testid="stNumberInput"] input:focus {{
            border-color: {palet['primary']} !important;
            box-shadow: 0 0 0 1px {palet['primary']} !important;
        }}

        [data-baseweb="select"] span,
        [data-baseweb="select"] div,
        [data-baseweb="select"] svg,
        [data-testid="stDateInput"] input,
        [data-testid="stDateInput"] svg {{
            color: {palet['text_main']} !important;
            fill: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}

        [data-testid="stNumberInput"] button,
        [data-testid="stNumberInput"] button svg {{
            background-color: {palet['bg_card_alt']} !important;
            color: {palet['text_main']} !important;
            fill: {palet['text_main']} !important;
            border-color: {palet['border']} !important;
        }}

        [data-baseweb="popover"],
        [data-baseweb="popover"] > div,
        [data-baseweb="menu"],
        [data-baseweb="menu"] ul,
        [role="listbox"],
        [data-testid="stCalendarPopover"] {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            border: 1px solid {palet['border']} !important;
        }}
        [data-baseweb="popover"] li,
        [role="listbox"] li,
        [role="option"],
        [data-baseweb="menu"] [role="option"] {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}
        [data-baseweb="popover"] li:hover,
        [role="listbox"] li:hover,
        [role="option"]:hover,
        [aria-selected="true"][role="option"] {{
            background-color: {palet['table_hover']} !important;
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}

        div[role="radiogroup"] {{
            background-color: {palet['bg_card']} !important;
            border: 1px solid {palet['border']} !important;
            border-radius: 12px !important;
            padding: 8px 14px !important;
        }}
        div[role="radiogroup"] label,
        div[role="radiogroup"] label p,
        div[role="radiogroup"] label span {{
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}

        [data-testid="stExpander"],
        [data-testid="stExpander"] > details,
        [data-testid="stExpander"] summary,
        [data-testid="stExpander"] [data-testid="stExpanderDetails"] {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            border-color: {palet['border']} !important;
            border-radius: 10px !important;
        }}
        [data-testid="stExpander"] summary span,
        [data-testid="stExpander"] summary p,
        [data-testid="stExpander"] summary svg {{
            color: {palet['text_main']} !important;
            fill: {palet['text_main']} !important;
        }}

        [data-baseweb="tab-list"] {{
            background-color: transparent !important;
            border-bottom: 1px solid {palet['border']} !important;
            gap: 6px;
        }}
        button[data-baseweb="tab"] {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_muted']} !important;
            border: 1px solid {palet['border']} !important;
            border-bottom: none !important;
            border-radius: 10px 10px 0 0 !important;
        }}
        button[data-baseweb="tab"] p,
        button[data-baseweb="tab"] span {{
            color: {palet['text_muted']} !important;
            font-weight: 700 !important;
            -webkit-text-fill-color: {palet['text_muted']} !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] {{
            background-color: {palet['bg_card_alt']} !important;
            border-color: {palet['primary']} !important;
            border-bottom: 2px solid {palet['primary']} !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] p,
        button[data-baseweb="tab"][aria-selected="true"] span {{
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}

        [data-testid="stAlert"], [data-testid="stAlert"] > div,
        [data-testid="stNotification"], [data-testid="stNotification"] > div {{
            background-color: {palet['alert_bg']} !important;
            color: {palet['alert_text']} !important;
            border: 1px solid {palet['alert_border']} !important;
            border-radius: 10px !important;
        }}
        [data-testid="stAlert"] p, [data-testid="stAlert"] span, [data-testid="stAlert"] div, [data-testid="stAlert"] svg {{
            color: {palet['alert_text']} !important;
            fill: {palet['alert_text']} !important;
            -webkit-text-fill-color: {palet['alert_text']} !important;
        }}

        [data-testid="stMetric"] {{
            background-color: {palet['bg_card']} !important;
            border: 1px solid {palet['border']} !important;
            border-left: 5px solid {palet['primary']} !important;
            border-radius: 12px !important;
            padding: 14px 16px !important;
            overflow: visible !important;
            min-width: 0 !important;
        }}
        [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] p, [data-testid="stMetricLabel"] div {{
            color: {palet['text_muted']} !important;
            font-weight: 700 !important;
            font-size: 0.85rem !important;
            -webkit-text-fill-color: {palet['text_muted']} !important;
            white-space: normal !important;
            line-height: 1.3 !important;
        }}
        [data-testid="stMetricValue"], [data-testid="stMetricValue"] > div {{
            color: {palet['text_main']} !important;
            font-weight: 800 !important;
            font-size: clamp(1.02rem, 1.42vw, 1.35rem) !important;
            line-height: 1.25 !important;
            white-space: nowrap !important;
            overflow: visible !important;
            text-overflow: clip !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}
        [data-testid="stMetricDelta"] {{
            background-color: {palet['bg_card_alt']} !important;
            border: 1px solid {palet['border']} !important;
            border-radius: 999px !important;
            padding: 2px 10px !important;
            margin-top: 4px !important;
            width: fit-content !important;
            max-width: 100% !important;
        }}
        [data-testid="stMetricDelta"] span, [data-testid="stMetricDelta"] svg {{
            color: {palet['text_main']} !important;
            fill: {palet['text_main']} !important;
            font-weight: 700 !important;
            font-size: 0.78rem !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}

        [data-testid="stForm"] {{
            background-color: {palet['bg_card']} !important;
            border: 1px solid {palet['border']} !important;
            border-radius: 14px !important;
            padding: 24px !important;
        }}

        .stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {{
            border-radius: 10px !important;
            border: 1px solid {palet['border']} !important;
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            font-weight: 700 !important;
            transition: all 0.2s ease;
            white-space: nowrap !important;
        }}
        .stButton > button p, .stFormSubmitButton > button p, .stDownloadButton > button p,
        .stButton > button span, .stFormSubmitButton > button span, .stDownloadButton > button span {{
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
            white-space: nowrap !important;
        }}
        .stButton > button:hover, .stFormSubmitButton > button:hover, .stDownloadButton > button:hover {{
            border-color: {palet['primary']} !important;
            background-color: {palet['primary']} !important;
            color: {palet['primary_text']} !important;
        }}
        .stButton > button:hover p, .stFormSubmitButton > button:hover p, .stDownloadButton > button:hover p,
        .stButton > button:hover span, .stFormSubmitButton > button:hover span, .stDownloadButton > button:hover span {{
            color: {palet['primary_text']} !important;
            -webkit-text-fill-color: {palet['primary_text']} !important;
        }}

        button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {{
            background-color: {palet['primary']} !important;
            color: {palet['primary_text']} !important;
            border: 2px solid {palet['primary']} !important;
            box-shadow: 0 0 0 2px {palet['bg_card_alt']} !important;
        }}
        button[kind="primary"] p, button[kind="primary"] span,
        .stFormSubmitButton > button[kind="primary"] p, .stFormSubmitButton > button[kind="primary"] span {{
            color: {palet['primary_text']} !important;
            -webkit-text-fill-color: {palet['primary_text']} !important;
            font-weight: 800 !important;
        }}
        button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {{
            background-color: {palet['primary_hover']} !important;
            border-color: {palet['primary_hover']} !important;
        }}

        [data-testid="stDataFrame"], [data-testid="stDataEditor"],
        [data-testid="stDataFrame"] > div, [data-testid="stDataEditor"] > div,
        [data-testid="stDataFrame"] iframe, [data-testid="stDataEditor"] iframe {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            border-color: {palet['border']} !important;
            border-radius: 12px !important;
            color-scheme: {'dark' if is_dark else 'light'} !important;
        }}

        .calc-box {{
            background-color: {palet['bg_calc']} !important;
            border: 1.5px solid {palet['border']} !important;
            border-left: 5px solid {palet['primary']} !important;
            border-radius: 12px !important;
            padding: 14px 18px !important;
            margin: 10px 0 16px 0 !important;
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace !important;
            font-size: 0.92rem !important;
            line-height: 1.65 !important;
            overflow-x: auto !important;
        }}
        .calc-line, .calc-line span {{
            color: {palet['calc_text']} !important;
            -webkit-text-fill-color: {palet['calc_text']} !important;
            font-weight: 600 !important;
        }}
        .calc-result, .calc-result span {{
            color: {palet['primary']} !important;
            -webkit-text-fill-color: {palet['primary']} !important;
            font-weight: 800 !important;
        }}

        .inspector-card {{
            background-color: {palet['bg_card']} !important;
            border: 1.5px solid {palet['primary']} !important;
            border-radius: 14px !important;
            padding: 18px 20px !important;
            margin: 12px 0 18px 0 !important;
        }}
        .inspector-step {{
            background-color: {palet['bg_calc']} !important;
            border: 1px solid {palet['border']} !important;
            border-left: 4px solid {palet['primary']} !important;
            border-radius: 10px !important;
            padding: 11px 15px !important;
            margin-bottom: 10px !important;
        }}
        .inspector-step-title {{
            font-weight: 800 !important;
            font-size: 0.88rem !important;
            color: {palet['primary']} !important;
            -webkit-text-fill-color: {palet['primary']} !important;
            margin-bottom: 4px !important;
        }}
        .inspector-step-body {{
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace !important;
            font-size: 0.90rem !important;
            color: {palet['calc_text']} !important;
            -webkit-text-fill-color: {palet['calc_text']} !important;
            white-space: pre-wrap !important;
            line-height: 1.55 !important;
        }}

        .rekom-card {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            border: 1.5px solid {palet['border']} !important;
            border-left: 6px solid {palet['primary']} !important;
            border-radius: 12px !important;
            padding: 16px 20px !important;
            margin: 12px 0 18px 0 !important;
        }}
        .rekom-card.rekom-urg {{
            border-left-color: #DC2626 !important;
        }}
        .rekom-card.rekom-ok {{
            border-left-color: #16A34A !important;
        }}
        .rekom-card p, .rekom-card strong {{
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}
        .rekom-title {{
            font-weight: 800 !important;
            font-size: 1.02rem !important;
            margin-bottom: 6px !important;
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
        }}

        .pkji-table-wrap {{
            width: 100%;
            overflow-x: auto;
            border-radius: 12px;
            border: 1px solid {palet['border']};
            background-color: {palet['bg_card']};
            margin: 10px 0 18px 0;
        }}
        table.pkji-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.90rem;
            font-variant-numeric: tabular-nums;
            background-color: {palet['bg_card']} !important;
        }}
        table.pkji-table thead th {{
            background-color: {palet['table_head_bg']} !important;
            color: {palet['table_head_text']} !important;
            -webkit-text-fill-color: {palet['table_head_text']} !important;
            font-weight: 700;
            text-align: center;
            padding: 12px 12px;
            border-bottom: 2px solid {palet['border']};
            white-space: nowrap;
        }}
        table.pkji-table tbody tr:nth-child(even) {{
            background-color: {palet['table_row_even']} !important;
        }}
        table.pkji-table tbody tr:nth-child(odd) {{
            background-color: {palet['table_row_odd']} !important;
        }}
        table.pkji-table tbody tr:hover {{
            background-color: {palet['table_hover']} !important;
        }}
        table.pkji-table tbody td {{
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
            padding: 10px 12px;
            border-bottom: 1px solid {palet['border']};
            text-align: center;
            white-space: nowrap;
            vertical-align: middle;
        }}
        table.pkji-table tbody td:first-child {{
            font-weight: 700;
            text-align: left;
            padding-left: 14px;
        }}
        .pendekat-sub {{
            display: block;
            font-size: 0.78rem;
            font-weight: 500;
            color: {palet['text_muted']} !important;
            -webkit-text-fill-color: {palet['text_muted']} !important;
            margin-top: 2px;
        }}

        span.badge {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-weight: 800 !important;
            font-size: 0.80rem;
        }}
        span.badge-ok {{
            background-color: #DCFCE7 !important;
            color: #14532D !important;
            -webkit-text-fill-color: #14532D !important;
            border: 1px solid #86EFAC;
        }}
        span.badge-warn {{
            background-color: #FEF3C7 !important;
            color: #78350F !important;
            -webkit-text-fill-color: #78350F !important;
            border: 1px solid #FCD34D;
        }}
        span.badge-bad {{
            background-color: #FEE2E2 !important;
            color: #7F1D1D !important;
            -webkit-text-fill-color: #7F1D1D !important;
            border: 1px solid #FCA5A5;
        }}
        span.badge-info {{
            background-color: #E0F2FE !important;
            color: #0C4A6E !important;
            -webkit-text-fill-color: #0C4A6E !important;
            border: 1px solid #7DD3FC;
        }}

        .materi-card {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            border: 1.5px solid {palet['border']} !important;
            border-left: 6px solid {palet['primary']} !important;
            border-radius: 12px !important;
            padding: 18px 22px !important;
            margin: 14px 0 20px 0 !important;
        }}
        .materi-card h4, .materi-card h5, .materi-card p, .materi-card li, .materi-card strong {{
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
            line-height: 1.65 !important;
        }}

        .quote-box {{
            background-color: {palet['bg_card']} !important;
            color: {palet['text_main']} !important;
            border: 1px solid {palet['border']} !important;
            border-left: 6px solid {palet['primary']} !important;
            border-radius: 12px !important;
            padding: 16px 20px !important;
            margin-top: 12px !important;
        }}
        .quote-box p, .quote-box strong {{
            color: {palet['text_main']} !important;
            -webkit-text-fill-color: {palet['text_main']} !important;
            font-style: italic;
            margin: 0;
        }}
        </style>
        <div class="transport-frame-border"></div>
        <div class="transport-lane-bottom"></div>
        """,
        unsafe_allow_html=True
    )
    return palet


def render_kotak_hitungan(baris_list, baris_hasil_index=-1):
    items_html = []
    for i, b in enumerate(baris_list):
        cls = "calc-result" if i == baris_hasil_index or (baris_hasil_index == -1 and i == len(baris_list) - 1) else "calc-line"
        items_html.append(f'<div class="{cls}">{html_lib.escape(b)}</div>')
    st.markdown(f'<div class="calc-box">{"".join(items_html)}</div>', unsafe_allow_html=True)


def render_tabel_cantik(df: pd.DataFrame, format_cols: dict = None, ket_pendekat_map: dict = None):
    format_cols = format_cols or {}
    ket_pendekat_map = ket_pendekat_map or {}
    headers_html = "".join(f"<th>{html_lib.escape(str(col))}</th>" for col in df.columns)

    rows_html = []
    for _, row in df.iterrows():
        cells = []
        for col in df.columns:
            val = row[col]
            col_str = str(col)

            if col_str == "Pendekat" and str(val) in SEMUA_PENDEKAT:
                arah = str(val)
                ket = str(ket_pendekat_map.get(arah, "") or "").strip()
                if ket:
                    cell_content = (
                        f"<div>{html_lib.escape(arah)}</div>"
                        f"<span class='pendekat-sub'>{html_lib.escape(ket)}</span>"
                    )
                else:
                    cell_content = html_lib.escape(arah)
            elif col_str in ("LOS", "LOS Awal", "LOS Evaluasi", "LOS APILL", "LOS Terburuk") and str(val) in ("A", "B", "C", "D", "E", "F"):
                huruf = str(val)
                cls = "badge-ok" if huruf in ("A", "B") else ("badge-warn" if huruf in ("C", "D") else "badge-bad")
                cell_content = f'<span class="badge {cls}">{huruf}</span>'
            elif col_str in ("DJ", "DJ Awal", "DJ Eval", "DJ Evaluasi", "DJ APILL", "Max DJ") and isinstance(val, (int, float)):
                cls = "badge-bad" if val > 0.85 else ("badge-warn" if val > 0.75 else "badge-ok")
                cell_content = f'<span class="badge {cls}">{val:.3f}</span>'
            elif col_str == "Status DJ":
                cls = "badge-bad" if "Kritis" in str(val) else "badge-ok"
                cell_content = f'<span class="badge {cls}">{html_lib.escape(str(val))}</span>'
            elif col_str in ("ΔDJ", "ΔPA (m)", "ΔTundaan") and isinstance(val, (int, float)):
                fmt = format_cols.get(col_str, "{:+.3f}" if col_str == "ΔDJ" else "{:+.2f}")
                teks = fmt.format(val)
                cls = "badge-ok" if val < 0 else ("badge-bad" if val > 0 else "badge-info")
                cell_content = f'<span class="badge {cls}">{teks}</span>'
            elif col_str in format_cols and isinstance(val, (int, float)):
                cell_content = html_lib.escape(format_cols[col_str].format(val))
            else:
                cell_content = html_lib.escape(str(val))

            cells.append(f"<td>{cell_content}</td>")
        rows_html.append(f"<tr>{''.join(cells)}</tr>")

    tabel_html = f"""
    <div class="pkji-table-wrap">
        <table class="pkji-table">
            <thead><tr>{headers_html}</tr></thead>
            <tbody>{''.join(rows_html)}</tbody>
        </table>
    </div>
    """
    st.markdown(tabel_html, unsafe_allow_html=True)


def siapkan_df_excel_dengan_keterangan(df: pd.DataFrame, ket_map: dict) -> pd.DataFrame:
    df_out = df.copy()
    if "Pendekat" in df_out.columns:
        df_out["Pendekat"] = df_out["Pendekat"].apply(
            lambda x: format_label_pendekat(str(x), ket_map, mode="inline") if str(x) in SEMUA_PENDEKAT else x
        )
    return df_out


# ==========================================
# FUNGSI BANTUAN PERHITUNGAN PKJI & WEBSTER
# ==========================================
def tentukan_los_dari_tundaan(t_val: float) -> str:
    t_clean = parse_angka_aman(t_val, 0.0, min_val=0.0)
    if t_clean <= 5.0:
        return "A"
    elif t_clean <= 15.0:
        return "B"
    elif t_clean <= 25.0:
        return "C"
    elif t_clean <= 40.0:
        return "D"
    elif t_clean <= 60.0:
        return "E"
    return "F"


def hitung_agregasi_interval(
    interval_data_dict: dict,
    pendekat_aktif: list,
    jumlah_interval: int,
    mode_puncak: str = "Semua Interval Aktif (Total)",
    slot_idx: int = 0,
):
    hasil_kend_jam = {}
    for p in pendekat_aktif:
        baris_list = interval_data_dict.get(p, [])[:jumlah_interval]
        if not baris_list:
            hasil_kend_jam[p] = {
                "MP": 0.0, "KB": 0.0, "SM": 0.0, "KTB": 0.0,
                "raw_sum_MP": 0, "raw_sum_KB": 0, "raw_sum_SM": 0, "raw_sum_KTB": 0,
            }
            continue

        if mode_puncak == "Slot Interval Tertentu" and 0 <= slot_idx < len(baris_list):
            dipilih = [baris_list[slot_idx]]
        elif mode_puncak == "Jam Puncak (4 Interval Tersibuk)":
            urut = sorted(
                baris_list,
                key=lambda b: (
                    parse_angka_aman(b.get("MP", 0), 0.0, min_val=0.0)
                    + parse_angka_aman(b.get("KB", 0), 0.0, min_val=0.0)
                    + parse_angka_aman(b.get("SM", 0), 0.0, min_val=0.0)
                    + parse_angka_aman(b.get("KTB", 0), 0.0, min_val=0.0)
                ),
                reverse=True
            )
            dipilih = urut[:min(4, len(urut))]
        else:
            dipilih = baris_list

        sum_mp = sum(int(round(parse_angka_aman(b.get("MP", 0), 0.0, min_val=0.0))) for b in dipilih)
        sum_kb = sum(int(round(parse_angka_aman(b.get("KB", 0), 0.0, min_val=0.0))) for b in dipilih)
        sum_sm = sum(int(round(parse_angka_aman(b.get("SM", 0), 0.0, min_val=0.0))) for b in dipilih)
        sum_ktb = sum(int(round(parse_angka_aman(b.get("KTB", 0), 0.0, min_val=0.0))) for b in dipilih)

        hasil_kend_jam[p] = {
            "MP": float(sum_mp),
            "KB": float(sum_kb),
            "SM": float(sum_sm),
            "KTB": float(sum_ktb),
            "raw_sum_MP": sum_mp,
            "raw_sum_KB": sum_kb,
            "raw_sum_SM": sum_sm,
            "raw_sum_KTB": sum_ktb,
        }
    return hasil_kend_jam


def hitung_konversi_smp(data_input, custom_emp_map, pendekat_aktif):
    rows = []
    for p in pendekat_aktif:
        d = data_input.get(p, DEFAULT_INPUT[p])
        tipe_val = "O" if str(d.get("tipe", "P")).upper() == "O" else "P"
        emp = custom_emp_map.get(p, get_emp_pkji(tipe_val))
        e_mp = parse_angka_aman(emp.get("MP"), get_emp_pkji(tipe_val)["MP"], min_val=0.0)
        e_kb = parse_angka_aman(emp.get("KB"), get_emp_pkji(tipe_val)["KB"], min_val=0.0)
        e_sm = parse_angka_aman(emp.get("SM"), get_emp_pkji(tipe_val)["SM"], min_val=0.0)
        e_ktb = parse_angka_aman(emp.get("KTB"), get_emp_pkji(tipe_val)["KTB"], min_val=0.0)

        mp_val = parse_angka_aman(d.get("MP", 0.0), 0.0, min_val=0.0)
        kb_val = parse_angka_aman(d.get("KB", 0.0), 0.0, min_val=0.0)
        sm_val = parse_angka_aman(d.get("SM", 0.0), 0.0, min_val=0.0)
        ktb_val = parse_angka_aman(d.get("KTB", 0.0), 0.0, min_val=0.0)

        q_mp = mp_val * e_mp
        q_kb = kb_val * e_kb
        q_sm = sm_val * e_sm
        q_ktb = ktb_val * e_ktb
        q_total = q_mp + q_kb + q_sm + q_ktb

        rows.append({
            "Pendekat": p,
            "Tipe": tipe_val,
            "MP (kend)": round(mp_val, 1),
            "KB (kend)": round(kb_val, 1),
            "SM (kend)": round(sm_val, 1),
            "KTB (kend)": round(ktb_val, 1),
            "eMP (MP/KB/SM/KTB)": f"{e_mp:.2f} / {e_kb:.2f} / {e_sm:.2f} / {e_ktb:.2f}",
            "MP (smp)": round(q_mp, 2),
            "KB (smp)": round(q_kb, 2),
            "SM (smp)": round(q_sm, 2),
            "KTB (smp)": round(q_ktb, 2),
            "Total Arus Q (smp)": round(q_total, 2),
        })
    return pd.DataFrame(rows)


def hitung_kinerja_lengkap(
    data_input,
    custom_emp_map,
    pendekat_aktif,
    fase,
    w_MS,
    w_K,
    F_UK,
    override_wH=None,
    override_L=None,
    override_FUK=None,
    override_cs=None,
):
    f_uk_aktif = parse_angka_aman(override_FUK if override_FUK is not None else F_UK, 1.0, min_val=0.1)
    override_wH = override_wH or {}
    override_L = override_L or {}

    w_h_map = {}
    l_map = {}
    for p in pendekat_aktif:
        d = data_input.get(p, DEFAULT_INPUT[p])
        w_h_map[p] = parse_angka_aman(override_wH.get(p, d.get("w_H", DEFAULT_INPUT[p]["w_H"])), 25.0, min_val=0.0)
        l_map[p] = parse_angka_aman(override_L.get(p, d.get("L", DEFAULT_INPUT[p]["L"])), 7.0, min_val=0.5)

    fase_clean = max(2, int(round(parse_angka_aman(fase, 4, min_val=2, max_val=6))))
    wms_clean = parse_angka_aman(w_MS, 3.0, min_val=0.0)
    wk_clean = parse_angka_aman(w_K, 3.0, min_val=0.0)

    W_HH = fase_clean * (wms_clean + wk_clean)
    max_wh = max(w_h_map.values()) if w_h_map else 25.0
    total_wH = max_wh * (fase_clean / 2.0)
    c_s = (
        parse_angka_aman(override_cs, total_wH + W_HH, min_val=1.0)
        if (override_cs is not None and parse_angka_aman(override_cs, 0.0) > 0)
        else max(1.0, total_wH + W_HH)
    )

    tabel_rows = []
    detail_per_pendekat = {}

    for p in pendekat_aktif:
        d = data_input.get(p, DEFAULT_INPUT[p])
        tipe = "O" if str(d.get("tipe", "P")).upper() == "O" else "P"
        emp = custom_emp_map.get(p, get_emp_pkji(tipe))
        e_mp = parse_angka_aman(emp.get("MP"), get_emp_pkji(tipe)["MP"], min_val=0.0)
        e_kb = parse_angka_aman(emp.get("KB"), get_emp_pkji(tipe)["KB"], min_val=0.0)
        e_sm = parse_angka_aman(emp.get("SM"), get_emp_pkji(tipe)["SM"], min_val=0.0)
        e_ktb = parse_angka_aman(emp.get("KTB"), get_emp_pkji(tipe)["KTB"], min_val=0.0)

        w_H = w_h_map[p]
        L = l_map[p]
        L_BKiJT = parse_angka_aman(d.get("L_BKiJT", DEFAULT_INPUT[p]["L_BKiJT"]), 0.0, min_val=0.0)
        le_manual = d.get("L_E_manual", None)

        mp_val = parse_angka_aman(d.get("MP", 0.0), 0.0, min_val=0.0)
        kb_val = parse_angka_aman(d.get("KB", 0.0), 0.0, min_val=0.0)
        sm_val = parse_angka_aman(d.get("SM", 0.0), 0.0, min_val=0.0)
        ktb_val = parse_angka_aman(d.get("KTB", 0.0), 0.0, min_val=0.0)

        mp_smp = mp_val * e_mp
        kb_smp = kb_val * e_kb
        sm_smp = sm_val * e_sm
        ktb_smp = ktb_val * e_ktb
        Q_smp = mp_smp + kb_smp + sm_smp + ktb_smp

        L_E = hitung_le_efektif(L, L_BKiJT, le_manual)
        J_0 = 600.0 * L_E
        J = J_0 * f_uk_aktif

        rasio_hijau = max(0.05, min(0.95, (w_H / c_s) if c_s > 0 else 0.0))
        C = J * rasio_hijau if c_s > 0 else 1.0
        DJ = (Q_smp / C) if C > 0 else 0.0

        if DJ > 0.5 and C > 0:
            NQ1 = 0.25 * C * ((DJ - 1.0) + np.sqrt((DJ - 1.0) ** 2 + (8.0 * (DJ - 0.5) / C)))
        else:
            NQ1 = 0.0

        penyebut_antrian = max(0.05, 1.0 - min(0.95, DJ * rasio_hijau))
        NQ2 = ((1.0 - rasio_hijau) / penyebut_antrian) * (Q_smp / 3600.0) * max(0.0, (c_s - w_H))
        NQ_total = NQ1 + NQ2
        PA = (NQ_total * 20.0) / L_E if L_E > 0 else 0.0

        RKH = min(1.0, max(0.0, 0.9 * ((1.0 - rasio_hijau) / penyebut_antrian)))
        NKH = Q_smp * RKH

        T_LL = ((0.5 * c_s * ((1.0 - rasio_hijau) ** 2)) / penyebut_antrian) + ((NQ1 * 3600.0 / C) if C > 0 else 0.0)
        T_G = (1.0 - RKH) * 4.0 + RKH * 6.0
        T_total = T_LL + T_G
        los = tentukan_los_dari_tundaan(T_total)

        status_dj = "Kritis (DJ > 0,85)" if DJ > 0.85 else "Layak (DJ ≤ 0,85)"

        tabel_rows.append({
            "Pendekat": p,
            "Tipe": tipe,
            "L_E (m)": round(L_E, 2),
            "w_H (s)": round(w_H, 1),
            "c_s (s)": round(c_s, 1),
            "Q (smp)": round(Q_smp, 1),
            "J_0 (smp/jam)": round(J_0, 1),
            "J (smp/jam)": round(J, 1),
            "C (smp/jam)": round(C, 1),
            "DJ": round(DJ, 3),
            "NQ_total (smp)": round(NQ_total, 2),
            "PA (m)": round(PA, 1),
            "RKH": round(RKH, 3),
            "NKH (smp)": round(NKH, 1),
            "Tundaan (s/smp)": round(T_total, 2),
            "LOS": los,
            "Status DJ": status_dj
        })

        detail_per_pendekat[p] = {
            "tipe": tipe,
            "MP": mp_val, "KB": kb_val, "SM": sm_val, "KTB": ktb_val,
            "emp_MP": e_mp, "emp_KB": e_kb, "emp_SM": e_sm, "emp_KTB": e_ktb,
            "Q_smp": Q_smp,
            "L": L, "L_BKiJT": L_BKiJT, "L_E": L_E,
            "J_0": J_0, "F_UK": f_uk_aktif, "J": J,
            "w_H": w_H, "c_s": c_s, "C": C, "DJ": DJ,
            "NQ1": NQ1, "NQ2": NQ2, "NQ_total": NQ_total, "PA": PA,
            "RKH": RKH, "NKH": NKH, "T_LL": T_LL, "T_G": T_G, "T_total": T_total,
            "los": los
        }

    return pd.DataFrame(tabel_rows), c_s, W_HH, detail_per_pendekat


def hitung_perencanaan_apill_webster(
    data_input: dict,
    custom_emp_map: dict,
    pendekat_aktif: list,
    jumlah_fase: int,
    w_MS: float,
    w_K: float,
    F_UK: float,
    override_L: dict = None,
    override_BK: dict = None,
    override_tipe: dict = None,
    override_siklus_manual: float = None,
):
    override_L = override_L or {}
    override_BK = override_BK or {}
    override_tipe = override_tipe or {}

    n_fase = max(2, int(round(parse_angka_aman(jumlah_fase, 4, min_val=2, max_val=6))))
    wms_clean = parse_angka_aman(w_MS, 3.0, min_val=0.0)
    wk_clean = parse_angka_aman(w_K, 3.0, min_val=0.0)
    fuk_clean = parse_angka_aman(F_UK, 1.0, min_val=0.1)

    w_hh = n_fase * (wms_clean + wk_clean)

    fase_map = {}
    for idx, p in enumerate(pendekat_aktif):
        if n_fase == 2:
            if p in ("Utara", "Selatan"):
                fase_map[p] = 1
            elif p in ("Timur", "Barat"):
                fase_map[p] = 2
            else:
                fase_map[p] = (idx % 2) + 1
        elif n_fase == 3:
            if p in ("Utara", "Selatan"):
                fase_map[p] = 1 if p == "Utara" else 2
            else:
                fase_map[p] = 3
        else:
            fase_map[p] = (idx % n_fase) + 1

    info_pendekat = []
    rq_j_per_fase = {f: [] for f in range(1, n_fase + 1)}

    for p in pendekat_aktif:
        d = data_input.get(p, DEFAULT_INPUT[p])
        tipe_p = "O" if str(override_tipe.get(p, d.get("tipe", "P"))).upper() == "O" else "P"
        emp = custom_emp_map.get(p, get_emp_pkji(tipe_p))
        e_mp = parse_angka_aman(emp.get("MP"), get_emp_pkji(tipe_p)["MP"], min_val=0.0)
        e_kb = parse_angka_aman(emp.get("KB"), get_emp_pkji(tipe_p)["KB"], min_val=0.0)
        e_sm = parse_angka_aman(emp.get("SM"), get_emp_pkji(tipe_p)["SM"], min_val=0.0)
        e_ktb = parse_angka_aman(emp.get("KTB"), get_emp_pkji(tipe_p)["KTB"], min_val=0.0)

        mp_val = parse_angka_aman(d.get("MP", 0.0), 0.0, min_val=0.0)
        kb_val = parse_angka_aman(d.get("KB", 0.0), 0.0, min_val=0.0)
        sm_val = parse_angka_aman(d.get("SM", 0.0), 0.0, min_val=0.0)
        ktb_val = parse_angka_aman(d.get("KTB", 0.0), 0.0, min_val=0.0)

        q_smp = mp_val * e_mp + kb_val * e_kb + sm_val * e_sm + ktb_val * e_ktb
        L_val = parse_angka_aman(override_L.get(p, d.get("L", DEFAULT_INPUT[p]["L"])), 7.0, min_val=0.5)
        bk_val = parse_angka_aman(override_BK.get(p, d.get("L_BKiJT", DEFAULT_INPUT[p]["L_BKiJT"])), 0.0, min_val=0.0)
        L_E = hitung_le_efektif(L_val, bk_val, d.get("L_E_manual", None))
        J_0 = 600.0 * L_E
        J = J_0 * fuk_clean
        rq_j = (q_smp / J) if J > 0 else 0.0
        f_ke = fase_map[p]
        rq_j_per_fase.setdefault(f_ke, []).append((p, rq_j))

        info_pendekat.append({
            "Pendekat": p,
            "Tipe": tipe_p,
            "Fase": f_ke,
            "MP": mp_val, "KB": kb_val, "SM": sm_val, "KTB": ktb_val,
            "emp_MP": e_mp, "emp_KB": e_kb, "emp_SM": e_sm, "emp_KTB": e_ktb,
            "L (m)": L_val,
            "L_BKiJT (m)": bk_val,
            "L_E (m)": L_E,
            "J_0 (smp/jam)": J_0,
            "F_UK": fuk_clean,
            "J (smp/jam)": J,
            "Q (smp/jam)": q_smp,
            "Rq/J": rq_j,
        })

    kritis_per_fase = {}
    penentu_per_fase = {}
    for f in range(1, n_fase + 1):
        daftar_f = rq_j_per_fase.get(f, [])
        if daftar_f:
            p_max, val_max = max(daftar_f, key=lambda item: item[1])
            kritis_per_fase[f] = val_max
            penentu_per_fase[f] = p_max
        else:
            kritis_per_fase[f] = 0.0
            penentu_per_fase[f] = "-"

    ras = float(sum(aman_float(v, 0.0, min_val=0.0) for v in kritis_per_fase.values()))
    if not np.isfinite(ras) or ras < 0.0:
        ras = 0.0
    if ras >= 0.95:
        s0 = max(w_hh + 20.0, 120.0)
        catatan_ras = (
            f"RAS = {ras:.3f} (≥ 0,95 — kondisi jenuh/kritis; waktu siklus minimum {s0:.1f} dtk ditetapkan aman agar pembagian fase & evaluasi tetap berjalan tanpa error)."
        )
    else:
        s0 = (1.5 * w_hh + 5.0) / max(0.05, (1.0 - ras))
        catatan_ras = "RAS < 0,90 (memenuhi syarat perancangan siklus metode Webster)."

    if override_siklus_manual is not None and parse_angka_aman(override_siklus_manual, 0.0) > 0:
        s_terpilih = parse_angka_aman(override_siklus_manual, 80.0, min_val=20.0)
    else:
        s_terpilih = float(np.ceil(s0 / 5.0) * 5.0) if s0 > 0 else max(w_hh + 20.0, 60.0)
    s_terpilih = max(s_terpilih, w_hh + (n_fase * 7.0))

    hijau_efektif_total = max(n_fase * 7.0, s_terpilih - w_hh)

    wh_per_fase = {}
    for f in range(1, n_fase + 1):
        if ras > 1e-9:
            rf_i = kritis_per_fase[f] / ras
            wh_per_fase[f] = round(hijau_efektif_total * rf_i, 1)
        else:
            wh_per_fase[f] = round(hijau_efektif_total / n_fase, 1)

    rows_apill = []
    detail_apill_map = {}

    for item in info_pendekat:
        p = item["Pendekat"]
        f_ke = item["Fase"]
        wh_p = wh_per_fase.get(f_ke, 15.0)
        q_smp = item["Q (smp/jam)"]
        J = item["J (smp/jam)"]
        L_E = item["L_E (m)"]
        rq_j = item["Rq/J"]
        rf_p = (rq_j / ras) if ras > 1e-9 else (1.0 / n_fase)

        rh = max(0.05, min(0.95, wh_p / s_terpilih)) if s_terpilih > 0 else 0.0
        C_p = J * rh
        DJ_p = (q_smp / C_p) if C_p > 0 else 0.0

        if DJ_p > 0.5 and C_p > 0:
            nq1 = 0.25 * C_p * ((DJ_p - 1.0) + np.sqrt((DJ_p - 1.0) ** 2 + (8.0 * (DJ_p - 0.5) / C_p)))
        else:
            nq1 = 0.0

        penj_ant = max(0.05, 1.0 - min(0.95, DJ_p * rh))
        nq2 = ((1.0 - rh) / penj_ant) * (q_smp / 3600.0) * max(0.0, (s_terpilih - wh_p))
        nq_tot = nq1 + nq2
        pa_m = (nq_tot * 20.0) / L_E if L_E > 0 else 0.0

        rkh = min(1.0, max(0.0, 0.9 * ((1.0 - rh) / penj_ant)))
        nkh = q_smp * rkh

        t_ll = ((0.5 * s_terpilih * ((1.0 - rh) ** 2)) / penj_ant) + ((nq1 * 3600.0 / C_p) if C_p > 0 else 0.0)
        t_g = (1.0 - rkh) * 4.0 + rkh * 6.0
        t_tot = t_ll + t_g
        los_p = tentukan_los_dari_tundaan(t_tot)

        rows_apill.append({
            "Pendekat": p,
            "Tipe": item["Tipe"],
            "Fase": f"Fase {f_ke}",
            "L_E (m)": round(L_E, 2),
            "J_0 (smp/jam)": round(item["J_0 (smp/jam)"], 1),
            "J (smp/jam)": round(J, 1),
            "Q (smp/jam)": round(q_smp, 1),
            "Rq/J": round(rq_j, 3),
            "RF": round(rf_p, 3),
            "w_H (s)": round(wh_p, 1),
            "C (smp/jam)": round(C_p, 1),
            "DJ": round(DJ_p, 3),
            "Nq (smp)": round(nq_tot, 2),
            "PA (m)": round(pa_m, 1),
            "RKH": round(rkh, 3),
            "NKH (smp)": round(nkh, 1),
            "T_LL (s/smp)": round(t_ll, 2),
            "T_G (s/smp)": round(t_g, 2),
            "Tundaan (s/smp)": round(t_tot, 2),
            "LOS": los_p,
        })

        detail_apill_map[p] = {
            "tipe": item["Tipe"],
            "fase": f_ke,
            "MP": item["MP"], "KB": item["KB"], "SM": item["SM"], "KTB": item["KTB"],
            "emp_MP": item["emp_MP"], "emp_KB": item["emp_KB"], "emp_SM": item["emp_SM"], "emp_KTB": item["emp_KTB"],
            "L": item["L (m)"], "L_BKiJT": item["L_BKiJT (m)"], "L_E": L_E,
            "J_0": item["J_0 (smp/jam)"], "F_UK": item["F_UK"], "J": J,
            "Q_smp": q_smp, "Rq_J": rq_j, "RAS": ras, "RF": rf_p,
            "w_H": wh_p, "s_terpilih": s_terpilih, "s0": s0, "w_HH": w_hh,
            "hijau_efektif_total": hijau_efektif_total,
            "kritis_fase": kritis_per_fase.get(f_ke, rq_j),
            "penentu_fase": penentu_per_fase.get(f_ke, p),
            "rh": rh, "C": C_p, "DJ": DJ_p,
            "NQ1": nq1, "NQ2": nq2, "NQ_total": nq_tot, "PA": pa_m,
            "RKH": rkh, "NKH": nkh, "T_LL": t_ll, "T_G": t_g, "T_total": t_tot,
            "LOS": los_p,
        }

    return {
        "df_apill": pd.DataFrame(rows_apill),
        "detail_per_pendekat": detail_apill_map,
        "n_fase": n_fase,
        "w_MS": wms_clean,
        "w_K": wk_clean,
        "w_HH": float(w_hh),
        "kritis_per_fase": kritis_per_fase,
        "penentu_per_fase": penentu_per_fase,
        "ras": float(ras),
        "s0": float(s0),
        "s_terpilih": float(s_terpilih),
        "hijau_efektif_total": float(hijau_efektif_total),
        "wh_per_fase": wh_per_fase,
        "catatan_ras": catatan_ras,
    }


def hitung_perbandingan_skenario_fase(
    data_input: dict,
    custom_emp_map: dict,
    pendekat_aktif: list,
    w_MS: float,
    w_K: float,
    F_UK: float,
    override_L: dict = None,
    override_BK: dict = None,
    override_tipe: dict = None,
    override_siklus_manual: float = None,
    daftar_fase: list = None,
):
    daftar_fase = daftar_fase or [2, 3, 4]
    rows_band_fase = []
    detail_skenario = []

    for f_opt in daftar_fase:
        res_f = hitung_perencanaan_apill_webster(
            data_input=data_input,
            custom_emp_map=custom_emp_map,
            pendekat_aktif=pendekat_aktif,
            jumlah_fase=f_opt,
            w_MS=w_MS,
            w_K=w_K,
            F_UK=F_UK,
            override_L=override_L,
            override_BK=override_BK,
            override_tipe=override_tipe,
            override_siklus_manual=override_siklus_manual,
        )
        res_f_d = aman_dict(res_f)
        df_f = res_f_d.get("df_apill") if isinstance(res_f_d.get("df_apill"), pd.DataFrame) else pd.DataFrame()
        max_dj_f = round(aman_float(df_f["DJ"].max() if (not df_f.empty and "DJ" in df_f.columns) else 0.0, 0.0, min_val=0.0), 3)
        max_pa_f = round(aman_float(df_f["PA (m)"].max() if (not df_f.empty and "PA (m)" in df_f.columns) else 0.0, 0.0, min_val=0.0), 1)
        rkh_avg_f = round(aman_float(df_f["RKH"].mean() if (not df_f.empty and "RKH" in df_f.columns) else 0.0, 0.0, min_val=0.0), 3)
        nkh_sum_f = round(aman_float(df_f["NKH (smp)"].sum() if (not df_f.empty and "NKH (smp)" in df_f.columns) else 0.0, 0.0, min_val=0.0), 1)
        tundaan_avg_f = round(aman_float(df_f["Tundaan (s/smp)"].mean() if (not df_f.empty and "Tundaan (s/smp)" in df_f.columns) else 0.0, 0.0, min_val=0.0), 2)
        los_worst_f = str(df_f["LOS"].max()) if (not df_f.empty and "LOS" in df_f.columns and not df_f["LOS"].dropna().empty) else ("F" if max_dj_f >= 1.0 else "A")

        rows_band_fase.append({
            "Pengaturan Fase": f"{f_opt} Fase",
            "WHH (s)": round(aman_float(res_f_d.get("w_HH"), 0.0, min_val=0.0), 1),
            "RAS": round(aman_float(res_f_d.get("ras"), 0.0, min_val=0.0), 3),
            "Siklus Webster s (s)": round(aman_float(res_f_d.get("s_terpilih"), 60.0, min_val=0.0), 1),
            "Max DJ": max_dj_f,
            "Max PA (m)": max_pa_f,
            "RKH Rata-rata": rkh_avg_f,
            "Total NKH (smp)": nkh_sum_f,
            "Tundaan Rata-rata (s/smp)": tundaan_avg_f,
            "LOS Terburuk": los_worst_f,
        })

        detail_skenario.append({
            "fase": f_opt,
            "label": f"{f_opt} Fase",
            "layak_dj": max_dj_f <= 0.85,
            "max_dj": max_dj_f,
            "tundaan_avg": tundaan_avg_f,
            "max_pa": max_pa_f,
            "siklus": round(res_f["s_terpilih"], 1),
            "los_worst": los_worst_f,
        })

    df_fase = pd.DataFrame(rows_band_fase)
    kandidat_layak = [s for s in detail_skenario if s["layak_dj"]]
    kumpulan_pilihan = kandidat_layak if kandidat_layak else detail_skenario
    terbaik = min(kumpulan_pilihan, key=lambda x: (x["tundaan_avg"], x["max_dj"], x["max_pa"])) if kumpulan_pilihan else None

    return df_fase, terbaik


# ==========================================
# INSPEKTUR RUMUS & SUBSTITUSI SA-IV & SA-V
# ==========================================
OPSI_INSPEKTUR_SA = [
    "L_E", "J_0", "J", "Q", "Rq/J", "RF", "w_H", "C",
    "DJ", "Nq", "PA", "RKH", "NKH",
    "T_LL", "T_G", "T", "LOS"
]

QUICK_PARAMS_INSPEKTUR = [
    "L_E", "J_0", "J", "Q", "w_H", "C", "DJ", "Nq", "PA", "RKH", "NKH", "T", "LOS"
]


def render_inspektur_rumus_apill(param_key: str, det: dict, label_pendekat: str):
    key_norm = "Nq" if str(param_key).startswith("Nq") else str(param_key)
    d = det or {}
    L_val = parse_angka_aman(d.get("L"), 7.0)
    bk_val = parse_angka_aman(d.get("L_BKiJT"), 0.0)
    le_val = parse_angka_aman(d.get("L_E"), max(0.5, L_val - bk_val))
    j0_val = parse_angka_aman(d.get("J_0"), 600.0 * le_val)
    fuk_val = parse_angka_aman(d.get("F_UK"), 1.0)
    j_val = parse_angka_aman(d.get("J"), j0_val * fuk_val)

    mp_val = parse_angka_aman(d.get("MP"), 0.0)
    kb_val = parse_angka_aman(d.get("KB"), 0.0)
    sm_val = parse_angka_aman(d.get("SM"), 0.0)
    ktb_val = parse_angka_aman(d.get("KTB"), 0.0)
    emp_mp = parse_angka_aman(d.get("emp_MP"), 1.0)
    emp_kb = parse_angka_aman(d.get("emp_KB"), 1.3)
    emp_sm = parse_angka_aman(d.get("emp_SM"), 0.2)
    emp_ktb = parse_angka_aman(d.get("emp_KTB"), 0.0)
    q_val = parse_angka_aman(d.get("Q_smp"), mp_val * emp_mp + kb_val * emp_kb + sm_val * emp_sm + ktb_val * emp_ktb)

    rqj_val = parse_angka_aman(d.get("Rq_J"), (q_val / j_val) if j_val > 0 else 0.0)
    ras_val = parse_angka_aman(d.get("RAS"), rqj_val)
    rf_val = parse_angka_aman(d.get("RF"), 0.0)
    f_ke = int(round(parse_angka_aman(d.get("fase"), 1)))
    kritis_f = parse_angka_aman(d.get("kritis_fase"), rqj_val)
    wh_tot = parse_angka_aman(d.get("hijau_efektif_total"), 0.0)
    wh_val = parse_angka_aman(d.get("w_H"), 15.0)
    cs_val = max(1.0, parse_angka_aman(d.get("s_terpilih"), 60.0))
    rh_val = parse_angka_aman(d.get("rh"), max(0.05, min(0.95, wh_val / cs_val)))
    c_val = parse_angka_aman(d.get("C"), j_val * rh_val)
    dj_val = parse_angka_aman(d.get("DJ"), (q_val / c_val) if c_val > 0 else 0.0)

    nq1_val = parse_angka_aman(d.get("NQ1"), 0.0)
    nq2_val = parse_angka_aman(d.get("NQ2"), 0.0)
    nq_tot_val = parse_angka_aman(d.get("NQ_total"), nq1_val + nq2_val)
    pa_val = parse_angka_aman(d.get("PA"), (nq_tot_val * 20.0) / le_val if le_val > 0 else 0.0)

    rkh_val = parse_angka_aman(d.get("RKH"), 0.0)
    nkh_val = parse_angka_aman(d.get("NKH"), q_val * rkh_val)
    t_ll_val = parse_angka_aman(d.get("T_LL"), 0.0)
    t_g_val = parse_angka_aman(d.get("T_G"), 0.0)
    t_tot_val = parse_angka_aman(d.get("T_total"), t_ll_val + t_g_val)
    los_val = str(d.get("LOS") or tentukan_los_dari_tundaan(t_tot_val))

    if key_norm == "L_E":
        rumus_txt = "L_E = L - L_BKiJT  (batas minimum L_E = 0,50 m; bila di-override manual mengikuti nilai L_E manual)"
        sub_txt = (
            f"L = {L_val:.2f} m,  L_BKiJT = {bk_val:.2f} m\n"
            f"Substitusi: max(0,50 ; {L_val:.2f} - {bk_val:.2f}) = {max(0.5, L_val - bk_val):.2f} m"
        )
        hasil_txt = f"L_E = {le_val:.2f} m (ditampilkan di tabel: {le_val:.2f} m)"
    elif key_norm == "J_0":
        rumus_txt = "J_0 = 600 × L_E  (smp/jam hijau)"
        sub_txt = f"L_E = {le_val:.2f} m\nSubstitusi: 600 × {le_val:.2f} = {j0_val:.2f} smp/jam"
        hasil_txt = f"J_0 = {j0_val:.1f} smp/jam (ditampilkan di tabel: {j0_val:.1f} smp/jam)"
    elif key_norm == "J":
        rumus_txt = "J = J_0 × F_UK  (smp/jam hijau)"
        sub_txt = f"J_0 = {j0_val:.2f} smp/jam,  F_UK = {fuk_val:.2f}\nSubstitusi: {j0_val:.2f} × {fuk_val:.2f} = {j_val:.2f} smp/jam"
        hasil_txt = f"J = {j_val:.1f} smp/jam (ditampilkan di tabel: {j_val:.1f} smp/jam)"
    elif key_norm == "Q":
        rumus_txt = "Q = (MP × eMP_MP) + (KB × eMP_KB) + (SM × eMP_SM) + (KTB × eMP_KTB)  (smp/jam)"
        sub_txt = (
            f"MP: {mp_val:.1f} × {emp_mp:.2f} = {mp_val * emp_mp:.2f} smp/jam | "
            f"KB: {kb_val:.1f} × {emp_kb:.2f} = {kb_val * emp_kb:.2f} smp/jam\n"
            f"SM: {sm_val:.1f} × {emp_sm:.2f} = {sm_val * emp_sm:.2f} smp/jam | "
            f"KTB: {ktb_val:.1f} × {emp_ktb:.2f} = {ktb_val * emp_ktb:.2f} smp/jam"
        )
        hasil_txt = f"Q = {q_val:.2f} smp/jam (ditampilkan di tabel: {q_val:.1f} smp/jam)"
    elif key_norm == "Rq/J":
        rumus_txt = "Rq/J = Q / J  (rasio arus terhadap arus jenuh tersesuaikan; 0 bila J ≤ 0)"
        sub_txt = f"Q = {q_val:.2f} smp/jam,  J = {j_val:.2f} smp/jam\nSubstitusi: {q_val:.2f} / {j_val:.2f} = {rqj_val:.4f}"
        hasil_txt = f"Rq/J = {rqj_val:.3f} (ditampilkan di tabel: {rqj_val:.3f})"
    elif key_norm == "RF":
        rumus_txt = "RF_fase = (Rq/J)_kritis,fase / RAS ;  RF_pendekat = (Rq/J)_pendekat / RAS  (bila RAS > 0)"
        sub_txt = (
            f"Fase aktif: Fase {f_ke},  (Rq/J)_kritis,fase = {kritis_f:.4f},  (Rq/J)_pendekat = {rqj_val:.4f},  RAS = {ras_val:.4f}\n"
            + (f"Substitusi: {rqj_val:.4f} / {ras_val:.4f} = {rf_val:.4f}" if ras_val > 1e-9 else "Substitusi: RAS = 0 → proporsi merata antar fase")
        )
        hasil_txt = f"RF = {rf_val:.3f} (ditampilkan di tabel: {rf_val:.3f})"
    elif key_norm == "w_H":
        rumus_txt = "w_H,fase = g_total × ((Rq/J)_kritis,fase / RAS)  (dibulatkan 0,1 detik; g_total = s - WHH)"
        sub_txt = (
            f"Fase {f_ke}: g_total = {wh_tot:.1f} dtk,  (Rq/J)_kritis,fase = {kritis_f:.4f},  RAS = {ras_val:.4f}\n"
            + (f"Substitusi: {wh_tot:.1f} × ({kritis_f:.4f} / {ras_val:.4f}) ≈ {wh_val:.1f} dtk" if ras_val > 1e-9 else f"Substitusi: {wh_val:.1f} dtk")
        )
        hasil_txt = f"w_H = {wh_val:.1f} detik (ditampilkan di tabel: {wh_val:.1f} s)"
    elif key_norm == "C":
        rumus_txt = "C = J × (w_H / s)  dengan rasio hijau dibatasi rentang [0,05 ; 0,95]  (smp/jam)"
        sub_txt = (
            f"J = {j_val:.2f} smp/jam,  w_H = {wh_val:.1f} dtk,  s = {cs_val:.1f} dtk,  rasio hijau (rh) = {rh_val:.3f}\n"
            f"Substitusi: {j_val:.2f} × {rh_val:.3f} = {c_val:.2f} smp/jam"
        )
        hasil_txt = f"C = {c_val:.1f} smp/jam (ditampilkan di tabel: {c_val:.1f} smp/jam)"
    elif key_norm == "DJ":
        rumus_txt = "DJ = Q / C  (0 bila C ≤ 0)"
        sub_txt = (
            f"Q = {q_val:.2f} smp/jam,  C = {c_val:.2f} smp/jam\n"
            + (f"Substitusi: {q_val:.2f} / {c_val:.2f} = {dj_val:.4f}" if c_val > 0 else "Substitusi: C = 0 → DJ = 0,000")
        )
        status_dj_txt = "MELEBIHI ambang kritis (> 0,85)" if dj_val > 0.85 else "MASIH LAYAK (≤ 0,85)"
        hasil_txt = f"DJ = {dj_val:.3f} (ditampilkan di tabel: {dj_val:.3f}) — {status_dj_txt}"
    elif key_norm == "Nq":
        rumus_txt = (
            "NQ1 = 0,25 × C × [(DJ - 1) + sqrt((DJ - 1)² + 8(DJ - 0,5)/C)]  jika DJ > 0,5 dan C > 0; selain itu 0\n"
            "NQ2 = [(1 - rh) / (1 - min(0,95 ; DJ × rh))] × (Q / 3600) × max(0 ; s - w_H)\n"
            "NQ_total = NQ1 + NQ2  (smp)"
        )
        sub_txt = (
            f"NQ1: DJ = {dj_val:.3f} ({'DJ > 0,5' if dj_val > 0.5 else 'DJ ≤ 0,5 → NQ1 = 0,000'}), C = {c_val:.2f} smp/jam → NQ1 = {nq1_val:.3f} smp\n"
            f"NQ2: rh = {rh_val:.3f}, Q = {q_val:.2f} smp/jam, (s - w_H) = {max(0.0, cs_val - wh_val):.1f} dtk → NQ2 = {nq2_val:.3f} smp\n"
            f"Substitusi NQ_total: {nq1_val:.3f} + {nq2_val:.3f} = {nq_tot_val:.3f} smp"
        )
        hasil_txt = f"NQ1 = {nq1_val:.2f} smp, NQ2 = {nq2_val:.2f} smp, Nq total = {nq_tot_val:.2f} smp (ditampilkan di tabel: {nq_tot_val:.2f} smp)"
    elif key_norm == "PA":
        rumus_txt = "PA = (NQ_total × 20) / L_E  (meter; 0 bila L_E ≤ 0)"
        sub_txt = (
            f"NQ_total = {nq_tot_val:.3f} smp,  L_E = {le_val:.2f} m (asumsi 20 m/smp)\n"
            f"Substitusi: ({nq_tot_val:.3f} × 20) / {le_val:.2f} = {pa_val:.2f} m"
        )
        hasil_txt = f"PA = {pa_val:.1f} m (ditampilkan di tabel: {pa_val:.1f} m)"
    elif key_norm == "RKH":
        penj_val = max(0.05, 1.0 - min(0.95, dj_val * rh_val))
        rumus_txt = "RKH = min(1,00 ; max(0,00 ; 0,90 × ((1 - rh) / (1 - min(0,95 ; DJ × rh)))))"
        sub_txt = (
            f"rh = {rh_val:.3f},  DJ = {dj_val:.3f},  penyebut = {penj_val:.3f}\n"
            f"Substitusi: 0,90 × ((1 - {rh_val:.3f}) / {penj_val:.3f}) = {rkh_val:.4f}"
        )
        hasil_txt = f"RKH = {rkh_val:.3f} (ditampilkan di tabel: {rkh_val:.3f})"
    elif key_norm == "NKH":
        rumus_txt = "NKH = Q × RKH  (smp)"
        sub_txt = f"Q = {q_val:.2f} smp/jam,  RKH = {rkh_val:.4f}\nSubstitusi: {q_val:.2f} × {rkh_val:.4f} = {nkh_val:.2f} smp"
        hasil_txt = f"NKH = {nkh_val:.1f} smp (ditampilkan di tabel: {nkh_val:.1f} smp)"
    elif key_norm == "T_LL":
        penj_val = max(0.05, 1.0 - min(0.95, dj_val * rh_val))
        suku1 = (0.5 * cs_val * ((1.0 - rh_val) ** 2)) / penj_val
        suku2 = (nq1_val * 3600.0 / c_val) if c_val > 0 else 0.0
        rumus_txt = "T_LL = ((0,5 × s × (1 - rh)²) / (1 - min(0,95 ; DJ × rh))) + ((NQ1 × 3600) / C)  (detik/smp)"
        sub_txt = (
            f"s = {cs_val:.1f} dtk,  rh = {rh_val:.3f},  penyebut = {penj_val:.3f} → suku 1 = {suku1:.2f} dtk/smp\n"
            f"NQ1 = {nq1_val:.3f} smp,  C = {c_val:.2f} smp/jam → suku 2 = {suku2:.2f} dtk/smp"
        )
        hasil_txt = f"T_LL = {t_ll_val:.2f} detik/smp (ditampilkan di tabel: {t_ll_val:.2f} s/smp)"
    elif key_norm == "T_G":
        rumus_txt = "T_G = (1 - RKH) × 4 + RKH × 6  (detik/smp)"
        sub_txt = (
            f"RKH = {rkh_val:.4f}\n"
            f"Substitusi: (1 - {rkh_val:.4f}) × 4 + {rkh_val:.4f} × 6 = {t_g_val:.2f} dtk/smp"
        )
        hasil_txt = f"T_G = {t_g_val:.2f} detik/smp (ditampilkan di tabel: {t_g_val:.2f} s/smp)"
    elif key_norm == "T":
        rumus_txt = "T = T_LL + T_G  (tundaan rata-rata per smp, detik/smp)"
        sub_txt = f"T_LL = {t_ll_val:.2f} detik/smp,  T_G = {t_g_val:.2f} detik/smp\nSubstitusi: {t_ll_val:.2f} + {t_g_val:.2f} = {t_tot_val:.2f} detik/smp"
        hasil_txt = f"T = {t_tot_val:.2f} detik/smp (ditampilkan di tabel: {t_tot_val:.2f} s/smp; LOS {los_val})"
    else:  # LOS
        rumus_txt = (
            "LOS ditentukan dari T = T_LL + T_G:\n"
            "A (≤ 5,0) | B (> 5,0–15,0) | C (> 15,0–25,0) | D (> 25,0–40,0) | E (> 40,0–60,0) | F (> 60,0 detik/smp)"
        )
        sub_txt = f"T_LL = {t_ll_val:.2f} detik/smp,  T_G = {t_g_val:.2f} detik/smp\nSubstitusi: T = {t_ll_val:.2f} + {t_g_val:.2f} = {t_tot_val:.2f} detik/smp"
        hasil_txt = f"LOS = {los_val} (berdasarkan tundaan T = {t_tot_val:.2f} detik/smp)"

    st.markdown(
        f"""
        <div class="inspector-card">
            <h4 style="margin-top:0; margin-bottom:12px;">🔍 Detail Perhitungan: <strong>{html_lib.escape(key_norm)}</strong> — {html_lib.escape(label_pendekat)}</h4>
            <div class="inspector-step">
                <div class="inspector-step-title">1. Rumus (PKJI 2023)</div>
                <div class="inspector-step-body">{html_lib.escape(rumus_txt)}</div>
            </div>
            <div class="inspector-step">
                <div class="inspector-step-title">2. Substitusi Angka</div>
                <div class="inspector-step-body">{html_lib.escape(sub_txt)}</div>
            </div>
            <div class="inspector-step" style="margin-bottom:0;">
                <div class="inspector-step-title">3. Hasil Akhir</div>
                <div class="inspector-step-body" style="font-weight:800;">{html_lib.escape(hasil_txt)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )


# ==========================================
# TEMPLATE EXCEL (.XLSX) & PARSER UPLOAD (.XLSX / .CSV)
# ==========================================
def buat_template_excel_survei(pendekat_aktif: list, data_input: dict, interval_data: dict, jml_interval: int, durasi_menit: int) -> bytes:
    wb = io.BytesIO()
    with pd.ExcelWriter(wb, engine="openpyxl") as writer:
        book = writer.book

        rows_geo = []
        for p in pendekat_aktif:
            d = data_input.get(p, DEFAULT_INPUT[p])
            l_v = parse_angka_aman(d.get("L", 7.0), 7.0, min_val=0.5)
            bk_v = parse_angka_aman(d.get("L_BKiJT", 0.0), 0.0, min_val=0.0)
            le_man = d.get("L_E_manual", None)
            rows_geo.append({
                "Pendekat": p,
                "Tipe_Pendekat": "O" if str(d.get("tipe", "P")).upper() == "O" else "P",
                "Lebar_L_m": round(l_v, 2),
                "Lebar_BKiJT_m": round(bk_v, 2),
                "Lebar_Efektif_LE_m": round(parse_angka_aman(le_man, max(0.5, l_v - bk_v), min_val=0.5), 2) if le_man is not None else "",
                "Waktu_Hijau_Awal_wH_s": round(parse_angka_aman(d.get("w_H", 25.0), 25.0, min_val=0.0), 1),
            })
        pd.DataFrame(rows_geo).to_excel(writer, sheet_name="Geometri_Pendekat", index=False)

        rows_vol = []
        for p in pendekat_aktif:
            baris_p = interval_data.get(p, [])[:jml_interval]
            for idx_i in range(jml_interval):
                b = baris_p[idx_i] if idx_i < len(baris_p) else {"MP": 0, "KB": 0, "SM": 0, "KTB": 0}
                m0 = idx_i * durasi_menit
                m1 = (idx_i + 1) * durasi_menit
                rows_vol.append({
                    "Pendekat": p,
                    "Interval": idx_i + 1,
                    "Slot_Waktu": f"{m0:02d}:{0:02d}" if m0 < 60 else f"{m0//60:02d}:{m0%60:02d}",
                    "Rentang_Menit": f"{m0:02d}-{m1:02d} mnt",
                    "MP": int(round(parse_angka_aman(b.get("MP", 0), 0.0, min_val=0.0))),
                    "KB": int(round(parse_angka_aman(b.get("KB", 0), 0.0, min_val=0.0))),
                    "SM": int(round(parse_angka_aman(b.get("SM", 0), 0.0, min_val=0.0))),
                    "KTB": int(round(parse_angka_aman(b.get("KTB", 0), 0.0, min_val=0.0))),
                })
        pd.DataFrame(rows_vol).to_excel(writer, sheet_name="Volume_Interval", index=False)

        df_panduan = pd.DataFrame({
            "Kolom / Aturan": [
                "Pendekat",
                "Tipe_Pendekat",
                "Lebar_L_m & Lebar_BKiJT_m",
                "Lebar_Efektif_LE_m",
                "Waktu_Hijau_Awal_wH_s",
                "MP, KB, SM, KTB",
                "Format File"
            ],
            "Keterangan Pengisian": [
                f"Gunakan arah pendekat aktif: {', '.join(pendekat_aktif)} (mendukung alias seperti Utara/N, Selatan/S, Timur/E, Barat/W).",
                "Isi 'P' (Terlindung) atau 'O' (Terlawan).",
                "Angka positif/nol dalam meter (titik atau koma desimal didukung).",
                "Kosongkan agar dihitung otomatis (L - L_BKiJT), atau isi angka bila ingin di-override manual.",
                "Waktu hijau awal dalam detik (>= 0).",
                "Jumlah kendaraan per interval/slot: MP (Mobil Penumpang), KB (Kendaraan Berat), SM (Sepeda Motor), KTB (Kendaraan Tidak Bermotor).",
                "Simpan sebagai .xlsx (bisa multi-sheet Geometri_Pendekat & Volume_Interval) atau .csv."
            ]
        })
        df_panduan.to_excel(writer, sheet_name="Petunjuk_Pengisian", index=False)

        for ws in book.worksheets:
            for col_idx in range(1, ws.max_column + 1):
                col_let = get_column_letter(col_idx)
                max_len = max(len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(1, ws.max_row + 1))
                ws.column_dimensions[col_let].width = max(14, min(48, max_len + 4))

    return wb.getvalue()


def cocokkan_arah_pendekat(raw_val: str):
    s = str(raw_val or "").strip().lower()
    if not s:
        return None
    for p in SEMUA_PENDEKAT:
        if s == p.lower() or s.startswith(p.lower() + " ") or s.startswith(p.lower() + "—") or s.startswith(p.lower() + "-"):
            return p
    alias_map = {
        "u": "Utara", "ut": "Utara", "north": "Utara", "n": "Utara",
        "s": "Selatan", "sel": "Selatan", "south": "Selatan",
        "t": "Timur", "tim": "Timur", "east": "Timur", "e": "Timur",
        "b": "Barat", "bar": "Barat", "west": "Barat", "w": "Barat",
    }
    return alias_map.get(s)


def parse_file_survei_upload(uploaded_file, pendekat_aktif: list, jml_interval_aktif: int):
    nama_file = str(uploaded_file.name or "")
    ext = os.path.splitext(nama_file)[1].lower()
    raw_bytes = uploaded_file.getvalue()

    sheets_dict = {}
    if ext == ".csv":
        try:
            df_csv = pd.read_csv(io.BytesIO(raw_bytes))
            sheets_dict["Data_CSV"] = df_csv
        except Exception:
            df_csv = pd.read_csv(io.BytesIO(raw_bytes), sep=";")
            sheets_dict["Data_CSV"] = df_csv
    elif ext in (".xlsx", ".xls"):
        xls = pd.ExcelFile(io.BytesIO(raw_bytes))
        for sh in xls.sheet_names:
            sheets_dict[sh] = xls.parse(sh)
    else:
        return None, f"Format file '{ext}' belum didukung. Gunakan file template .xlsx atau .csv."

    if not sheets_dict:
        return None, "File tidak berisi data atau sheet yang dapat dibaca."

    geo_updates = {}
    vol_per_pendekat = {p: [] for p in SEMUA_PENDEKAT}
    catatan_kolom = []
    baris_terbaca = 0

    for sh_name, df_sh in sheets_dict.items():
        if df_sh is None or df_sh.empty:
            continue
        col_lookup = {normalisasi_nama_kolom(c): c for c in df_sh.columns}

        col_pendekat = next(
            (col_lookup[k] for k in ["pendekat", "arah", "lengan", "pendekat_arah", "nama_pendekat"] if k in col_lookup),
            None
        )
        col_mp = next(
            (col_lookup[k] for k in ["mp", "mobil_penumpang", "mp_kend", "lv", "hv_mp"] if k in col_lookup),
            None
        )
        col_kb = next(
            (col_lookup[k] for k in ["kb", "kendaraan_berat", "kb_kend", "bus", "truk", "hv"] if k in col_lookup),
            None
        )
        col_sm = next(
            (col_lookup[k] for k in ["sm", "sepeda_motor", "sm_kend", "mc"] if k in col_lookup),
            None
        )
        col_ktb = next(
            (col_lookup[k] for k in ["ktb", "kendaraan_tidak_bermotor", "ktb_kend", "um", "becak", "sepeda"] if k in col_lookup),
            None
        )
        col_tipe = next(
            (col_lookup[k] for k in ["tipe_pendekat", "tipe", "jenis_pendekat", "p_o"] if k in col_lookup),
            None
        )
        col_l = next(
            (col_lookup[k] for k in ["lebar_l_m", "lebar_l", "l_m", "l", "lebar_pendekat_m", "lebar_pendekat"] if k in col_lookup),
            None
        )
        col_bk = next(
            (col_lookup[k] for k in ["lebar_bkijt_m", "lebar_bkijt", "bkijt_m", "bkijt", "bk"] if k in col_lookup),
            None
        )
        col_le = next(
            (col_lookup[k] for k in ["lebar_efektif_le_m", "lebar_efektif_l_e_m", "lebar_efektif", "l_e_m", "l_e", "le"] if k in col_lookup),
            None
        )
        col_wh = next(
            (col_lookup[k] for k in ["waktu_hijau_awal_w_h_s", "waktu_hijau_awal_wh_s", "waktu_hijau_w_h_s", "w_h_s", "w_h", "wh", "waktu_hijau"] if k in col_lookup),
            None
        )

        if col_pendekat is None:
            catatan_kolom.append(f"Sheet '{sh_name}' dilewati karena tidak memiliki kolom arah 'Pendekat'.")
            continue

        for _, r in df_sh.iterrows():
            arah_cocok = cocokkan_arah_pendekat(r.get(col_pendekat))
            if not arah_cocok:
                continue

            ada_vol = any(c is not None and pd.notna(r.get(c)) for c in [col_mp, col_kb, col_sm, col_ktb])
            if ada_vol:
                vol_per_pendekat[arah_cocok].append({
                    "MP": max(0, int(round(parse_angka_aman(r.get(col_mp) if col_mp else 0, 0.0, min_val=0.0)))),
                    "KB": max(0, int(round(parse_angka_aman(r.get(col_kb) if col_kb else 0, 0.0, min_val=0.0)))),
                    "SM": max(0, int(round(parse_angka_aman(r.get(col_sm) if col_sm else 0, 0.0, min_val=0.0)))),
                    "KTB": max(0, int(round(parse_angka_aman(r.get(col_ktb) if col_ktb else 0, 0.0, min_val=0.0)))),
                })
                baris_terbaca += 1

            ada_geo = any(c is not None and pd.notna(r.get(c)) and str(r.get(c)).strip() != "" for c in [col_tipe, col_l, col_bk, col_le, col_wh])
            if ada_geo:
                g_upd = geo_updates.setdefault(arah_cocok, {})
                if col_tipe and pd.notna(r.get(col_tipe)):
                    t_str = str(r.get(col_tipe)).strip().upper()
                    if t_str.startswith("O"):
                        g_upd["tipe"] = "O"
                    elif t_str.startswith("P"):
                        g_upd["tipe"] = "P"
                if col_l and pd.notna(r.get(col_l)) and str(r.get(col_l)).strip() != "":
                    g_upd["L"] = round(parse_angka_aman(r.get(col_l), 7.0, min_val=0.5), 2)
                if col_bk and pd.notna(r.get(col_bk)) and str(r.get(col_bk)).strip() != "":
                    g_upd["L_BKiJT"] = round(parse_angka_aman(r.get(col_bk), 0.0, min_val=0.0), 2)
                if col_le and pd.notna(r.get(col_le)) and str(r.get(col_le)).strip() != "":
                    g_upd["L_E_manual"] = round(parse_angka_aman(r.get(col_le), 5.0, min_val=0.5), 2)
                if col_wh and pd.notna(r.get(col_wh)) and str(r.get(col_wh)).strip() != "":
                    g_upd["w_H"] = round(parse_angka_aman(r.get(col_wh), 25.0, min_val=0.0), 1)
                baris_terbaca += 1

    if baris_terbaca == 0:
        return None, "Tidak ditemukan baris data valid dengan kolom 'Pendekat' (Utara/Selatan/Timur/Barat) dan volume/geometri. Periksa kembali format template."

    max_len_vol = max([len(v) for v in vol_per_pendekat.values()] + [jml_interval_aktif])
    jml_interval_baru = max(1, min(24, max_len_vol))
    interval_data_baru = {}
    for p in SEMUA_PENDEKAT:
        list_p = list(vol_per_pendekat.get(p, []))
        while len(list_p) < jml_interval_baru:
            list_p.append({"MP": 0, "KB": 0, "SM": 0, "KTB": 0})
        interval_data_baru[p] = list_p[:jml_interval_baru]

    preview_rows = []
    for p in pendekat_aktif:
        g_u = geo_updates.get(p, {})
        ag_p = hitung_agregasi_interval(interval_data_baru, [p], jml_interval_baru).get(p, {})
        preview_rows.append({
            "Pendekat": p,
            "Tipe": g_u.get("tipe", DEFAULT_INPUT[p]["tipe"]),
            "L (m)": g_u.get("L", DEFAULT_INPUT[p]["L"]),
            "BKiJT (m)": g_u.get("L_BKiJT", DEFAULT_INPUT[p]["L_BKiJT"]),
            "w_H (s)": g_u.get("w_H", DEFAULT_INPUT[p]["w_H"]),
            "Total MP": int(ag_p.get("MP", 0)),
            "Total KB": int(ag_p.get("KB", 0)),
            "Total SM": int(ag_p.get("SM", 0)),
            "Total KTB": int(ag_p.get("KTB", 0)),
            "Jml Interval": jml_interval_baru,
        })

    ringkasan_msg = (
        f"File **{nama_file}** berhasil diproses ({baris_terbaca} baris terbaca, {jml_interval_baru} slot interval per pendekat)."
        + (" " + " ".join(catatan_kolom) if catatan_kolom else "")
    )
    return {
        "jml_interval": jml_interval_baru,
        "interval_data": interval_data_baru,
        "geo_updates": geo_updates,
        "preview_df": pd.DataFrame(preview_rows),
        "pesan": ringkasan_msg,
    }, None


# ==========================================
# EKSPOR EXCEL TERSTRUKTUR & BERWARNA
# ==========================================
def buat_workbook_excel_terstruktur(
    identitas: dict,
    tgl_tampil: str,
    info_tipe_simpang: str,
    daftar_pendekat_ket: str,
    jml_interval: int,
    durasi_menit: int,
    ukuran_kota: str,
    F_UK: float,
    c_s_awal: float,
    w_hh_awal: float,
    df_input_geometri: pd.DataFrame,
    df_interval_raw: pd.DataFrame,
    df_konversi: pd.DataFrame,
    apill_data: dict,
    df_apill: pd.DataFrame,
    df_kinerja_awal: pd.DataFrame,
    df_perbandingan: pd.DataFrame,
    df_band_fase: pd.DataFrame,
    ringkasan_rekomendasi: str,
) -> bytes:
    wb = io.BytesIO()

    fill_title = PatternFill("solid", fgColor="0F4C81")
    fill_subtitle = PatternFill("solid", fgColor="DCEBFA")
    fill_sec_hdr = PatternFill("solid", fgColor="1E3A5F")
    fill_tbl_hdr = PatternFill("solid", fgColor="16587B")
    fill_zebra = PatternFill("solid", fgColor="F4F8FC")
    fill_white = PatternFill("solid", fgColor="FFFFFF")
    fill_total = PatternFill("solid", fgColor="E2ECF7")

    fill_ok = PatternFill("solid", fgColor="DCFCE7")
    font_ok = Font(name="Calibri", size=10, bold=True, color="14532D")
    fill_warn = PatternFill("solid", fgColor="FEF3C7")
    font_warn = Font(name="Calibri", size=10, bold=True, color="78350F")
    fill_bad = PatternFill("solid", fgColor="FEE2E2")
    font_bad = Font(name="Calibri", size=10, bold=True, color="7F1D1D")

    font_title = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    font_subtitle = Font(name="Calibri", size=10, italic=True, color="0F172A")
    font_sec_hdr = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    font_tbl_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_body = Font(name="Calibri", size=10, bold=False, color="0F172A")
    font_body_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")

    thin_side = Side(border_style="thin", color="CBD5E1")
    med_navy = Side(border_style="medium", color="0F4C81")
    border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_hdr = Border(left=thin_side, right=thin_side, top=med_navy, bottom=med_navy)

    def format_number_by_col(col_name: str, cell):
        name_l = str(col_name).lower()
        if any(k in name_l for k in ["dj", "rq/j", "rf", "rkh", "ras"]):
            cell.number_format = "0.000"
        elif any(k in name_l for k in ["tundaan", "t_ll", "t_g", "nq", "l_e", "le", "emp"]):
            cell.number_format = "0.00"
        elif any(k in name_l for k in ["(s)", "whh", "siklus", "w_h", "pa (m)", "c (smp", "j (smp", "j_0", "q (smp", "nkh"]):
            cell.number_format = "#,##0.0"
        elif any(k in name_l for k in ["(kend)", "mp", "kb", "sm", "ktb"]) and "(smp)" not in name_l:
            cell.number_format = "#,##0"

    def apply_status_style(col_name: str, val, cell):
        c_str = str(col_name)
        if c_str in ("LOS", "LOS Awal", "LOS APILL", "LOS Terburuk"):
            v = str(val).strip()
            if v in ("A", "B"):
                cell.fill = fill_ok
                cell.font = font_ok
            elif v in ("C", "D"):
                cell.fill = fill_warn
                cell.font = font_warn
            elif v in ("E", "F"):
                cell.fill = fill_bad
                cell.font = font_bad
        elif c_str in ("DJ", "DJ Awal", "DJ APILL", "Max DJ") and isinstance(val, (int, float)):
            if val > 0.85:
                cell.fill = fill_bad
                cell.font = font_bad
            elif val > 0.75:
                cell.fill = fill_warn
                cell.font = font_warn
            else:
                cell.fill = fill_ok
                cell.font = font_ok
        elif c_str == "Status DJ":
            if "Kritis" in str(val):
                cell.fill = fill_bad
                cell.font = font_bad
            else:
                cell.fill = fill_ok
                cell.font = font_ok

    def auto_fit_columns(ws, min_w=12, max_w=46):
        for col_idx in range(1, ws.max_column + 1):
            col_letter = get_column_letter(col_idx)
            max_len = 0
            for row_idx in range(5, ws.max_row + 1):
                v = ws.cell(row=row_idx, column=col_idx).value
                if v is not None:
                    lines = str(v).split("\n")
                    for ln in lines:
                        max_len = max(max_len, len(ln))
            ws.column_dimensions[col_letter].width = max(min_w, min(max_w, max_len + 5))

    def add_banner(ws, judul: str, subjudul: str, n_cols: int):
        end_col = get_column_letter(max(n_cols, 4))
        ws.merge_cells(f"A1:{end_col}1")
        ws["A1"] = judul
        ws["A1"].font = font_title
        ws["A1"].fill = fill_title
        ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[1].height = 28

        ws.merge_cells(f"A2:{end_col}2")
        ws["A2"] = subjudul
        ws["A2"].font = font_subtitle
        ws["A2"].fill = fill_subtitle
        ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[2].height = 20
        ws.row_dimensions[3].height = 10

    def write_table_block(ws, start_row: int, section_title: str, df_tbl: pd.DataFrame, highlight_last_row: bool = False) -> int:
        n_cols = max(len(df_tbl.columns), 2)

        ws.merge_cells(start_row=start_row, start_column=1, end_row=start_row, end_column=n_cols)
        sec_cell = ws.cell(row=start_row, column=1, value=section_title)
        sec_cell.font = font_sec_hdr
        sec_cell.fill = fill_sec_hdr
        sec_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[start_row].height = 24

        hdr_row = start_row + 1
        ws.row_dimensions[hdr_row].height = 24
        for c_idx, col_name in enumerate(df_tbl.columns, start=1):
            hc = ws.cell(row=hdr_row, column=c_idx, value=str(col_name))
            hc.font = font_tbl_hdr
            hc.fill = fill_tbl_hdr
            hc.border = border_hdr
            hc.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        curr_row = hdr_row + 1
        total_rows = len(df_tbl)
        for r_idx, (_, row_data) in enumerate(df_tbl.iterrows()):
            ws.row_dimensions[curr_row].height = 20
            is_total_row = highlight_last_row and (r_idx == total_rows - 1)
            row_fill = fill_total if is_total_row else (fill_zebra if r_idx % 2 == 1 else fill_white)

            for c_idx, col_name in enumerate(df_tbl.columns, start=1):
                val = row_data[col_name]
                cell = ws.cell(row=curr_row, column=c_idx, value=val)
                cell.fill = row_fill
                cell.border = border_cell
                cell.font = font_body_bold if (is_total_row or c_idx == 1) else font_body

                if isinstance(val, (int, float)):
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    format_number_by_col(col_name, cell)
                else:
                    cell.alignment = Alignment(horizontal="left" if c_idx == 1 else "center", vertical="center", wrap_text=True)

                apply_status_style(col_name, val, cell)

            curr_row += 1

        return curr_row + 1

    with pd.ExcelWriter(wb, engine="openpyxl") as writer:
        book = writer.book

        ws1 = book.create_sheet(title="Ringkasan & Identitas")
        add_banner(
            ws1,
            f"LAPORAN ANALISIS & PERENCANAAN SIMPANG APILL — {identitas.get('nama_simpang') or 'SIMPANG'}",
            f"Pedoman Kapasitas Jalan Indonesia (PKJI 2023) | {info_tipe_simpang} | Dicetak: {datetime.now().strftime('%d-%m-%Y %H:%M')}",
            4
        )

        df_id_tbl = pd.DataFrame({
            "Parameter Survei": [
                "Nama Simpang", "Tipe Simpang", "Pendekat Aktif", "Ruas Jalan",
                "Kota / Kabupaten", "Tanggal Survei", "Jam Survei", "Kondisi Cuaca",
                "Surveyor", "Interval Pencatatan", "Ukuran Kota (Juta Jiwa)",
                "Faktor Penyesuaian Ukuran Kota (F_UK)", "Waktu Siklus Estimasi (s)",
                "Waktu Hilang Awal (s)", "Siklus Webster Terpilih (s)"
            ],
            "Nilai / Keterangan": [
                identitas.get("nama_simpang", "-"),
                info_tipe_simpang,
                daftar_pendekat_ket,
                identitas.get("ruas_jalan", "-"),
                identitas.get("kota", "-"),
                tgl_tampil,
                identitas.get("jam_survei", "-"),
                identitas.get("cuaca", "-"),
                identitas.get("surveyor", "-"),
                f"{jml_interval} interval × {durasi_menit} menit ({jml_interval * durasi_menit} menit)",
                ukuran_kota,
                round(F_UK, 2),
                round(c_s_awal, 1),
                round(w_hh_awal, 1),
                round(apill_data["s_terpilih"], 1)
            ]
        })
        next_r1 = write_table_block(ws1, 4, "1. IDENTITAS SURVEI & PARAMETER UMUM SIMPANG", df_id_tbl)

        ws1.merge_cells(start_row=next_r1, start_column=1, end_row=next_r1, end_column=4)
        rec_hdr = ws1.cell(row=next_r1, column=1, value="2. KESIMPULAN & REKOMENDASI EVALUASI AWAL")
        rec_hdr.font = font_sec_hdr
        rec_hdr.fill = fill_sec_hdr
        rec_hdr.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws1.row_dimensions[next_r1].height = 24

        ws1.merge_cells(start_row=next_r1 + 1, start_column=1, end_row=next_r1 + 2, end_column=4)
        rec_box = ws1.cell(row=next_r1 + 1, column=1, value=ringkasan_rekomendasi)
        rec_box.font = font_body
        rec_box.fill = fill_zebra
        rec_box.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        ws1.row_dimensions[next_r1 + 1].height = 24
        ws1.row_dimensions[next_r1 + 2].height = 24
        ws1.freeze_panes = "A6"
        auto_fit_columns(ws1, min_w=18, max_w=54)

        ws2 = book.create_sheet(title="Data & Konversi SMP")
        add_banner(
            ws2,
            "DATA GEOMETRIK, VOLUME INTERVAL & KONVERSI SATUAN SMP",
            f"Simpang: {identitas.get('nama_simpang') or '-'} | {info_tipe_simpang}",
            max(len(df_konversi.columns), len(df_input_geometri.columns))
        )
        r_after_geo = write_table_block(ws2, 4, "1. DATA GEOMETRIK & PARAMETER AWAL PENDEKAT", df_input_geometri)
        r_after_smp = write_table_block(ws2, r_after_geo, "2. REKAPITULASI ARUS LALU LINTAS & KONVERSI KE SMP", df_konversi, highlight_last_row=True)
        write_table_block(ws2, r_after_smp, "3. RINCIAN DATA VOLUME PER INTERVAL WAKTU", df_interval_raw)
        ws2.freeze_panes = "A6"
        auto_fit_columns(ws2, min_w=13, max_w=42)

        ws3 = book.create_sheet(title="Perhitungan APILL")
        add_banner(
            ws3,
            "PERENCANAAN WAKTU SINYAL & KINERJA APILL (PKJI 2023 / WEBSTER)",
            f"Jumlah Fase: {apill_data['n_fase']} | WHH: {apill_data['w_HH']:.1f} dtk | RAS: {apill_data['ras']:.3f} | Siklus Terpilih: {apill_data['s_terpilih']:.1f} dtk",
            len(df_apill.columns)
        )
        df_ringkas_sinyal = pd.DataFrame({
            "Komponen Perancangan Sinyal": [
                "Jumlah Fase",
                "Waktu Merah Semua w_MS (detik/fase)",
                "Waktu Kuning w_K (detik/fase)",
                "Waktu Hilang Hijau Total WHH (detik)",
                "Rasio Arus Simpang RAS = ∑(Rq/J)_kritis",
                "Waktu Siklus Webster s0 (detik)",
                "Waktu Siklus Terpilih s (detik)",
                "Total Waktu Hijau Efektif g_total (detik)"
            ],
            "Nilai": [
                apill_data["n_fase"],
                round(apill_data["w_MS"], 1),
                round(apill_data["w_K"], 1),
                round(apill_data["w_HH"], 1),
                round(apill_data["ras"], 3),
                round(apill_data["s0"], 1),
                round(apill_data["s_terpilih"], 1),
                round(apill_data["hijau_efektif_total"], 1),
            ]
        })
        r_after_sig = write_table_block(ws3, 4, "1. PARAMETER WAKTU SIKLUS & RASIO ARUS SIMPANG (RAS)", df_ringkas_sinyal)
        write_table_block(ws3, r_after_sig, "2. HASIL PERHITUNGAN PENDEKAT SETELAH PERENCANAAN APILL", df_apill)
        ws3.freeze_panes = "A6"
        auto_fit_columns(ws3, min_w=13, max_w=42)

        ws4 = book.create_sheet(title="Kinerja & Evaluasi")
        add_banner(
            ws4,
            "KINERJA SIMPANG, PERBANDINGAN SKENARIO & EVALUASI FASE",
            f"Simpang: {identitas.get('nama_simpang') or '-'} | {info_tipe_simpang}",
            max(len(df_kinerja_awal.columns), len(df_perbandingan.columns), len(df_band_fase.columns))
        )
        r_after_awal = write_table_block(ws4, 4, "1. KINERJA SIMPANG KONDISI AWAL / EKSISTING (HINGGA LOS)", df_kinerja_awal)
        r_after_comp = write_table_block(ws4, r_after_awal, "2. PERBANDINGAN KINERJA: KONDISI AWAL VS RENCANA APILL", df_perbandingan)
        write_table_block(ws4, r_after_comp, "3. PERBANDINGAN SKENARIO PENGATURAN FASE (2, 3 & 4 FASE)", df_band_fase)
        ws4.freeze_panes = "A6"
        auto_fit_columns(ws4, min_w=13, max_w=42)

        if "Sheet" in book.sheetnames and len(book.sheetnames) > 1:
            book.remove(book["Sheet"])

    return wb.getvalue()


def tampilkan_detail_rumus(nama_rumus, det):
    p_nama = det.get("pendekat_label", "Pendekat")
    st.markdown(f"#### 🧮 Rincian Perhitungan: **{nama_rumus}** ({p_nama})")

    if nama_rumus == "Arus Lalu Lintas (Q)":
        st.latex(r"Q = (N_{MP} \times e_{MP}) + (N_{KB} \times e_{KB}) + (N_{SM} \times e_{SM}) + (N_{KTB} \times e_{KTB})")
        render_kotak_hitungan([
            f"Q = ({det['MP']} × {det['emp_MP']}) + ({det['KB']} × {det['emp_KB']}) + ({det['SM']} × {det['emp_SM']}) + ({det['KTB']} × {det['emp_KTB']})",
            f"Hasil Akhir: Q = {det['Q_smp']:.2f} smp"
        ])
    elif nama_rumus == "Lebar Efektif Pendekat (L_E)":
        st.latex(r"L_E = L - L_{BKiJT}")
        render_kotak_hitungan([
            f"L_E = {det['L']:.2f} - {det['L_BKiJT']:.2f}",
            f"Hasil Akhir: L_E = {det['L_E']:.2f} m"
        ])
    elif nama_rumus == "Arus Jenuh Dasar (J_0)":
        st.latex(r"J_0 = 600 \times L_E")
        render_kotak_hitungan([
            f"J_0 = 600 × {det['L_E']:.2f}",
            f"Hasil Akhir: J_0 = {det['J_0']:.2f} smp/jam hijau"
        ])
    elif nama_rumus == "Arus Jenuh Tersesuaikan (J)":
        st.latex(r"J = J_0 \times F_{UK}")
        render_kotak_hitungan([
            f"J = {det['J_0']:.2f} × {det['F_UK']:.2f}",
            f"Hasil Akhir: J = {det['J']:.2f} smp/jam hijau"
        ])
    elif nama_rumus == "Kapasitas Pendekat (C)":
        st.latex(r"C = J \times \frac{w_H}{c_s}")
        render_kotak_hitungan([
            f"C = {det['J']:.2f} × ({det['w_H']:.1f} / {det['c_s']:.1f})",
            f"Hasil Akhir: C = {det['C']:.2f} smp/jam"
        ])
    elif nama_rumus == "Derajat Kejenuhan (DJ)":
        st.latex(r"DJ = \frac{Q}{C}")
        render_kotak_hitungan([
            f"DJ = {det['Q_smp']:.2f} / {det['C']:.2f}",
            f"Hasil Akhir: DJ = {det['DJ']:.3f}"
        ])
    elif nama_rumus == "Jumlah Antrian (NQ_total)":
        st.latex(r"NQ_1 = 0{,}25 \times C \left[(DJ - 1) + \sqrt{(DJ - 1)^2 + \frac{8(DJ - 0{,}5)}{C}}\right] \quad (\text{jika } DJ > 0{,}5)")
        st.latex(r"NQ_2 = \frac{1 - (w_H / c_s)}{1 - \min(1;\ DJ \cdot w_H / c_s)} \times \frac{Q}{3600} \times (c_s - w_H)")
        st.latex(r"NQ_{\text{total}} = NQ_1 + NQ_2")
        render_kotak_hitungan([
            f"NQ_1 = {det['NQ1']:.3f} smp",
            f"NQ_2 = {det['NQ2']:.3f} smp",
            f"Hasil Akhir: NQ_total = {det['NQ1']:.3f} + {det['NQ2']:.3f} = {det['NQ_total']:.2f} smp"
        ])
    elif nama_rumus == "Panjang Antrian (PA)":
        st.latex(r"PA = \frac{NQ_{\text{total}} \times 20}{L_E}")
        render_kotak_hitungan([
            f"PA = ({det['NQ_total']:.2f} × 20) / {det['L_E']:.2f}",
            f"Hasil Akhir: PA = {det['PA']:.1f} meter"
        ])
    elif nama_rumus == "Rasio Kendaraan Henti (RKH)":
        rasio_h = (det["w_H"] / det["c_s"]) if det["c_s"] > 0 else 0
        penj = max(0.05, 1.0 - min(0.95, det["DJ"] * rasio_h))
        st.latex(r"RKH = 0{,}9 \times \frac{1 - (w_H / c_s)}{1 - \min(1;\ DJ \cdot w_H / c_s)} \qquad ; \qquad NKH = Q \times RKH")
        render_kotak_hitungan([
            f"RKH = 0.9 × ((1 - {rasio_h:.3f}) / {penj:.3f}) = {det['RKH']:.3f}",
            f"Hasil Akhir: NKH = {det['Q_smp']:.1f} × {det['RKH']:.3f} = {det['NKH']:.1f} smp"
        ])
    elif nama_rumus == "Tundaan Rata-Rata (T_total)":
        st.latex(r"T_{LL} = \frac{0{,}5 \times c_s \times (1 - w_H/c_s)^2}{1 - \min(1;\ DJ \cdot w_H/c_s)} + \frac{NQ_1 \times 3600}{C}")
        st.latex(r"T_G = (1 - RKH) \times 4 + RKH \times 6 \qquad ; \qquad T_{\text{total}} = T_{LL} + T_G")
        render_kotak_hitungan([
            f"T_LL = {det['T_LL']:.2f} s/smp",
            f"T_G  = {det['T_G']:.2f} s/smp",
            f"Hasil Akhir: T_total = {det['T_LL']:.2f} + {det['T_G']:.2f} = {det['T_total']:.2f} s/smp (LOS: {det['los']})"
        ])


def catat_history(
    identitas_dict,
    sinyal_dict,
    pendekat_dict,
    emp_custom_dict,
    tipe_simpang_val,
    lengan_nonaktif_val,
    ket_pendekat_dict,
    interval_cfg_dict,
    interval_data_dict
):
    simpan_state_ke_dataset_aktif()
    label_simpang = identitas_dict.get("nama_simpang") or "Simpang Tanpa Nama"
    label_waktu = datetime.now().strftime("%d/%m %H:%M")
    kode_tipe = "3L" if tipe_simpang_val == "Simpang 3 Lengan" else "4L"
    ds_aktif_lbl = st.session_state.get("dataset_aktif", "Pagi")
    cfg_bersih = dict(interval_cfg_dict)
    cfg_bersih["metode_agregasi"] = DEFAULT_INTERVAL_CFG["metode_agregasi"]
    snapshot = {
        "label": f"[{kode_tipe} | {ds_aktif_lbl}] {label_simpang} ({label_waktu})",
        "identitas": dict(identitas_dict),
        "tipe_simpang": tipe_simpang_val,
        "lengan_nonaktif": lengan_nonaktif_val,
        "keterangan_pendekat": dict(ket_pendekat_dict),
        "sinyal": dict(sinyal_dict),
        "pendekat": {p: dict(d) for p, d in pendekat_dict.items()},
        "emp_custom": {p: dict(e) for p, e in emp_custom_dict.items()},
        "interval_cfg": cfg_bersih,
        "interval_data": json.loads(json.dumps(interval_data_dict)),
        "dataset_aktif": ds_aktif_lbl,
        "datasets_survei": json.loads(json.dumps(st.session_state.get("datasets_survei", {}))),
        "last_quote": st.session_state.quote_sesi_ini
    }
    st.session_state.riwayat_penggunaan.append(snapshot)
    st.session_state.riwayat_penggunaan = st.session_state.riwayat_penggunaan[-25:]
    simpan_riwayat_disk(st.session_state.riwayat_penggunaan)


def terapkan_snapshot(snap):
    id_new = dict(DEFAULT_IDENTITAS)
    id_new.update(snap.get("identitas", {}))
    st.session_state.data_identitas = id_new
    st.session_state.identitas_tersimpan = bool(id_new.get("nama_simpang"))

    st.session_state.tipe_simpang = snap.get("tipe_simpang", "Simpang 4 Lengan")
    st.session_state.lengan_nonaktif = snap.get("lengan_nonaktif", "Barat")
    st.session_state["sb_tipe_simpang"] = st.session_state.tipe_simpang
    st.session_state["sb_lengan_nonaktif"] = st.session_state.lengan_nonaktif

    ket_new = {p: "" for p in SEMUA_PENDEKAT}
    ket_new.update(snap.get("keterangan_pendekat", {}))
    st.session_state.keterangan_pendekat = ket_new
    for p in SEMUA_PENDEKAT:
        st.session_state[f"ket_sb_{p}"] = ket_new[p]
        st.session_state[f"ket_m1_{p}"] = ket_new[p]

    sinyal_new = {"fase": 4, "w_MS": 3.0, "w_K": 3.0, "ukuran_kota": "1.0 - 3.0"}
    sinyal_new.update(snap.get("sinyal", {}))
    st.session_state.sinyal_tersimpan = sinyal_new
    st.session_state["sb_fase"] = int(sinyal_new["fase"])
    st.session_state["sb_wms"] = float(sinyal_new["w_MS"])
    st.session_state["sb_wk"] = float(sinyal_new["w_K"])
    st.session_state["sb_kota"] = sinyal_new["ukuran_kota"]

    if "datasets_survei" in snap and isinstance(snap["datasets_survei"], dict) and snap["datasets_survei"]:
        st.session_state.datasets_survei = json.loads(json.dumps(snap["datasets_survei"]))
        ds_lbl = snap.get("dataset_aktif", list(st.session_state.datasets_survei.keys())[0])
        if ds_lbl not in st.session_state.datasets_survei:
            ds_lbl = list(st.session_state.datasets_survei.keys())[0]
        sinkronkan_dataset_ke_state(ds_lbl)
    else:
        cfg_new = dict(DEFAULT_INTERVAL_CFG)
        cfg_new.update(snap.get("interval_cfg", {}))
        cfg_new["metode_agregasi"] = DEFAULT_INTERVAL_CFG["metode_agregasi"]
        st.session_state.interval_cfg = cfg_new
        st.session_state["m1_pilihan_menit"] = cfg_new["pilihan_menit"]
        st.session_state["m1_menit_kustom"] = int(cfg_new["menit_kustom"])
        st.session_state["m1_jml_interval"] = int(cfg_new["jumlah_interval"])

        if "interval_data" in snap:
            st.session_state.interval_data = json.loads(json.dumps(snap["interval_data"]))
        else:
            st.session_state.interval_data = buat_default_interval_data(cfg_new["jumlah_interval"])

        p_new = {}
        for p in SEMUA_PENDEKAT:
            base = dict(DEFAULT_INPUT[p])
            base.update(snap.get("pendekat", {}).get(p, {}))
            p_new[p] = base
            st.session_state[f"tipe_{p}"] = base["tipe"]
            st.session_state[f"L_{p}"] = parse_angka_aman(base["L"], DEFAULT_INPUT[p]["L"], min_val=0.5)
            st.session_state[f"bk_{p}"] = parse_angka_aman(base["L_BKiJT"], 0.0, min_val=0.0)
            st.session_state[f"wH_{p}"] = parse_angka_aman(base["w_H"], 25.0, min_val=0.0)
        st.session_state.pendekat_tersimpan = p_new
        st.session_state.emp_custom_tersimpan = json.loads(json.dumps(snap.get("emp_custom", {})))
        st.session_state.hasil_pertama_df = None
        st.session_state.hasil_pertama_detail = None
        simpan_state_ke_dataset_aktif()


palet_aktif = terapkan_tema(st.session_state.tema_gelap)


# ==========================================
# HALAMAN AWAL: IDENTITAS SURVEI & SIMPANG
# ==========================================
if not st.session_state.identitas_tersimpan:
    col_top1, col_top2 = st.columns([5, 1.3])
    with col_top1:
        st.title("🚦 Kalkulator Kinerja Simpang APILL (PKJI)")
        st.caption("Silakan lengkapi data identitas survei terlebih dahulu sebelum membuka menu kalkulasi.")
    with col_top2:
        st.markdown("")
        label_tema = "☀️ Mode Terang" if st.session_state.tema_gelap else "🌙 Mode Gelap"
        if st.button(label_tema, key="toggle_tema_awal", use_container_width=True):
            st.session_state.tema_gelap = not st.session_state.tema_gelap
            st.rerun()

    st.divider()

    if st.session_state.riwayat_penggunaan:
        with st.expander(f"🕒 Riwayat Tersimpan ({len(st.session_state.riwayat_penggunaan)} data)", expanded=False):
            pilihan_awal = [item["label"] for item in reversed(st.session_state.riwayat_penggunaan)]
            dipilih_awal = st.selectbox("Pilih data dari riwayat sebelumnya:", pilihan_awal, key="awal_hist_sel")
            if st.button("📂 Muat Data Riwayat Ini", key="awal_hist_btn"):
                cocok = next((x for x in reversed(st.session_state.riwayat_penggunaan) if x["label"] == dipilih_awal), None)
                if cocok:
                    terapkan_snapshot(cocok)
                    st.session_state.identitas_tersimpan = True
                    st.rerun()

    st.subheader("📋 Data Identitas Simpang & Survei")
    id_init = st.session_state.data_identitas
    try:
        tgl_init = date.fromisoformat(str(id_init.get("tanggal", date.today().isoformat())))
    except Exception:
        tgl_init = date.today()

    cuaca_opsi = ["Cerah", "Berawan", "Hujan Ringan", "Hujan Lebat"]
    cuaca_idx = cuaca_opsi.index(id_init.get("cuaca", "Cerah")) if id_init.get("cuaca", "Cerah") in cuaca_opsi else 0

    with st.form("form_identitas_awal"):
        col1, col2 = st.columns(2)
        with col1:
            nama_simpang = st.text_input(
                "Nama Simpang *",
                value=id_init.get("nama_simpang", ""),
                placeholder="Contoh: Simpang Empat Kebonpolo"
            )
            ruas_jalan = st.text_input(
                "Ruas Jalan yang Bertemu *",
                value=id_init.get("ruas_jalan", ""),
                placeholder="Contoh: Jl. Ahmad Yani - Jl. Tentara Pelajar"
            )
            kota = st.text_input(
                "Kota / Kabupaten",
                value=id_init.get("kota", ""),
                placeholder="Contoh: Kota Magelang"
            )
        with col2:
            tanggal = st.date_input(
                "Tanggal Survei",
                value=tgl_init
            )
            jam_survei = st.text_input(
                "Jam Survei / Periode Waktu",
                value=id_init.get("jam_survei", "07.00 - 08.00 WIB"),
                placeholder="Contoh: 07.00 - 08.00 WIB"
            )
            cuaca = st.selectbox(
                "Kondisi Cuaca",
                cuaca_opsi,
                index=cuaca_idx
            )

        surveyor = st.text_input(
            "Nama Surveyor / Instansi / Kelompok",
            value=id_init.get("surveyor", ""),
            placeholder="Opsional"
        )

        lanjut = st.form_submit_button("Masuk ke Halaman Kalkulator ➡️", type="primary", use_container_width=True)
        if lanjut:
            if not nama_simpang.strip() or not ruas_jalan.strip():
                st.error("⚠️ Harap isi **Nama Simpang** dan **Ruas Jalan** terlebih dahulu.")
            else:
                st.session_state.data_identitas = {
                    "nama_simpang": nama_simpang.strip(),
                    "ruas_jalan": ruas_jalan.strip(),
                    "kota": kota.strip() if kota.strip() else "-",
                    "tanggal": tanggal.isoformat(),
                    "jam_survei": jam_survei.strip() if jam_survei.strip() else "-",
                    "cuaca": cuaca,
                    "surveyor": surveyor.strip() if surveyor.strip() else "-"
                }
                st.session_state.identitas_tersimpan = True
                catat_history(
                    st.session_state.data_identitas,
                    st.session_state.sinyal_tersimpan,
                    st.session_state.pendekat_tersimpan,
                    st.session_state.emp_custom_tersimpan,
                    st.session_state.tipe_simpang,
                    st.session_state.lengan_nonaktif,
                    st.session_state.keterangan_pendekat,
                    st.session_state.interval_cfg,
                    st.session_state.interval_data
                )
                st.rerun()

# ==========================================
# HALAMAN 2: 4 MODE DI BAGIAN ATAS
# ==========================================
else:
    identitas = st.session_state.data_identitas
    try:
        tgl_tampil = date.fromisoformat(str(identitas.get("tanggal", date.today().isoformat()))).strftime("%d-%m-%Y")
    except Exception:
        tgl_tampil = str(identitas.get("tanggal", "-"))

    tipe_simpang_aktif = st.session_state.get("tipe_simpang", "Simpang 4 Lengan")
    lengan_nonaktif_aktif = st.session_state.get("lengan_nonaktif", "Barat")
    pendekat_aktif_list = get_pendekat_aktif(tipe_simpang_aktif, lengan_nonaktif_aktif)

    c_h1, c_h2, c_h3 = st.columns([4.4, 1.3, 1.1])
    with c_h1:
        st.title("🚦 Kalkulator Kinerja Simpang APILL (PKJI)")
    with c_h2:
        st.markdown("")
        label_tema = "☀️ Mode Terang" if st.session_state.tema_gelap else "🌙 Mode Gelap"
        if st.button(label_tema, key="toggle_tema_utama", use_container_width=True):
            st.session_state.tema_gelap = not st.session_state.tema_gelap
            st.rerun()
    with c_h3:
        st.markdown("")
        if st.button("✏️ Identitas", use_container_width=True):
            st.session_state.identitas_tersimpan = False
            st.rerun()

    info_tipe_simpang = (
        f"{tipe_simpang_aktif} (tanpa {lengan_nonaktif_aktif})"
        if tipe_simpang_aktif == "Simpang 3 Lengan"
        else f"{tipe_simpang_aktif}"
    )

    st.caption(
        f"**Simpang:** {identitas['nama_simpang']} | "
        f"**Periode/Dataset Aktif:** {st.session_state.dataset_aktif} | "
        f"**Tipe Simpang:** {info_tipe_simpang} | "
        f"**Ruas Jalan:** {identitas['ruas_jalan']} | "
        f"**Kota:** {identitas['kota']} | "
        f"**Tanggal:** {tgl_tampil} | "
        f"**Jam Survei:** {identitas['jam_survei']} | "
        f"**Cuaca:** {identitas['cuaca']} | "
        f"**Surveyor:** {identitas['surveyor']}"
    )

    mode_pilihan = st.radio(
        "Pilih Mode Analisis:",
        [
            "Mode 1: Konversi ke SMP",
            "Mode 2: Perhitungan Lengkap & LOS",
            "Mode 3: Perencanaan & Evaluasi APILL",
            "Mode 4: Rumus-Rumus PKJI"
        ],
        horizontal=True
    )
    st.divider()

    # ==========================================
    # SIDEBAR - KONFIGURASI TIPE SIMPANG & PARAMETER
    # ==========================================
    st.sidebar.header("⚙️ Parameter Input Simpang")

    st.sidebar.subheader("1. Tipe Simpang (PKJI)")
    tipe_opsi = ["Simpang 4 Lengan", "Simpang 3 Lengan"]
    tipe_idx = tipe_opsi.index(tipe_simpang_aktif) if tipe_simpang_aktif in tipe_opsi else 0
    tipe_simpang_baru = st.sidebar.selectbox(
        "Pilih Tipe Simpang",
        tipe_opsi,
        index=tipe_idx,
        key="sb_tipe_simpang"
    )

    lengan_nonaktif_baru = lengan_nonaktif_aktif
    if tipe_simpang_baru == "Simpang 3 Lengan":
        nonaktif_idx = SEMUA_PENDEKAT.index(lengan_nonaktif_baru) if lengan_nonaktif_baru in SEMUA_PENDEKAT else 3
        lengan_nonaktif_baru = st.sidebar.selectbox(
            "Lengan Tidak Ada (Simpang-T)",
            SEMUA_PENDEKAT,
            index=nonaktif_idx,
            key="sb_lengan_nonaktif",
            help="Pilih arah lengan yang tidak tersedia pada Simpang 3 Lengan."
        )

    if (
        tipe_simpang_baru != st.session_state.tipe_simpang
        or lengan_nonaktif_baru != st.session_state.lengan_nonaktif
    ):
        st.session_state.tipe_simpang = tipe_simpang_baru
        st.session_state.lengan_nonaktif = lengan_nonaktif_baru
        st.session_state.hasil_pertama_df = None
        st.session_state.hasil_pertama_detail = None
        st.rerun()

    pendekat_aktif_list = get_pendekat_aktif(st.session_state.tipe_simpang, st.session_state.lengan_nonaktif)

    sinyal_init = st.session_state.sinyal_tersimpan
    kota_opsi = ["> 3.0", "1.0 - 3.0", "0.5 - 1.0", "0.1 - 0.5", "< 0.1"]
    kota_idx = kota_opsi.index(sinyal_init.get("ukuran_kota", "1.0 - 3.0")) if sinyal_init.get("ukuran_kota", "1.0 - 3.0") in kota_opsi else 1

    st.sidebar.subheader("2. Informasi Sinyal & Kota")
    fase = st.sidebar.number_input("Jumlah Fase", min_value=2, max_value=6, value=int(sinyal_init.get("fase", 4)), key="sb_fase")
    w_MS = st.sidebar.number_input("Waktu Merah Semua / Fase (detik)", min_value=1.0, value=float(sinyal_init.get("w_MS", 3.0)), step=0.5, key="sb_wms")
    w_K = st.sidebar.number_input("Waktu Kuning / Fase (detik)", min_value=1.0, value=float(sinyal_init.get("w_K", 3.0)), step=0.5, key="sb_wk")
    ukuran_kota = st.sidebar.selectbox("Ukuran Kota (Juta Jiwa)", kota_opsi, index=kota_idx, key="sb_kota")

    st.session_state.sinyal_tersimpan = {
        "fase": fase, "w_MS": w_MS, "w_K": w_K, "ukuran_kota": ukuran_kota
    }

    f_uk_map = {"> 3.0": 1.05, "1.0 - 3.0": 1.00, "0.5 - 1.0": 0.94, "0.1 - 0.5": 0.88, "< 0.1": 0.82}
    F_UK = f_uk_map[ukuran_kota]

    cfg_aktif = st.session_state.interval_cfg
    durasi_menit_aktif = (
        int(cfg_aktif["menit_kustom"])
        if cfg_aktif["pilihan_menit"] == "Kustom (menit)"
        else int(cfg_aktif["pilihan_menit"].split()[0])
    )
    jml_interval_aktif = int(cfg_aktif["jumlah_interval"])

    ds_aktif_obj = st.session_state.datasets_survei.setdefault(
        st.session_state.dataset_aktif,
        buat_paket_dataset_periode(st.session_state.dataset_aktif)
    )
    mode_puncak_aktif = ds_aktif_obj.get("mode_slot_puncak", "Semua Interval Aktif (Total)")
    slot_terpilih_aktif = int(parse_angka_aman(ds_aktif_obj.get("slot_terpilih", 0), 0.0, min_val=0.0))

    arus_teragregasi = hitung_agregasi_interval(
        st.session_state.interval_data,
        pendekat_aktif_list,
        jml_interval_aktif,
        mode_puncak=mode_puncak_aktif,
        slot_idx=slot_terpilih_aktif,
    )

    st.sidebar.subheader("3. Data Geometrik & Keterangan Pendekat")
    data_input = {}

    for p in pendekat_aktif_list:
        p_init = st.session_state.pendekat_tersimpan.get(p, DEFAULT_INPUT[p])
        ket_sekarang = st.session_state.keterangan_pendekat.get(p, "")
        judul_exp = f"Pendekat {p}" + (f" ({ket_sekarang})" if ket_sekarang.strip() else "")

        with st.sidebar.expander(judul_exp, expanded=False):
            ket_sb = st.text_input(
                f"Keterangan Arah / Lokasi [{p}] (Opsional)",
                value=ket_sekarang,
                placeholder="Contoh: Arah dari Pakelan",
                key=f"ket_sb_{p}"
            )
            st.session_state.keterangan_pendekat[p] = ket_sb

            tipe = st.selectbox(
                f"Tipe Pendekat {p}",
                ["P", "O"],
                index=0 if str(p_init.get("tipe", "P")).upper() == "P" else 1,
                key=f"tipe_{p}",
                help="P = Terlindung, O = Terlawan"
            )
            L = st.number_input(
                f"Lebar Pendekat L (m) [{p}]",
                min_value=0.5,
                value=parse_angka_aman(p_init.get("L", DEFAULT_INPUT[p]["L"]), DEFAULT_INPUT[p]["L"], min_val=0.5),
                key=f"L_{p}"
            )
            L_BKiJT = st.number_input(
                f"Lebar BKiJT (m) [{p}]",
                min_value=0.0,
                value=parse_angka_aman(p_init.get("L_BKiJT", 0.0), 0.0, min_val=0.0),
                key=f"bk_{p}"
            )
            w_H = st.number_input(
                f"Waktu Hijau w_H (detik) [{p}]",
                min_value=0.0,
                value=parse_angka_aman(p_init.get("w_H", 25.0), 25.0, min_val=0.0),
                key=f"wH_{p}"
            )

            ag_p = arus_teragregasi.get(p, {"MP": 0.0, "KB": 0.0, "SM": 0.0, "KTB": 0.0})
            st.caption(
                f"Volume Aktif ({st.session_state.dataset_aktif}): "
                f"MP={ag_p['MP']:.0f}, KB={ag_p['KB']:.0f}, SM={ag_p['SM']:.0f}, KTB={ag_p['KTB']:.0f} kend"
            )

            le_man_val = p_init.get("L_E_manual", None)
            data_input[p] = {
                "tipe": tipe,
                "L": float(L),
                "L_BKiJT": float(L_BKiJT),
                "L_E_manual": parse_angka_aman(le_man_val, max(0.5, float(L) - float(L_BKiJT)), min_val=0.5) if le_man_val is not None else None,
                "w_H": float(w_H),
                "MP": ag_p["MP"],
                "KB": ag_p["KB"],
                "SM": ag_p["SM"],
                "KTB": ag_p["KTB"]
            }
            st.session_state.pendekat_tersimpan[p] = dict(data_input[p])

    st.sidebar.subheader("4. Custom eMP")
    gunakan_emp_custom = st.sidebar.checkbox(
        "Ubah nilai eMP secara mandiri (Custom)",
        value=bool(st.session_state.emp_custom_tersimpan),
        key="sb_emp_custom"
    )
    custom_emp_map = {}

    for p in pendekat_aktif_list:
        default_emp = get_emp_pkji(data_input.get(p, DEFAULT_INPUT[p])["tipe"])
        saved_emp = st.session_state.emp_custom_tersimpan.get(p, default_emp)
        if gunakan_emp_custom:
            with st.sidebar.expander(f"eMP Custom — {p}", expanded=False):
                e_mp = st.number_input(f"eMP [{p}]", min_value=0.0, value=parse_angka_aman(saved_emp.get("MP"), default_emp["MP"], min_val=0.0), step=0.05, key=f"emp_mp_{p}")
                e_kb = st.number_input(f"eKB [{p}]", min_value=0.0, value=parse_angka_aman(saved_emp.get("KB"), default_emp["KB"], min_val=0.0), step=0.05, key=f"emp_kb_{p}")
                e_sm = st.number_input(f"eSM [{p}]", min_value=0.0, value=parse_angka_aman(saved_emp.get("SM"), default_emp["SM"], min_val=0.0), step=0.05, key=f"emp_sm_{p}")
                e_ktb = st.number_input(f"eKTB [{p}]", min_value=0.0, value=parse_angka_aman(saved_emp.get("KTB"), default_emp["KTB"], min_val=0.0), step=0.05, key=f"emp_ktb_{p}")
                custom_emp_map[p] = {"MP": float(e_mp), "KB": float(e_kb), "SM": float(e_sm), "KTB": float(e_ktb)}
        else:
            custom_emp_map[p] = default_emp

    if gunakan_emp_custom:
        st.session_state.emp_custom_tersimpan = {p: dict(custom_emp_map[p]) for p in pendekat_aktif_list}
    else:
        st.session_state.emp_custom_tersimpan = {}

    simpan_state_ke_dataset_aktif()

    
ARAH_PERGERAKAN_BAWAAN = ["Mayor -> Minor", "Minor -> Mayor", "Lurus / Belok"]
KATEGORI_KEND = ["MP", "KB", "SM", "KTB"]


def buat_df_arah_kosong(jml_interval: int = 4, durasi_menit: int = 15, skala: float = 0.0) -> pd.DataFrame:
    jml_i = max(1, min(24, int(round(aman_float(jml_interval, 4, min_val=1, max_val=24)))))
    dur_m = max(1, int(round(aman_float(durasi_menit, 15, min_val=1, max_val=60))))
    rows = []
    for idx_i in range(jml_i):
        m0 = idx_i * dur_m
        m1 = (idx_i + 1) * dur_m
        rows.append({
            "Interval Waktu": f"Interval {idx_i + 1} ({m0:02d}–{m1:02d} mnt)",
            "MP (kend)": max(0, int(round(skala * 120))),
            "KB (kend)": max(0, int(round(skala * 10))),
            "SM (kend)": max(0, int(round(skala * 300))),
            "KTB (kend)": 0,
        })
    return pd.DataFrame(rows)


def pastikan_struktur_lengan_arah(ds_obj: dict, pendekat_aktif: list, jml_interval: int, durasi_menit: int, interval_data_fallback: dict = None) -> dict:
    ds_d = aman_dict(ds_obj)
    jml_i = max(1, min(24, int(round(aman_float(jml_interval, 4, min_val=1, max_val=24)))))
    dur_m = max(1, int(round(aman_float(durasi_menit, 15, min_val=1, max_val=60))))
    fb_int = aman_dict(interval_data_fallback)

    raw_la = ds_d.get("lengan_arah")
    la_out = {}

    for p in SEMUA_PENDEKAT:
        arah_map = {}
        existing_p = raw_la.get(p) if isinstance(raw_la, dict) and isinstance(raw_la.get(p), dict) else None
        if existing_p:
            for nama_arah, df_or_list in existing_p.items():
                arah_clean = str(nama_arah or "").strip()
                if not arah_clean:
                    continue
                if isinstance(df_or_list, pd.DataFrame):
                    df_a = df_or_list.copy()
                elif isinstance(df_or_list, list):
                    df_a = pd.DataFrame(df_or_list)
                else:
                    df_a = buat_df_arah_kosong(jml_i, dur_m, skala=0.0)

                rows_norm = []
                for idx_i in range(jml_i):
                    m0 = idx_i * dur_m
                    m1 = (idx_i + 1) * dur_m
                    lbl_def = f"Interval {idx_i + 1} ({m0:02d}–{m1:02d} mnt)"
                    if idx_i < len(df_a):
                        r_src = df_a.iloc[idx_i]
                        lbl_val = str(r_src.get("Interval Waktu", lbl_def) or lbl_def)
                        mp_v = max(0, int(round(aman_float(r_src.get("MP (kend)", r_src.get("MP", 0)), 0.0, min_val=0.0))))
                        kb_v = max(0, int(round(aman_float(r_src.get("KB (kend)", r_src.get("KB", 0)), 0.0, min_val=0.0))))
                        sm_v = max(0, int(round(aman_float(r_src.get("SM (kend)", r_src.get("SM", 0)), 0.0, min_val=0.0))))
                        ktb_v = max(0, int(round(aman_float(r_src.get("KTB (kend)", r_src.get("KTB", 0)), 0.0, min_val=0.0))))
                    else:
                        lbl_val = lbl_def
                        mp_v = kb_v = sm_v = ktb_v = 0
                    rows_norm.append({
                        "Interval Waktu": lbl_val,
                        "MP (kend)": mp_v,
                        "KB (kend)": kb_v,
                        "SM (kend)": sm_v,
                        "KTB (kend)": ktb_v,
                    })
                arah_map[arah_clean] = pd.DataFrame(rows_norm)
        else:
            list_fb = fb_int.get(p, []) if isinstance(fb_int.get(p), list) else []
            n_arah_def = len(ARAH_PERGERAKAN_BAWAAN)
            for idx_a, nama_arah in enumerate(ARAH_PERGERAKAN_BAWAAN):
                bobot = (0.55 if idx_a == 0 else (0.30 if idx_a == 1 else 0.15)) if p in pendekat_aktif else 0.0
                rows_a = []
                for idx_i in range(jml_i):
                    m0 = idx_i * dur_m
                    m1 = (idx_i + 1) * dur_m
                    b_src = list_fb[idx_i] if idx_i < len(list_fb) and isinstance(list_fb[idx_i], dict) else {}
                    mp_tot = aman_float(b_src.get("MP", 0), 0.0, min_val=0.0)
                    kb_tot = aman_float(b_src.get("KB", 0), 0.0, min_val=0.0)
                    sm_tot = aman_float(b_src.get("SM", 0), 0.0, min_val=0.0)
                    ktb_tot = aman_float(b_src.get("KTB", 0), 0.0, min_val=0.0)

                    if idx_a < n_arah_def - 1:
                        mp_v = max(0, int(round(mp_tot * bobot)))
                        kb_v = max(0, int(round(kb_tot * bobot)))
                        sm_v = max(0, int(round(sm_tot * bobot)))
                        ktb_v = max(0, int(round(ktb_tot * bobot)))
                    else:
                        prev_mp = sum(max(0, int(round(mp_tot * (0.55 if j == 0 else 0.30)))) for j in range(n_arah_def - 1))
                        prev_kb = sum(max(0, int(round(kb_tot * (0.55 if j == 0 else 0.30)))) for j in range(n_arah_def - 1))
                        prev_sm = sum(max(0, int(round(sm_tot * (0.55 if j == 0 else 0.30)))) for j in range(n_arah_def - 1))
                        prev_ktb = sum(max(0, int(round(ktb_tot * (0.55 if j == 0 else 0.30)))) for j in range(n_arah_def - 1))
                        mp_v = max(0, int(round(mp_tot)) - prev_mp)
                        kb_v = max(0, int(round(kb_tot)) - prev_kb)
                        sm_v = max(0, int(round(sm_tot)) - prev_sm)
                        ktb_v = max(0, int(round(ktb_tot)) - prev_ktb)

                    rows_a.append({
                        "Interval Waktu": f"Interval {idx_i + 1} ({m0:02d}–{m1:02d} mnt)",
                        "MP (kend)": mp_v,
                        "KB (kend)": kb_v,
                        "SM (kend)": sm_v,
                        "KTB (kend)": ktb_v,
                    })
                arah_map[nama_arah] = pd.DataFrame(rows_a)

        la_out[p] = arah_map

    ds_d["lengan_arah"] = la_out
    return la_out


def agregasi_lengan_arah_ke_interval(lengan_arah_map: dict, jml_interval: int, durasi_menit: int) -> dict:
    jml_i = max(1, min(24, int(round(aman_float(jml_interval, 4, min_val=1, max_val=24)))))
    dur_m = max(1, int(round(aman_float(durasi_menit, 15, min_val=1, max_val=60))))
    la_d = aman_dict(lengan_arah_map)
    interval_out = {}

    for p in SEMUA_PENDEKAT:
        arah_d = aman_dict(la_d.get(p))
        baris_p = []
        for idx_i in range(jml_i):
            s_mp = s_kb = s_sm = s_ktb = 0
            for _, df_a in arah_d.items():
                if isinstance(df_a, pd.DataFrame) and idx_i < len(df_a):
                    r_a = df_a.iloc[idx_i]
                    s_mp += max(0, int(round(aman_float(r_a.get("MP (kend)", r_a.get("MP", 0)), 0.0, min_val=0.0))))
                    s_kb += max(0, int(round(aman_float(r_a.get("KB (kend)", r_a.get("KB", 0)), 0.0, min_val=0.0))))
                    s_sm += max(0, int(round(aman_float(r_a.get("SM (kend)", r_a.get("SM", 0)), 0.0, min_val=0.0))))
                    s_ktb += max(0, int(round(aman_float(r_a.get("KTB (kend)", r_a.get("KTB", 0)), 0.0, min_val=0.0))))
            baris_p.append({"MP": s_mp, "KB": s_kb, "SM": s_sm, "KTB": s_ktb})
        interval_out[p] = baris_p
    return interval_out


def buat_tabel_rekap_lengan_arah(lengan_arah_map: dict, data_input_map: dict, emp_map: dict, pendekat_aktif: list) -> tuple[pd.DataFrame, pd.DataFrame]:
    la_d = aman_dict(lengan_arah_map)
    emp_d = aman_dict(emp_map)
    rows_arah = []

    for p in pendekat_aktif:
        arah_d = aman_dict(la_d.get(p))
        d_p = aman_dict(data_input_map.get(p))
        tipe_p = "O" if str(d_p.get("tipe", "P")).upper() == "O" else "P"
        emp_p = aman_dict(emp_d.get(p)) or get_emp_pkji(tipe_p)
        e_mp = aman_float(emp_p.get("MP"), get_emp_pkji(tipe_p)["MP"], min_val=0.0)
        e_kb = aman_float(emp_p.get("KB"), get_emp_pkji(tipe_p)["KB"], min_val=0.0)
        e_sm = aman_float(emp_p.get("SM"), get_emp_pkji(tipe_p)["SM"], min_val=0.0)
        e_ktb = aman_float(emp_p.get("KTB"), get_emp_pkji(tipe_p)["KTB"], min_val=0.0)

        for nama_arah, df_a in arah_d.items():
            if isinstance(df_a, pd.DataFrame) and not df_a.empty:
                v_mp = float(pd.to_numeric(df_a.get("MP (kend)", pd.Series(dtype=float)), errors="coerce").fillna(0.0).sum())
                v_kb = float(pd.to_numeric(df_a.get("KB (kend)", pd.Series(dtype=float)), errors="coerce").fillna(0.0).sum())
                v_sm = float(pd.to_numeric(df_a.get("SM (kend)", pd.Series(dtype=float)), errors="coerce").fillna(0.0).sum())
                v_ktb = float(pd.to_numeric(df_a.get("KTB (kend)", pd.Series(dtype=float)), errors="coerce").fillna(0.0).sum())
            else:
                v_mp = v_kb = v_sm = v_ktb = 0.0

            tot_kend = v_mp + v_kb + v_sm + v_ktb
            tot_smp = (v_mp * e_mp) + (v_kb * e_kb) + (v_sm * e_sm) + (v_ktb * e_ktb)

            rows_arah.append({
                "Pendekat": p,
                "Arah Pergerakan": str(nama_arah),
                "MP (kend)": round(v_mp, 0),
                "KB (kend)": round(v_kb, 0),
                "SM (kend)": round(v_sm, 0),
                "KTB (kend)": round(v_ktb, 0),
                "Total Kend": round(tot_kend, 0),
                "Total SMP": round(tot_smp, 2),
            })

    df_arah = pd.DataFrame(rows_arah)
    if df_arah.empty:
        return df_arah, pd.DataFrame(columns=["Pendekat", "Jumlah Arah", "MP (kend)", "KB (kend)", "SM (kend)", "KTB (kend)", "Total Kend", "Total SMP"])

    df_lengan = (
        df_arah.groupby("Pendekat", as_index=False, sort=False)
        .agg({
            "Arah Pergerakan": "count",
            "MP (kend)": "sum",
            "KB (kend)": "sum",
            "SM (kend)": "sum",
            "KTB (kend)": "sum",
            "Total Kend": "sum",
            "Total SMP": "sum",
        })
        .rename(columns={"Arah Pergerakan": "Jumlah Arah"})
    )
    return df_arah, df_lengan


    # ==========================================================
    # MODE 1: MULTI-DATASET, TEMPLATE/UPLOAD, INTERVAL & KONVERSI SMP
    # ==========================================================
    if mode_pilihan == "Mode 1: Konversi ke SMP":
        st.subheader("🔄 Mode 1 — Manajemen Data Survei, Interval Waktu & Konversi SMP")
        st.caption(
            f"Tipe aktif: **{info_tipe_simpang}** ({len(pendekat_aktif_list)} pendekat: {', '.join(pendekat_aktif_list)}). "
            "Kelola beberapa periode/dataset survei (Pagi / Siang / Sore / kustom), unduh/unggah template Excel/CSV, atur slot/jam puncak, dan konversi ke `smp`."
        )

        # ----------------------------------------------------------
        # 0. MANAJEMEN MULTI-DATASET / PERIODE SURVEI
        # ----------------------------------------------------------
        st.markdown("#### 0. Manajemen Multi-Data / Periode Survei Lapangan")
        daftar_ds_nama = list(st.session_state.datasets_survei.keys())
        ds_aktif_nama = st.session_state.dataset_aktif if st.session_state.dataset_aktif in daftar_ds_nama else daftar_ds_nama[0]
        if "m1_ds_select" not in st.session_state or st.session_state["m1_ds_select"] not in daftar_ds_nama:
            st.session_state["m1_ds_select"] = ds_aktif_nama

        c_ds1, c_ds2, c_ds3, c_ds4, c_ds5 = st.columns([2.2, 1.15, 1.15, 1.2, 1.05])
        with c_ds1:
            st.selectbox(
                "Pilih Dataset / Periode Aktif",
                daftar_ds_nama,
                key="m1_ds_select",
                on_change=cb_pilih_dataset
            )

        with c_ds2:
            st.markdown("<div style='height: 26px;'></div>", unsafe_allow_html=True)
            st.button(
                "➕ Tambah Periode",
                key="btn_tambah_ds",
                on_click=cb_tambah_periode,
                use_container_width=True
            )

        with c_ds3:
            st.markdown("<div style='height: 26px;'></div>", unsafe_allow_html=True)
            st.button(
                "📑 Duplikasi",
                key="btn_duplikat_ds",
                on_click=cb_duplikasi_periode,
                use_container_width=True
            )

        with c_ds4:
            st.markdown("<div style='height: 26px;'></div>", unsafe_allow_html=True)
            st.button(
                "🔄 Reset Bawaan",
                key="btn_reset_ds",
                on_click=cb_reset_periode_bawaan,
                use_container_width=True
            )

        with c_ds5:
            st.markdown("<div style='height: 26px;'></div>", unsafe_allow_html=True)
            hapus_disabled = len(st.session_state.datasets_survei) <= 1
            st.button(
                "🗑️ Hapus",
                key="btn_hapus_ds",
                disabled=hapus_disabled,
                on_click=cb_hapus_periode,
                use_container_width=True
            )

        c_ren1, c_ren2 = st.columns([3.2, 1.0])
        with c_ren1:
            if "m1_rename_ds_inp" not in st.session_state:
                st.session_state["m1_rename_ds_inp"] = st.session_state.dataset_aktif
            st.text_input(
                "Ganti Nama Dataset / Periode Aktif",
                key="m1_rename_ds_inp"
            )
        with c_ren2:
            st.markdown("<div style='height: 26px;'></div>", unsafe_allow_html=True)
            st.button(
                "✏️ Simpan Nama",
                key="btn_rename_ds",
                on_click=cb_rename_periode,
                use_container_width=True
            )

        if len(st.session_state.datasets_survei) > 1:
            rows_ringkas_ds = []
            for n_ds, p_ds in st.session_state.datasets_survei.items():
                cfg_ds = p_ds.get("interval_cfg", DEFAULT_INTERVAL_CFG)
                jml_i_ds = int(cfg_ds.get("jumlah_interval", 4))
                ag_ds = hitung_agregasi_interval(
                    p_ds.get("interval_data", {}),
                    pendekat_aktif_list,
                    jml_i_ds,
                    mode_puncak=p_ds.get("mode_slot_puncak", "Semua Interval Aktif (Total)"),
                    slot_idx=int(parse_angka_aman(p_ds.get("slot_terpilih", 0), 0.0, min_val=0.0))
                )
                d_temp_ds = {}
                for p in pendekat_aktif_list:
                    bp_ds = dict(DEFAULT_INPUT[p], **p_ds.get("pendekat", {}).get(p, {}))
                    bp_ds.update(ag_ds.get(p, {"MP": 0.0, "KB": 0.0, "SM": 0.0, "KTB": 0.0}))
                    d_temp_ds[p] = bp_ds
                df_k_ds = hitung_konversi_smp(d_temp_ds, p_ds.get("emp_custom", {}), pendekat_aktif_list)
                df_kin_ds, _, _, _ = hitung_kinerja_lengkap(d_temp_ds, p_ds.get("emp_custom", {}), pendekat_aktif_list, fase, w_MS, w_K, F_UK)
                rows_ringkas_ds.append({
                    "Periode / Dataset": f"▶ {n_ds}" if n_ds == st.session_state.dataset_aktif else n_ds,
                    "Total Volume (kend)": round(float(df_k_ds[["MP (kend)", "KB (kend)", "SM (kend)", "KTB (kend)"]].sum().sum()), 0),
                    "Total Arus Q (smp)": round(float(df_k_ds["Total Arus Q (smp)"].sum()), 1),
                    "Max DJ": round(float(df_kin_ds["DJ"].max()), 3) if not df_kin_ds.empty else 0.0,
                    "Tundaan Rata-rata (s/smp)": round(float(df_kin_ds["Tundaan (s/smp)"].mean()), 2) if not df_kin_ds.empty else 0.0,
                    "LOS Terburuk": str(df_kin_ds["LOS"].max()) if not df_kin_ds.empty else "A",
                })
            with st.expander("📊 Ringkasan Perbandingan Antar Periode Survei", expanded=False):
                render_tabel_cantik(
                    pd.DataFrame(rows_ringkas_ds),
                    format_cols={
                        "Total Volume (kend)": "{:,.0f}",
                        "Total Arus Q (smp)": "{:,.1f}",
                        "Max DJ": "{:.3f}",
                        "Tundaan Rata-rata (s/smp)": "{:.2f}",
                    }
                )

        # ----------------------------------------------------------
        # UNDUH TEMPLATE EXCEL (.XLSX) & UPLOAD EXCEL / CSV
        # ----------------------------------------------------------
        st.markdown("#### 0b. Unduh Template Excel (.xlsx) & Upload Data Survei (.xlsx / .csv)")
        c_tpl, c_up = st.columns([1.35, 2.65])
        with c_tpl:
            template_xlsx_bytes = buat_template_excel_survei(
                pendekat_aktif=pendekat_aktif_list,
                data_input=data_input,
                interval_data=st.session_state.interval_data,
                jml_interval=jml_interval_aktif,
                durasi_menit=durasi_menit_aktif,
            )
            st.download_button(
                label="📥 Download Template Excel (.xlsx)",
                data=template_xlsx_bytes,
                file_name=f"Template_Survei_PKJI_{st.session_state.dataset_aktif.replace(' ', '_')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="btn_download_template_xlsx",
                use_container_width=True
            )
            st.caption("Template otomatis menyesuaikan pendekat aktif & menyertakan lembar petunjuk.")

        with c_up:
            uploaded_survey = st.file_uploader(
                "Upload File Survei Manual (.xlsx atau .csv)",
                type=["xlsx", "xls", "csv"],
                key="m1_file_uploader",
                help="Unggah file .xlsx berbasis template atau .csv dengan kolom Pendekat, MP, KB, SM, KTB (dan opsional Tipe_Pendekat, Lebar_L_m, Lebar_BKiJT_m, Lebar_Efektif_LE_m, Waktu_Hijau_Awal_wH_s)."
            )

        if uploaded_survey is not None:
            token_upload = f"{uploaded_survey.name}:{uploaded_survey.size}:{st.session_state.dataset_aktif}"
            if st.session_state.last_uploaded_token != token_upload:
                parsed_res, err_msg = parse_file_survei_upload(
                    uploaded_survey,
                    pendekat_aktif=pendekat_aktif_list,
                    jml_interval_aktif=jml_interval_aktif,
                )
                st.session_state.last_uploaded_token = token_upload
                if err_msg:
                    st.session_state.upload_preview_df = None
                    st.session_state.upload_status_msg = ("error", err_msg)
                else:
                    jml_int_up = int(parsed_res["jml_interval"])
                    st.session_state.interval_cfg["jumlah_interval"] = jml_int_up
                    st.session_state["m1_jml_interval"] = jml_int_up
                    st.session_state.interval_data = json.loads(json.dumps(parsed_res["interval_data"]))

                    for p_u, g_u in parsed_res.get("geo_updates", {}).items():
                        base_u = dict(st.session_state.pendekat_tersimpan.get(p_u, DEFAULT_INPUT[p_u]))
                        base_u.update(g_u)
                        st.session_state.pendekat_tersimpan[p_u] = base_u
                        if "tipe" in g_u:
                            st.session_state[f"tipe_{p_u}"] = g_u["tipe"]
                        if "L" in g_u:
                            st.session_state[f"L_{p_u}"] = parse_angka_aman(g_u["L"], 7.0, min_val=0.5)
                        if "L_BKiJT" in g_u:
                            st.session_state[f"bk_{p_u}"] = parse_angka_aman(g_u["L_BKiJT"], 0.0, min_val=0.0)
                        if "w_H" in g_u:
                            st.session_state[f"wH_{p_u}"] = parse_angka_aman(g_u["w_H"], 25.0, min_val=0.0)

                    st.session_state.upload_preview_df = parsed_res["preview_df"]
                    st.session_state.upload_status_msg = ("success", parsed_res["pesan"])
                    st.session_state.hasil_pertama_df = None
                    st.session_state.hasil_pertama_detail = None
                    simpan_state_ke_dataset_aktif()
                    st.rerun()

        if st.session_state.upload_status_msg:
            tipe_msg, isi_msg = st.session_state.upload_status_msg
            if tipe_msg == "error":
                st.error(f"⚠️ {isi_msg}")
            else:
                st.success(f"✅ {isi_msg}")
                if st.session_state.upload_preview_df is not None and not st.session_state.upload_preview_df.empty:
                    with st.expander("👁️ Pratinjau Data Hasil Upload yang Terbaca", expanded=False):
                        st.dataframe(st.session_state.upload_preview_df, use_container_width=True, hide_index=True)

        # ----------------------------------------------------------
        # 1. PENGATURAN INTERVAL WAKTU & SLOT / JAM PUNCAK
        # ----------------------------------------------------------
        st.markdown("#### 1. Pengaturan Interval Waktu & Pemilihan Slot / Jam Puncak")
        c_int1, c_int2, c_int3, c_int4 = st.columns([1.4, 1.2, 1.2, 1.7])

        opsi_menit = ["5 menit", "10 menit", "15 menit", "Kustom (menit)"]
        idx_menit = opsi_menit.index(cfg_aktif["pilihan_menit"]) if cfg_aktif["pilihan_menit"] in opsi_menit else 2

        with c_int1:
            pilihan_menit_baru = st.selectbox(
                "Durasi per Interval",
                opsi_menit,
                index=idx_menit,
                key="m1_pilihan_menit"
            )

        with c_int2:
            if pilihan_menit_baru == "Kustom (menit)":
                menit_kustom_baru = st.number_input(
                    "Interval Kustom (menit)",
                    min_value=1,
                    max_value=60,
                    value=int(cfg_aktif.get("menit_kustom", 15)),
                    step=1,
                    key="m1_menit_kustom"
                )
                durasi_menit_baru = int(menit_kustom_baru)
            else:
                durasi_menit_baru = int(pilihan_menit_baru.split()[0])
                menit_kustom_baru = durasi_menit_baru
                st.metric("Durasi Aktif", f"{durasi_menit_baru} menit")

        with c_int3:
            saran_jml = max(1, min(12, 60 // max(1, durasi_menit_baru)))
            jml_awal = int(cfg_aktif.get("jumlah_interval", saran_jml))
            jml_interval_baru = st.number_input(
                "Jumlah Interval",
                min_value=1,
                max_value=24,
                value=min(24, max(1, jml_awal)),
                step=1,
                key="m1_jml_interval",
                help="Misal: 4 interval × 15 menit = 60 menit."
            )

        with c_int4:
            opsi_puncak = [
                "Semua Interval Aktif (Total)",
                "Jam Puncak (4 Interval Tersibuk)",
                "Slot Interval Tertentu"
            ]
            idx_puncak = opsi_puncak.index(mode_puncak_aktif) if mode_puncak_aktif in opsi_puncak else 0
            mode_puncak_baru = st.selectbox(
                "Mode Rekap / Slot Waktu",
                opsi_puncak,
                index=idx_puncak,
                key="m1_mode_puncak_sel"
            )

        slot_terpilih_baru = 0
        if mode_puncak_baru == "Slot Interval Tertentu":
            daftar_slot_lbl = [
                f"Interval {i + 1} ({i * durasi_menit_baru:02d}–{(i + 1) * durasi_menit_baru:02d} mnt)"
                for i in range(int(jml_interval_baru))
            ]
            slot_idx_aman = min(max(0, slot_terpilih_aktif), max(0, len(daftar_slot_lbl) - 1))
            slot_lbl_dipilih = st.selectbox(
                "Pilih Slot Interval Spesifik:",
                daftar_slot_lbl,
                index=slot_idx_aman,
                key="m1_slot_terpilih_sel"
            )
            slot_terpilih_baru = daftar_slot_lbl.index(slot_lbl_dipilih)

        for p in SEMUA_PENDEKAT:
            list_p = st.session_state.interval_data.setdefault(p, [])
            while len(list_p) < jml_interval_baru:
                list_p.append({"MP": 0, "KB": 0, "SM": 0, "KTB": 0})

        perlu_rerun_cfg = (
            pilihan_menit_baru != cfg_aktif["pilihan_menit"]
            or int(menit_kustom_baru) != int(cfg_aktif["menit_kustom"])
            or int(jml_interval_baru) != int(cfg_aktif["jumlah_interval"])
            or mode_puncak_baru != mode_puncak_aktif
            or int(slot_terpilih_baru) != int(slot_terpilih_aktif)
        )

        st.session_state.interval_cfg = {
            "pilihan_menit": pilihan_menit_baru,
            "menit_kustom": int(menit_kustom_baru),
            "jumlah_interval": int(jml_interval_baru),
            "metode_agregasi": DEFAULT_INTERVAL_CFG["metode_agregasi"]
        }
        ds_aktif_obj["mode_slot_puncak"] = mode_puncak_baru
        ds_aktif_obj["slot_terpilih"] = int(slot_terpilih_baru)

        total_durasi_menit = durasi_menit_baru * jml_interval_baru
        st.info(
            f"Dataset **{st.session_state.dataset_aktif}** | Rentang pencatatan: **{jml_interval_baru} interval × {durasi_menit_baru} menit = {total_durasi_menit} menit** | "
            f"Mode rekap aktif: **{mode_puncak_baru}**."
        )

        # ----------------------------------------------------------
        # 2. EDITOR GEOMETRI & PARAMETER AWAL PENDEKAT (INTERAKTIF)
        # ----------------------------------------------------------
        st.markdown("#### 2. Ringkasan Data Geometri & Parameter Awal Pendekat")
        col_le_opt1, col_le_opt2 = st.columns([2.6, 1.4])
        with col_le_opt1:
            st.caption(
                "Ubah langsung **Tipe Pendekat**, **Lebar L (m)**, **Lebar BKiJT (m)**, **Waktu Hijau Awal w_H (s)**, "
                "serta nilai **eMP** pada tabel di bawah. Perubahan otomatis tersinkronisasi ke perhitungan dan mode berikutnya."
            )
        with col_le_opt2:
            le_manual_toggle = st.checkbox(
                "Override L_E (m) secara manual",
                value=bool(st.session_state.le_manual_aktif),
                key="chk_le_manual_m1",
                help="Jika dicentang, nilai Lebar Efektif L_E (m) dapat disesuaikan manual; jika tidak dicentang, L_E dihitung otomatis dari L - L_BKiJT."
            )
            st.session_state.le_manual_aktif = bool(le_manual_toggle)

        rows_geo_edit = []
        for p in pendekat_aktif_list:
            d_p = data_input.get(p, DEFAULT_INPUT[p])
            tipe_p = "O" if str(d_p.get("tipe", "P")).upper() == "O" else "P"
            l_p = parse_angka_aman(d_p.get("L", DEFAULT_INPUT[p]["L"]), DEFAULT_INPUT[p]["L"], min_val=0.5)
            bk_p = parse_angka_aman(d_p.get("L_BKiJT", 0.0), 0.0, min_val=0.0)
            wh_p = parse_angka_aman(d_p.get("w_H", 25.0), 25.0, min_val=0.0)
            le_p = hitung_le_efektif(l_p, bk_p, d_p.get("L_E_manual", None) if st.session_state.le_manual_aktif else None)
            emp_p = custom_emp_map.get(p, get_emp_pkji(tipe_p))
            ket_p = str(st.session_state.keterangan_pendekat.get(p, "") or "").strip()

            rows_geo_edit.append({
                "Pendekat": format_label_pendekat(p, st.session_state.keterangan_pendekat, mode="inline") if ket_p else p,
                "_arah": p,
                "Tipe Pendekat": tipe_p,
                "Lebar L (m)": round(l_p, 2),
                "Lebar BKiJT (m)": round(bk_p, 2),
                "Lebar Efektif L_E (m)": round(le_p, 2),
                "Waktu Hijau Awal w_H (s)": round(wh_p, 1),
                "eMP_MP": round(parse_angka_aman(emp_p.get("MP"), get_emp_pkji(tipe_p)["MP"], min_val=0.0), 2),
                "eMP_KB": round(parse_angka_aman(emp_p.get("KB"), get_emp_pkji(tipe_p)["KB"], min_val=0.0), 2),
                "eMP_SM": round(parse_angka_aman(emp_p.get("SM"), get_emp_pkji(tipe_p)["SM"], min_val=0.0), 2),
                "eMP_KTB": round(parse_angka_aman(emp_p.get("KTB"), get_emp_pkji(tipe_p)["KTB"], min_val=0.0), 2),
            })

        df_geo_editor_in = pd.DataFrame(rows_geo_edit)
        disabled_geo_cols = ["Pendekat", "_arah"] + ([] if st.session_state.le_manual_aktif else ["Lebar Efektif L_E (m)"])

        edited_geo_df = st.data_editor(
            df_geo_editor_in,
            key=f"editor_geometri_{st.session_state.dataset_aktif}_{st.session_state.tipe_simpang}_{st.session_state.lengan_nonaktif}_{st.session_state.le_manual_aktif}_{st.session_state.tema_gelap}",
            use_container_width=True,
            hide_index=True,
            disabled=disabled_geo_cols,
            column_order=[
                "Pendekat", "Tipe Pendekat", "Lebar L (m)", "Lebar BKiJT (m)",
                "Lebar Efektif L_E (m)", "Waktu Hijau Awal w_H (s)",
                "eMP_MP", "eMP_KB", "eMP_SM", "eMP_KTB"
            ],
            column_config={
                "Pendekat": st.column_config.TextColumn("Pendekat", width="medium"),
                "Tipe Pendekat": st.column_config.SelectboxColumn("Tipe Pendekat", options=["P", "O"], required=True),
                "Lebar L (m)": st.column_config.NumberColumn("Lebar L (m)", min_value=0.5, step=0.5, format="%.2f"),
                "Lebar BKiJT (m)": st.column_config.NumberColumn("Lebar BKiJT (m)", min_value=0.0, step=0.5, format="%.2f"),
                "Lebar Efektif L_E (m)": st.column_config.NumberColumn(
                    "Lebar Efektif L_E (m)" + (" [Manual]" if st.session_state.le_manual_aktif else " [Otomatis]"),
                    min_value=0.5, step=0.5, format="%.2f"
                ),
                "Waktu Hijau Awal w_H (s)": st.column_config.NumberColumn("Waktu Hijau Awal w_H (s)", min_value=0.0, step=1.0, format="%.1f"),
                "eMP_MP": st.column_config.NumberColumn("eMP (MP)", min_value=0.0, step=0.05, format="%.2f"),
                "eMP_KB": st.column_config.NumberColumn("eMP (KB)", min_value=0.0, step=0.05, format="%.2f"),
                "eMP_SM": st.column_config.NumberColumn("eMP (SM)", min_value=0.0, step=0.05, format="%.2f"),
                "eMP_KTB": st.column_config.NumberColumn("eMP (KTB)", min_value=0.0, step=0.05, format="%.2f"),
            }
        )

        berubah_geo = False
        emp_custom_terbaru = dict(st.session_state.emp_custom_tersimpan)

        for idx_g, p in enumerate(pendekat_aktif_list):
            row_ed = edited_geo_df.iloc[idx_g]
            prev_p = dict(st.session_state.pendekat_tersimpan.get(p, DEFAULT_INPUT[p]))

            tipe_baru = "O" if str(row_ed.get("Tipe Pendekat", prev_p.get("tipe", "P"))).upper() == "O" else "P"
            l_baru = parse_angka_aman(row_ed.get("Lebar L (m)"), prev_p.get("L", DEFAULT_INPUT[p]["L"]), min_val=0.5)
            bk_baru = parse_angka_aman(row_ed.get("Lebar BKiJT (m)"), prev_p.get("L_BKiJT", 0.0), min_val=0.0)
            wh_baru = parse_angka_aman(row_ed.get("Waktu Hijau Awal w_H (s)"), prev_p.get("w_H", 25.0), min_val=0.0)

            le_otomatis_baru = max(0.5, l_baru - bk_baru)
            if st.session_state.le_manual_aktif:
                le_input_baru = parse_angka_aman(row_ed.get("Lebar Efektif L_E (m)"), le_otomatis_baru, min_val=0.5)
                le_manual_baru = round(le_input_baru, 2)
            else:
                le_manual_baru = None

            emp_default_tipe_baru = get_emp_pkji(tipe_baru)
            e_mp_baru = parse_angka_aman(row_ed.get("eMP_MP"), emp_default_tipe_baru["MP"], min_val=0.0)
            e_kb_baru = parse_angka_aman(row_ed.get("eMP_KB"), emp_default_tipe_baru["KB"], min_val=0.0)
            e_sm_baru = parse_angka_aman(row_ed.get("eMP_SM"), emp_default_tipe_baru["SM"], min_val=0.0)
            e_ktb_baru = parse_angka_aman(row_ed.get("eMP_KTB"), emp_default_tipe_baru["KTB"], min_val=0.0)

            if (
                tipe_baru != prev_p.get("tipe")
                or abs(l_baru - parse_angka_aman(prev_p.get("L"), l_baru)) > 1e-6
                or abs(bk_baru - parse_angka_aman(prev_p.get("L_BKiJT"), bk_baru)) > 1e-6
                or abs(wh_baru - parse_angka_aman(prev_p.get("w_H"), wh_baru)) > 1e-6
                or le_manual_baru != prev_p.get("L_E_manual")
            ):
                berubah_geo = True

            prev_p.update({
                "tipe": tipe_baru,
                "L": round(l_baru, 2),
                "L_BKiJT": round(bk_baru, 2),
                "L_E_manual": le_manual_baru,
                "w_H": round(wh_baru, 1),
            })
            st.session_state.pendekat_tersimpan[p] = prev_p
            data_input[p] = dict(prev_p, MP=data_input[p]["MP"], KB=data_input[p]["KB"], SM=data_input[p]["SM"], KTB=data_input[p]["KTB"])

            emp_baru_dict = {
                "MP": round(e_mp_baru, 2),
                "KB": round(e_kb_baru, 2),
                "SM": round(e_sm_baru, 2),
                "KTB": round(e_ktb_baru, 2),
            }
            emp_lama_dict = custom_emp_map.get(p, emp_default_tipe_baru)
            if (
                abs(emp_baru_dict["MP"] - parse_angka_aman(emp_lama_dict.get("MP"), emp_default_tipe_baru["MP"])) > 1e-6
                or abs(emp_baru_dict["KB"] - parse_angka_aman(emp_lama_dict.get("KB"), emp_default_tipe_baru["KB"])) > 1e-6
                or abs(emp_baru_dict["SM"] - parse_angka_aman(emp_lama_dict.get("SM"), emp_default_tipe_baru["SM"])) > 1e-6
                or abs(emp_baru_dict["KTB"] - parse_angka_aman(emp_lama_dict.get("KTB"), emp_default_tipe_baru["KTB"])) > 1e-6
            ):
                berubah_geo = True

            custom_emp_map[p] = emp_baru_dict
            emp_custom_terbaru[p] = emp_baru_dict

        st.session_state.emp_custom_tersimpan = emp_custom_terbaru
        simpan_state_ke_dataset_aktif()

        if berubah_geo:
            st.session_state.hasil_pertama_df = None
            st.session_state.hasil_pertama_detail = None
            st.rerun()

        # ----------------------------------------------------------
        # 3. INPUT VOLUME PER LENGAN & ARAH PERGERAKAN (MULTI-TABEL)
        # ----------------------------------------------------------
        st.markdown("#### 3. Input Volume Kendaraan per Lengan / Pendekat & Arah Pergerakan")
        st.caption(
            "Setiap lengan simpang memiliki beberapa tabel terpisah berdasarkan arah pergerakan (misalnya `Mayor -> Minor`, "
            "`Minor -> Mayor`, `Lurus / Belok`, atau arah kustom yang dapat ditambah/dihapus). Seluruh arah otomatis diagregasi ke pendekat aktif."
        )

        lengan_arah_aktif = pastikan_struktur_lengan_arah(
            ds_aktif_obj,
            pendekat_aktif_list,
            jml_interval_baru,
            durasi_menit_baru,
            interval_data_fallback=st.session_state.interval_data,
        )

        tabs_pendekat = st.tabs([
            f"📍 Lengan {p}" + (f" ({st.session_state.keterangan_pendekat[p]})" if st.session_state.keterangan_pendekat.get(p, "").strip() else "")
            for p in pendekat_aktif_list
        ])

        berubah_lengan_arah = False
        ds_token_safe = "".join(ch if ch.isalnum() else "_" for ch in str(st.session_state.dataset_aktif))

        for idx_tab, p in enumerate(pendekat_aktif_list):
            with tabs_pendekat[idx_tab]:
                c_p1, c_p2 = st.columns([2.5, 1.5])
                with c_p1:
                    ket_m1_val = st.text_input(
                        f"Keterangan Lokasi / Asal Arah Lengan {p} (Opsional)",
                        value=st.session_state.keterangan_pendekat.get(p, ""),
                        placeholder="Contoh: Arah dari Pakelan",
                        key=f"ket_m1_{p}"
                    )
                    st.session_state.keterangan_pendekat[p] = ket_m1_val
                with c_p2:
                    st.markdown("")
                    tipe_p_aktif = data_input.get(p, DEFAULT_INPUT[p]).get("tipe", "P")
                    emp_p_aktif = custom_emp_map.get(p, get_emp_pkji(tipe_p_aktif))
                    st.caption(
                        f"Tipe Pendekat: **{tipe_p_aktif}** "
                        f"({'Terlindung' if tipe_p_aktif == 'P' else 'Terlawan'}) | "
                        f"eMP: MP={emp_p_aktif['MP']:.2f}, KB={emp_p_aktif['KB']:.2f}, "
                        f"SM={emp_p_aktif['SM']:.2f}, KTB={emp_p_aktif['KTB']:.2f}"
                    )

                arah_p_dict = lengan_arah_aktif.setdefault(p, {})
                c_add_a, c_del_a = st.columns([2.2, 1.8])
                with c_add_a:
                    nama_arah_baru = st.text_input(
                        f"Tambah Arah Pergerakan Baru [{p}]",
                        value="",
                        placeholder="Contoh: Belok Kanan / Sub-Titik B",
                        key=f"inp_arah_baru_{ds_token_safe}_{p}"
                    )
                    if st.button(f"➕ Tambah Tabel Arah [{p}]", key=f"btn_arah_baru_{ds_token_safe}_{p}", use_container_width=True):
                        bersih_a = str(nama_arah_baru or "").strip()
                        if bersih_a and bersih_a not in arah_p_dict:
                            arah_p_dict[bersih_a] = buat_df_arah_kosong(jml_interval_baru, durasi_menit_baru, skala=0.0)
                            berubah_lengan_arah = True
                with c_del_a:
                    daftar_arah_p = list(arah_p_dict.keys())
                    arah_hapus_sel = st.selectbox(
                        f"Pilih Arah untuk Dihapus [{p}]",
                        daftar_arah_p if daftar_arah_p else ["-"],
                        key=f"sel_arah_hapus_{ds_token_safe}_{p}"
                    )
                    if st.button(
                        f"🗑️ Hapus Arah [{p}]",
                        key=f"btn_arah_hapus_{ds_token_safe}_{p}",
                        disabled=(len(daftar_arah_p) <= 1),
                        use_container_width=True
                    ):
                        if len(daftar_arah_p) > 1 and arah_hapus_sel in arah_p_dict:
                            arah_p_dict.pop(arah_hapus_sel, None)
                            berubah_lengan_arah = True

                for idx_a, nama_arah in enumerate(list(arah_p_dict.keys())):
                    df_arah_cur = arah_p_dict[nama_arah]
                    if not isinstance(df_arah_cur, pd.DataFrame) or df_arah_cur.empty:
                        df_arah_cur = buat_df_arah_kosong(jml_interval_baru, durasi_menit_baru, skala=0.0)
                        arah_p_dict[nama_arah] = df_arah_cur

                    st.markdown(f"**Tabel Arah: {html_lib.escape(nama_arah)}** (Lengan {html_lib.escape(p)})")
                    edited_arah_df = st.data_editor(
                        df_arah_cur,
                        key=f"editor_arah_{ds_token_safe}_{p}_{idx_a}_{durasi_menit_baru}_{jml_interval_baru}_{st.session_state.tema_gelap}",
                        use_container_width=True,
                        hide_index=True,
                        disabled=["Interval Waktu"],
                        column_config={
                            "Interval Waktu": st.column_config.TextColumn("Rentang Interval", width="medium"),
                            "MP (kend)": st.column_config.NumberColumn("MP (kend)", min_value=0, step=1, format="%d"),
                            "KB (kend)": st.column_config.NumberColumn("KB (kend)", min_value=0, step=1, format="%d"),
                            "SM (kend)": st.column_config.NumberColumn("SM (kend)", min_value=0, step=1, format="%d"),
                            "KTB (kend)": st.column_config.NumberColumn("KTB (kend)", min_value=0, step=1, format="%d"),
                        }
                    )

                    rows_update = []
                    for idx_i in range(min(jml_interval_baru, len(edited_arah_df))):
                        m_awal = idx_i * durasi_menit_baru
                        m_akhir = (idx_i + 1) * durasi_menit_baru
                        r_ed = edited_arah_df.iloc[idx_i]
                        baru_baris = {
                            "Interval Waktu": f"Interval {idx_i + 1} ({m_awal:02d}–{m_akhir:02d} mnt)",
                            "MP (kend)": max(0, int(round(aman_float(r_ed.get("MP (kend)", 0), 0.0, min_val=0.0)))),
                            "KB (kend)": max(0, int(round(aman_float(r_ed.get("KB (kend)", 0), 0.0, min_val=0.0)))),
                            "SM (kend)": max(0, int(round(aman_float(r_ed.get("SM (kend)", 0), 0.0, min_val=0.0)))),
                            "KTB (kend)": max(0, int(round(aman_float(r_ed.get("KTB (kend)", 0), 0.0, min_val=0.0)))),
                        }
                        rows_update.append(baru_baris)

                    df_baru_arah = pd.DataFrame(rows_update)
                    if not df_baru_arah.equals(df_arah_cur.reset_index(drop=True)):
                        arah_p_dict[nama_arah] = df_baru_arah
                        berubah_lengan_arah = True

        # Sinkronkan agregasi multi-arah ke interval_data & dataset aktif
        interval_agregat_baru = agregasi_lengan_arah_ke_interval(lengan_arah_aktif, jml_interval_baru, durasi_menit_baru)
        for p_all in SEMUA_PENDEKAT:
            st.session_state.interval_data[p_all] = interval_agregat_baru.get(p_all, [])
        ds_aktif_obj["lengan_arah"] = lengan_arah_aktif

        if berubah_lengan_arah or perlu_rerun_cfg:
            simpan_state_ke_dataset_aktif()
            st.session_state.hasil_pertama_df = None
            st.session_state.hasil_pertama_detail = None
            st.rerun()

        arus_m1_terbaru = hitung_agregasi_interval(
            st.session_state.interval_data,
            pendekat_aktif_list,
            jml_interval_baru,
            mode_puncak=mode_puncak_baru,
            slot_idx=slot_terpilih_baru,
        )
        data_input_m1 = {}
        for p in pendekat_aktif_list:
            d_copy = dict(data_input.get(p, DEFAULT_INPUT[p]))
            d_copy.update({
                "MP": arus_m1_terbaru[p]["MP"],
                "KB": arus_m1_terbaru[p]["KB"],
                "SM": arus_m1_terbaru[p]["SM"],
                "KTB": arus_m1_terbaru[p]["KTB"],
            })
            data_input_m1[p] = d_copy

        df_rincian_arah, df_rekap_lengan = buat_tabel_rekap_lengan_arah(
            lengan_arah_aktif, data_input_m1, custom_emp_map, pendekat_aktif_list
        )
        if not df_rekap_lengan.empty:
            st.markdown("#### 3b. Rekap Gabungan Otomatis per Lengan / Pendekat")
            render_tabel_cantik(
                df_rekap_lengan,
                format_cols={
                    "MP (kend)": "{:,.0f}",
                    "KB (kend)": "{:,.0f}",
                    "SM (kend)": "{:,.0f}",
                    "KTB (kend)": "{:,.0f}",
                    "Total Kend": "{:,.0f}",
                    "Total SMP": "{:,.2f}",
                },
                ket_pendekat_map=st.session_state.keterangan_pendekat
            )

        st.markdown("#### 4. Tabel Rekapitulasi Total Interval & Konversi Satuan SMP")
        df_konversi = hitung_konversi_smp(data_input_m1, custom_emp_map, pendekat_aktif_list)
        render_tabel_cantik(
            df_konversi,
            format_cols={
                "MP (kend)": "{:,.0f}",
                "KB (kend)": "{:,.0f}",
                "SM (kend)": "{:,.0f}",
                "KTB (kend)": "{:,.0f}",
                "MP (smp)": "{:,.2f}",
                "KB (smp)": "{:,.2f}",
                "SM (smp)": "{:,.2f}",
                "KTB (smp)": "{:,.2f}",
                "Total Arus Q (smp)": "{:,.2f}"
            },
            ket_pendekat_map=st.session_state.keterangan_pendekat
        )

        total_all_smp = df_konversi["Total Arus Q (smp)"].sum()
        st.metric("Total Arus Lalu Lintas Seluruh Pendekat Aktif", f"{total_all_smp:,.2f} smp")

    # ==========================================================
    # HITUNGAN TERPADU UNTUK MODE 2, MODE 3 & EKSPOR EXCEL
    # ==========================================================
    df_awal, c_s_awal, w_hh_awal, detail_awal = hitung_kinerja_lengkap(
        data_input, custom_emp_map, pendekat_aktif_list, fase, w_MS, w_K, F_UK
    )
    if (
        st.session_state.hasil_pertama_df is None
        or list(st.session_state.hasil_pertama_df["Pendekat"]) != pendekat_aktif_list
    ):
        st.session_state.hasil_pertama_df = df_awal.copy()
        st.session_state.hasil_pertama_detail = detail_awal

    df_konversi_global = hitung_konversi_smp(data_input, custom_emp_map, pendekat_aktif_list)

    default_l_safe = {
        p: get_param_pendekat_aman(data_input, p, "L", DEFAULT_INPUT[p]["L"])
        for p in SEMUA_PENDEKAT
    }
    default_bk_safe = {
        p: get_param_pendekat_aman(data_input, p, "L_BKiJT", DEFAULT_INPUT[p]["L_BKiJT"])
        for p in SEMUA_PENDEKAT
    }

    apill_fase_aktif = int(st.session_state.get("apill_n_fase", fase))
    apill_wms_aktif = parse_angka_aman(st.session_state.get("apill_w_ms", w_MS), w_MS, min_val=0.0)
    apill_wk_aktif = parse_angka_aman(st.session_state.get("apill_w_k", w_K), w_K, min_val=0.0)
    apill_siklus_mode_aktif = st.session_state.get("apill_siklus_mode", "Otomatis Webster (dibulatkan kelipatan 5 dtk)")
    apill_siklus_manual_aktif = (
        parse_angka_aman(st.session_state.get("apill_siklus_manual", 80.0), 80.0, min_val=20.0)
        if str(apill_siklus_mode_aktif).startswith("Manual")
        else None
    )

    override_tipe_global = {
        p: ("O" if str(st.session_state.get(f"apill_tipe_{p}", data_input.get(p, DEFAULT_INPUT[p]).get("tipe", "P"))).upper() == "O" else "P")
        for p in pendekat_aktif_list
    }
    override_L_global = {
        p: parse_angka_aman(st.session_state.get(f"apill_L_{p}", default_l_safe[p]), default_l_safe[p], min_val=0.5)
        for p in pendekat_aktif_list
    }
    override_BK_global = {
        p: parse_angka_aman(st.session_state.get(f"apill_BK_{p}", default_bk_safe[p]), default_bk_safe[p], min_val=0.0)
        for p in pendekat_aktif_list
    }

    apill_global = hitung_perencanaan_apill_webster(
        data_input=data_input,
        custom_emp_map=custom_emp_map,
        pendekat_aktif=pendekat_aktif_list,
        jumlah_fase=apill_fase_aktif,
        w_MS=apill_wms_aktif,
        w_K=apill_wk_aktif,
        F_UK=F_UK,
        override_L=override_L_global,
        override_BK=override_BK_global,
        override_tipe=override_tipe_global,
        override_siklus_manual=apill_siklus_manual_aktif,
    )
    df_apill_global = apill_global["df_apill"]
    df_pertama_global = st.session_state.hasil_pertama_df.copy()

    df_banding_global = pd.DataFrame({
        "Pendekat": df_pertama_global["Pendekat"],
        "Fase APILL": df_apill_global["Fase"],
        "w_H Awal (s)": df_pertama_global["w_H (s)"],
        "w_H APILL (s)": df_apill_global["w_H (s)"],
        "DJ Awal": df_pertama_global["DJ"],
        "DJ APILL": df_apill_global["DJ"],
        "ΔDJ": (df_apill_global["DJ"] - df_pertama_global["DJ"]).round(3),
        "PA Awal (m)": df_pertama_global["PA (m)"],
        "PA APILL (m)": df_apill_global["PA (m)"],
        "ΔPA (m)": (df_apill_global["PA (m)"] - df_pertama_global["PA (m)"]).round(1),
        "Tundaan Awal": df_pertama_global["Tundaan (s/smp)"],
        "Tundaan APILL": df_apill_global["Tundaan (s/smp)"],
        "ΔTundaan": (df_apill_global["Tundaan (s/smp)"] - df_pertama_global["Tundaan (s/smp)"]).round(2),
        "LOS Awal": df_pertama_global["LOS"],
        "LOS APILL": df_apill_global["LOS"]
    })

    df_band_fase_global, skenario_terbaik_global = hitung_perbandingan_skenario_fase(
        data_input=data_input,
        custom_emp_map=custom_emp_map,
        pendekat_aktif=pendekat_aktif_list,
        w_MS=apill_wms_aktif,
        w_K=apill_wk_aktif,
        F_UK=F_UK,
        override_L=override_L_global,
        override_BK=override_BK_global,
        override_tipe=override_tipe_global,
        override_siklus_manual=None,
        daftar_fase=[2, 3, 4],
    )

    # ==========================================================
    # SIDEBAR BAWAH: HISTORY & EKSPOR EXCEL TERSTRUKTUR
    # ==========================================================
    st.sidebar.divider()
    st.sidebar.subheader("🕒 History")
    if st.sidebar.button("💾 Simpan Sesi ke History", key="btn_simpan_history", use_container_width=True):
        catat_history(
            st.session_state.data_identitas,
            st.session_state.sinyal_tersimpan,
            st.session_state.pendekat_tersimpan,
            st.session_state.emp_custom_tersimpan,
            st.session_state.tipe_simpang,
            st.session_state.lengan_nonaktif,
            st.session_state.keterangan_pendekat,
            st.session_state.interval_cfg,
            st.session_state.interval_data
        )
        st.sidebar.success("Data tersimpan ke history.")

    if st.session_state.riwayat_penggunaan:
        opsi_hist = [item["label"] for item in reversed(st.session_state.riwayat_penggunaan)]
        pilih_hist = st.sidebar.selectbox("Riwayat tersimpan:", opsi_hist, key="sb_hist_select")
        if st.sidebar.button("📂 Muat History Terpilih", key="btn_muat_history", use_container_width=True):
            item_cocok = next((x for x in reversed(st.session_state.riwayat_penggunaan) if x["label"] == pilih_hist), None)
            if item_cocok:
                terapkan_snapshot(item_cocok)
                st.rerun()
    else:
        st.sidebar.caption("Belum ada riwayat tersimpan.")

    st.sidebar.subheader("📥 Ekspor Excel Terstruktur (.xlsx)")
    ket_map_aktif = st.session_state.keterangan_pendekat
    daftar_pendekat_ket = ", ".join(
        format_label_pendekat(p, ket_map_aktif, mode="inline") for p in pendekat_aktif_list
    )

    rows_geometri_xl = []
    for p in pendekat_aktif_list:
        d_p = data_input.get(p, DEFAULT_INPUT[p])
        emp_p = custom_emp_map.get(p, get_emp_pkji(d_p.get("tipe", "P")))
        l_p_xl = parse_angka_aman(d_p.get("L", 7.0), 7.0, min_val=0.5)
        bk_p_xl = parse_angka_aman(d_p.get("L_BKiJT", 0.0), 0.0, min_val=0.0)
        le_p_xl = hitung_le_efektif(l_p_xl, bk_p_xl, d_p.get("L_E_manual", None) if st.session_state.le_manual_aktif else None)
        rows_geometri_xl.append({
            "Pendekat": format_label_pendekat(p, ket_map_aktif, mode="inline"),
            "Tipe Pendekat": d_p.get("tipe", "P"),
            "Lebar L (m)": round(l_p_xl, 2),
            "Lebar BKiJT (m)": round(bk_p_xl, 2),
            "Lebar Efektif L_E (m)": round(le_p_xl, 2),
            "Waktu Hijau Awal w_H (s)": round(parse_angka_aman(d_p.get("w_H", 25.0), 25.0, min_val=0.0), 1),
            "eMP (MP/KB/SM/KTB)": f"{emp_p['MP']:.2f} / {emp_p['KB']:.2f} / {emp_p['SM']:.2f} / {emp_p['KTB']:.2f}",
        })
    df_geometri_xl = pd.DataFrame(rows_geometri_xl)

    rows_interval_excel = []
    for p in pendekat_aktif_list:
        label_p_xl = format_label_pendekat(p, ket_map_aktif, mode="inline")
        baris_p = st.session_state.interval_data.get(p, [])[:jml_interval_aktif]
        for idx_i, b_i in enumerate(baris_p):
            m_awal = idx_i * durasi_menit_aktif
            m_akhir = (idx_i + 1) * durasi_menit_aktif
            rows_interval_excel.append({
                "Pendekat": label_p_xl,
                "Interval": f"Interval {idx_i + 1} ({m_awal:02d}-{m_akhir:02d} mnt)",
                "MP (kend)": int(round(parse_angka_aman(b_i.get("MP", 0), 0.0, min_val=0.0))),
                "KB (kend)": int(round(parse_angka_aman(b_i.get("KB", 0), 0.0, min_val=0.0))),
                "SM (kend)": int(round(parse_angka_aman(b_i.get("SM", 0), 0.0, min_val=0.0))),
                "KTB (kend)": int(round(parse_angka_aman(b_i.get("KTB", 0), 0.0, min_val=0.0))),
            })
    df_interval_excel = pd.DataFrame(rows_interval_excel)

    max_dj_xl = df_awal["DJ"].max()
    los_xl = df_awal["LOS"].max()
    tundaan_xl = df_awal["Tundaan (s/smp)"].mean()
    rekom_xl_teks = (
        f"Direkomendasikan / Layak Dipertimbangkan Pemasangan APILL — DJ maks {max_dj_xl:.3f}, "
        f"tundaan rata-rata {tundaan_xl:.2f} s/smp, LOS terburuk {los_xl}. "
        f"Perencanaan APILL tetap disusun lengkap pada sheet Perhitungan APILL."
        if (max_dj_xl > 0.85 or los_xl in ("D", "E", "F") or tundaan_xl > 25.0)
        else (
            f"Belum Mendesak Pemasangan APILL pada Kondisi Saat Ini — DJ maks {max_dj_xl:.3f} (≤ 0,85), "
            f"tundaan rata-rata {tundaan_xl:.2f} s/smp, LOS terburuk {los_xl}. "
            f"Perencanaan APILL tetap disusun lengkap pada sheet Perhitungan APILL."
        )
    )

    excel_bytes = buat_workbook_excel_terstruktur(
        identitas=identitas,
        tgl_tampil=tgl_tampil,
        info_tipe_simpang=info_tipe_simpang,
        daftar_pendekat_ket=daftar_pendekat_ket,
        jml_interval=jml_interval_aktif,
        durasi_menit=durasi_menit_aktif,
        ukuran_kota=ukuran_kota,
        F_UK=F_UK,
        c_s_awal=c_s_awal,
        w_hh_awal=w_hh_awal,
        df_input_geometri=df_geometri_xl,
        df_interval_raw=df_interval_excel,
        df_konversi=siapkan_df_excel_dengan_keterangan(df_konversi_global, ket_map_aktif),
        apill_data=apill_global,
        df_apill=siapkan_df_excel_dengan_keterangan(df_apill_global, ket_map_aktif),
        df_kinerja_awal=siapkan_df_excel_dengan_keterangan(df_awal, ket_map_aktif),
        df_perbandingan=siapkan_df_excel_dengan_keterangan(df_banding_global, ket_map_aktif),
        df_band_fase=df_band_fase_global,
        ringkasan_rekomendasi=rekom_xl_teks,
    )

    st.sidebar.download_button(
        label="📊 Download Excel Terstruktur (.xlsx)",
        data=excel_bytes,
        file_name=f"PKJI_{identitas['nama_simpang'].replace(' ', '_') or 'Simpang'}_{st.session_state.dataset_aktif.replace(' ', '_')}_Terstruktur.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )

    format_tabel_lengkap = {
        "L_E (m)": "{:.2f}",
        "w_H (s)": "{:.1f}",
        "c_s (s)": "{:.1f}",
        "Q (smp)": "{:,.1f}",
        "J_0 (smp/jam)": "{:,.1f}",
        "J (smp/jam)": "{:,.1f}",
        "C (smp/jam)": "{:,.1f}",
        "DJ": "{:.3f}",
        "NQ_total (smp)": "{:.2f}",
        "PA (m)": "{:.1f}",
        "RKH": "{:.3f}",
        "NKH (smp)": "{:,.1f}",
        "Tundaan (s/smp)": "{:.2f}"
    }

    # ==========================================================
    # MODE 2: PERHITUNGAN LENGKAP HINGGA LOS + KESIMPULAN APILL
    # ==========================================================
    if mode_pilihan == "Mode 2: Perhitungan Lengkap & LOS":
        st.subheader("📊 Mode 2 — Tabel Perhitungan Kinerja Simpang Lengkap (Hingga LOS)")
        st.caption(
            f"Menampilkan analisis kinerja untuk **{info_tipe_simpang}** ({len(pendekat_aktif_list)} pendekat aktif) "
            f"pada periode/dataset **{st.session_state.dataset_aktif}**."
        )

        _, col_btn2 = st.columns([3, 1])
        with col_btn2:
            if st.button("📌 Jadikan Hitungan Pertama (Mode 3)", use_container_width=True):
                st.session_state.hasil_pertama_df = df_awal.copy()
                st.session_state.hasil_pertama_detail = detail_awal
                st.success("Hasil hitungan pertama berhasil diperbarui untuk Mode 3.")

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Rata-rata DJ", f"{df_awal['DJ'].mean():.3f}")
        k2.metric("Max Panjang Antrean (PA)", f"{df_awal['PA (m)'].max():.1f} m")
        k3.metric("Total Kendaraan Henti (NKH)", f"{df_awal['NKH (smp)'].sum():,.1f} smp")
        k4.metric("Tundaan Rata-rata & LOS", f"{df_awal['Tundaan (s/smp)'].mean():.2f} s/smp ({df_awal['LOS'].max()})")

        with st.expander("Rincian & Dasar Perhitungan Kinerja Eksisting", expanded=False):
            st.markdown(
                f"* **Waktu Siklus Estimasi & Waktu Hilang:** `WHH = {fase} × ({w_MS:.1f} + {w_K:.1f}) = {w_hh_awal:.1f} detik`, "
                f"`c_s = {c_s_awal:.1f} detik`, dengan faktor ukuran kota `F_UK = {F_UK:.2f}` (`{ukuran_kota}` juta jiwa).\n"
                f"* **Kriteria Evaluasi DJ & LOS:** Nilai `DJ ≤ 0,85` menandakan kapasitas masih mencukupi; kategori `LOS` ditentukan dari tundaan rata-rata (`T_LL + T_G`) sesuai pedoman PKJI."
            )

        st.markdown("### 📋 Tabel Rekapitulasi Perhitungan Simpang (Kapasitas, DJ, Antrean, NKH, Tundaan & LOS)")
        render_tabel_cantik(
            df_awal,
            format_cols=format_tabel_lengkap,
            ket_pendekat_map=st.session_state.keterangan_pendekat
        )

        pendekat_kritis = df_awal[df_awal["DJ"] > 0.85]["Pendekat"].tolist()
        max_dj = df_awal["DJ"].max()
        rata_dj = df_awal["DJ"].mean()
        max_pa = df_awal["PA (m)"].max()
        pendekat_max_pa = df_awal.loc[df_awal["PA (m)"].idxmax(), "Pendekat"]
        total_nkh = df_awal["NKH (smp)"].sum()
        rata_tundaan = df_awal["Tundaan (s/smp)"].mean()
        los_terburuk = df_awal["LOS"].max()
        total_q_simpang = df_awal["Q (smp)"].sum()
        jumlah_terlawan = sum(1 for p in pendekat_aktif_list if data_input.get(p, DEFAULT_INPUT[p]).get("tipe") == "O")

        layak_apill = (
            max_dj > 0.85
            or los_terburuk in ("D", "E", "F")
            or rata_tundaan > 25.0
            or max_pa >= 75.0
            or (jumlah_terlawan >= 2 and total_q_simpang >= 2000.0)
        )

        st.markdown("### 🚦 Kesimpulan & Rekomendasi Pemasangan APILL (PKJI 2023)")
        if layak_apill:
            alasan_list = []
            if max_dj > 0.85:
                alasan_list.append(
                    f"nilai DJ maksimum mencapai **{max_dj:.3f} (> 0,85)** pada pendekat "
                    + ", ".join(format_label_pendekat(p, st.session_state.keterangan_pendekat, mode="inline") for p in pendekat_kritis)
                )
            if los_terburuk in ("D", "E", "F"):
                alasan_list.append(f"tingkat pelayanan (LOS) mencapai kategori **{los_terburuk}**")
            if rata_tundaan > 25.0:
                alasan_list.append(f"tundaan rata-rata cukup tinggi (**{rata_tundaan:.2f} detik/smp**)")
            if max_pa >= 75.0:
                alasan_list.append(
                    f"panjang antrean maksimum mencapai **{max_pa:.1f} m** di Pendekat "
                    f"**{format_label_pendekat(pendekat_max_pa, st.session_state.keterangan_pendekat, mode='inline')}**"
                )
            if jumlah_terlawan >= 2 and total_q_simpang >= 2000.0:
                alasan_list.append(
                    f"terdapat **{jumlah_terlawan} pendekat terlawan (O)** dengan arus total **{total_q_simpang:,.1f} smp/jam** "
                    "sehingga pemisahan fase berpotensi menekan konflik silang/belok kanan"
                )
            alasan_teks = "; ".join(alasan_list) if alasan_list else "kinerja operasional dan potensi konflik simpang perlu pengendalian sinyal"

            st.markdown(
                f"""
                <div class="rekom-card rekom-urg">
                    <div class="rekom-title">🔴 Rekomendasi: Direkomendasikan / Layak Dipertimbangkan Pemasangan APILL</div>
                    <p>Berdasarkan evaluasi kinerja eksisting pada <strong>{html_lib.escape(info_tipe_simpang)}</strong>, pemasangan/pengendalian APILL layak dipertimbangkan karena {alasan_teks}. Total kendaraan henti (NKH) tercatat <strong>{total_nkh:,.1f} smp</strong> dengan rata-rata DJ <strong>{rata_dj:.3f}</strong>.</p>
                    <p style="margin-bottom:0;"><strong>Catatan:</strong> Tahapan <strong>perencanaan APILL tetap disediakan secara lengkap di Mode 3</strong> (penentuan fase, waktu merah semua/kuning, arus jenuh, RAS, siklus Webster, pembagian hijau efektif, dan evaluasi kinerja APILL) untuk kebutuhan perancangan maupun simulasi.</p>
                </div>
                """,
                unsafe_allow_html=True
            )
        else:
            st.markdown(
                f"""
                <div class="rekom-card rekom-ok">
                    <div class="rekom-title">🟢 Rekomendasi: Belum Mendesak Pemasangan APILL pada Kondisi Saat Ini</div>
                    <p>Pada <strong>{html_lib.escape(info_tipe_simpang)}</strong>, kinerja simpang eksisting masih tergolong terkendali dengan DJ maksimum <strong>{max_dj:.3f} (≤ 0,85)</strong>, rata-rata DJ <strong>{rata_dj:.3f}</strong>, panjang antrean maksimum <strong>{max_pa:.1f} m</strong>, total kendaraan henti (NKH) <strong>{total_nkh:,.1f} smp</strong>, tundaan rata-rata <strong>{rata_tundaan:.2f} detik/smp</strong>, dan LOS terburuk <strong>{los_terburuk}</strong>. Pemantauan keselamatan titik konflik tetap perlu dilakukan sesuai kaidah PKJI 2023.</p>
                    <p style="margin-bottom:0;"><strong>Catatan:</strong> Meskipun pemasangan APILL belum mendesak pada kondisi saat ini, <strong>perencanaan APILL tetap disediakan secara penuh di Mode 3</strong> untuk keperluan perancangan, proyeksi pertumbuhan arus, atau simulasi skenario sinyal.</p>
                </div>
                """,
                unsafe_allow_html=True
            )

        st.markdown("### 📐 Cek Detail Rumus per Perhitungan (Klik Tombol Rumus)")
        pendekat_aktif_rumus = st.selectbox(
            "Pilih Pendekat untuk Melihat Substitusi Angka:",
            pendekat_aktif_list,
            format_func=lambda p: format_label_pendekat(p, st.session_state.keterangan_pendekat, mode="inline")
        )

        daftar_rumus = [
            "Arus Lalu Lintas (Q)",
            "Lebar Efektif Pendekat (L_E)",
            "Arus Jenuh Dasar (J_0)",
            "Arus Jenuh Tersesuaikan (J)",
            "Kapasitas Pendekat (C)",
            "Derajat Kejenuhan (DJ)",
            "Jumlah Antrian (NQ_total)",
            "Panjang Antrian (PA)",
            "Rasio Kendaraan Henti (RKH)",
            "Tundaan Rata-Rata (T_total)"
        ]

        cols_rumus = st.columns(5)
        for idx, nama_r in enumerate(daftar_rumus):
            with cols_rumus[idx % 5]:
                if st.button(nama_r, key=f"btn_rumus_{idx}", use_container_width=True):
                    st.session_state.rumus_terpilih = nama_r

        det_pilihan = dict(detail_awal[pendekat_aktif_rumus])
        det_pilihan["pendekat_label"] = f"Pendekat {format_label_pendekat(pendekat_aktif_rumus, st.session_state.keterangan_pendekat, mode='inline')}"
        tampilkan_detail_rumus(st.session_state.rumus_terpilih, det_pilihan)

        st.markdown("### 📈 Grafik Perbandingan Kinerja per Pendekat")
        label_grafik = [
            format_label_pendekat(p, st.session_state.keterangan_pendekat, mode="newline")
            for p in df_awal["Pendekat"]
        ]

        plt.rcParams["text.color"] = palet_aktif["chart_text"]
        plt.rcParams["axes.labelcolor"] = palet_aktif["chart_text"]
        plt.rcParams["xtick.color"] = palet_aktif["chart_text"]
        plt.rcParams["ytick.color"] = palet_aktif["chart_text"]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.3))
        fig.patch.set_facecolor(palet_aktif["chart_bg"])
        for ax in (ax1, ax2):
            ax.set_facecolor(palet_aktif["chart_bg"])
            ax.tick_params(colors=palet_aktif["chart_text"])
            ax.xaxis.label.set_color(palet_aktif["chart_text"])
            ax.yaxis.label.set_color(palet_aktif["chart_text"])
            ax.title.set_color(palet_aktif["chart_text"])
            ax.grid(axis="y", linestyle=":", alpha=0.55, color=palet_aktif["chart_grid"])
            for spine in ax.spines.values():
                spine.set_color(palet_aktif["chart_grid"])

        colors = ["#DC2626" if x > 0.85 else palet_aktif["primary"] for x in df_awal["DJ"]]
        ax1.bar(label_grafik, df_awal["DJ"], color=colors)
        ax1.axhline(0.85, color="#DC2626", linestyle="--", label="Batas Kritis DJ = 0,85")
        ax1.set_title("Derajat Kejenuhan (DJ) per Pendekat")
        ax1.set_ylabel("DJ")
        ax1.set_ylim(0, max(1.0, df_awal["DJ"].max() * 1.2))
        leg = ax1.legend(facecolor=palet_aktif["chart_bg"], edgecolor=palet_aktif["chart_grid"])
        for text in leg.get_texts():
            text.set_color(palet_aktif["chart_text"])

        ax2.bar(label_grafik, df_awal["PA (m)"], color=palet_aktif["chart_bar_alt"])
        ax2.set_title("Panjang Antrean (PA) per Pendekat")
        ax2.set_ylabel("Panjang Antrean (meter)")

        plt.tight_layout()
        st.pyplot(fig, clear_figure=True)
        plt.close(fig)

        st.markdown("#### 🔍 Penjelasan Arti Grafik")
        st.markdown(
            "* **Grafik Kiri — Derajat Kejenuhan (DJ) per Pendekat:** Menunjukkan rasio perbandingan antara arus lalu lintas (`Q`) dengan kapasitas pendekat (`C`). Garis putus-putus merah menandakan **batas kritis DJ = 0,85** sesuai pedoman PKJI. Batang berwarna utama berarti nilai DJ masih di bawah batas kritis, sedangkan batang merah menunjukkan pendekat yang melewati batas kritis (`DJ > 0,85`) sehingga rawan kepadatan dan antrean berlebih.\n"
            "* **Grafik Kanan — Panjang Antrean (PA) per Pendekat:** Menggambarkan perkiraan panjang barisan kendaraan (dalam meter) yang mengantre di tiap lengan pendekat berdasarkan jumlah antrean (`NQ_total`) dan lebar efektif pendekat (`L_E`)."
        )

        st.markdown("### 📝 Penjelasan Hasil Perhitungan & Evaluasi Teknis")
        teks_rekomendasi = (
            "⚠️ Terdapat pendekat dengan nilai **DJ > 0,85** yaitu: **"
            + ", ".join(format_label_pendekat(p, st.session_state.keterangan_pendekat, mode="inline") for p in pendekat_kritis)
            + "**. Evaluasi yang dapat dilakukan antara lain: (1) menyesuaikan alokasi waktu hijau (w_H) proporsional terhadap rasio arus/kapasitas, (2) meninjau pengaturan fase sinyal atau pembatasan BKiJT bila mengganggu antrean, atau (3) mengevaluasi pelebaran lebar efektif pendekat (L_E) bila secara geometrik memungkinkan."
            if pendekat_kritis
            else "✅ Seluruh pendekat aktif memiliki nilai **DJ ≤ 0,85**, sehingga kapasitas pendekat masih mampu melayani arus lalu lintas eksisting. Evaluasi tetap disarankan untuk memantau tundaan, kendaraan henti (NKH), dan panjang antrean pada jam puncak serta menguji perancangan/skenario sinyal pada **Mode 3**."
        )

        st.markdown(
            f"* **Kapasitas & Derajat Kejenuhan (DJ):** Waktu siklus estimasi saat ini adalah **{c_s_awal:.1f} detik** (waktu hilang hijau total **{w_hh_awal:.1f} detik**). Rata-rata derajat kejenuhan simpang sebesar **{rata_dj:.3f}**. Menurut pedoman PKJI, nilai **DJ ≤ 0,85** menunjukkan kondisi operasional yang masih dapat ditoleransi.\n"
            f"* **Panjang Antrean, Kendaraan Henti & Tundaan:** Panjang antrean tertinggi terjadi pada **Pendekat {format_label_pendekat(pendekat_max_pa, st.session_state.keterangan_pendekat, mode='inline')}** sebesar **{max_pa:.1f} m**, total kendaraan henti sebesar **{total_nkh:,.1f} smp**, dan rata-rata tundaan simpang **{rata_tundaan:.2f} detik/smp**.\n"
            f"* **Evaluasi & Rekomendasi Perbaikan:** {teks_rekomendasi}"
        )

    # ==========================================================
    # MODE 3: PERENCANAAN & EVALUASI APILL (PKJI 2023 / WEBSTER)
    # ==========================================================
    elif mode_pilihan == "Mode 3: Perencanaan & Evaluasi APILL":
        st.subheader("🚦 Mode 3 — Perencanaan Waktu Sinyal & Evaluasi Kinerja APILL (PKJI 2023)")
        st.caption(
            f"Perencanaan APILL aktif untuk **{info_tipe_simpang}** ({len(pendekat_aktif_list)} pendekat aktif) "
            f"pada periode/dataset **{st.session_state.dataset_aktif}** berdasarkan tahapan PKJI 2023 dan metode Webster."
        )

        df_pertama = st.session_state.hasil_pertama_df.copy()

        for p in SEMUA_PENDEKAT:
            st.session_state.setdefault(f"apill_tipe_{p}", data_input.get(p, DEFAULT_INPUT[p]).get("tipe", "P"))
            st.session_state.setdefault(f"apill_L_{p}", default_l_safe[p])
            st.session_state.setdefault(f"apill_BK_{p}", default_bk_safe[p])

        st.session_state.setdefault("apill_n_fase", int(fase))
        st.session_state.setdefault("apill_w_ms", float(w_MS))
        st.session_state.setdefault("apill_w_k", float(w_K))
        st.session_state.setdefault("apill_siklus_mode", "Otomatis Webster (dibulatkan kelipatan 5 dtk)")
        st.session_state.setdefault("apill_siklus_manual", 80.0)

        st.markdown("#### 1. Penetapan Tipe Pendekat (P vs O), Geometri & Komponen Waktu Sinyal")
        c_s1, c_s2, c_s3, c_s4 = st.columns(4)
        with c_s1:
            n_fase_apill = st.selectbox(
                "Jumlah Fase Sinyal",
                [2, 3, 4],
                index=[2, 3, 4].index(int(st.session_state["apill_n_fase"])) if int(st.session_state["apill_n_fase"]) in [2, 3, 4] else 2,
                key="apill_n_fase_sel"
            )
            st.session_state["apill_n_fase"] = int(n_fase_apill)
        with c_s2:
            w_ms_apill = st.number_input(
                "Waktu Merah Semua w_MS (detik/fase)",
                min_value=0.0,
                max_value=20.0,
                value=parse_angka_aman(st.session_state.get("apill_w_ms"), w_MS, min_val=0.0, max_val=20.0),
                step=0.5,
                key="apill_w_ms_inp"
            )
            st.session_state["apill_w_ms"] = float(w_ms_apill)
        with c_s3:
            w_k_apill = st.number_input(
                "Waktu Kuning w_K (detik/fase)",
                min_value=0.0,
                max_value=10.0,
                value=parse_angka_aman(st.session_state.get("apill_w_k"), w_K, min_val=0.0, max_val=10.0),
                step=0.5,
                key="apill_w_k_inp"
            )
            st.session_state["apill_w_k"] = float(w_k_apill)
        with c_s4:
            mode_siklus_opsi = [
                "Otomatis Webster (dibulatkan kelipatan 5 dtk)",
                "Manual (Tentukan Waktu Siklus s)"
            ]
            mode_siklus_idx = mode_siklus_opsi.index(st.session_state["apill_siklus_mode"]) if st.session_state["apill_siklus_mode"] in mode_siklus_opsi else 0
            siklus_mode_apill = st.selectbox(
                "Penentuan Waktu Siklus (s)",
                mode_siklus_opsi,
                index=mode_siklus_idx,
                key="apill_siklus_mode_sel"
            )
            st.session_state["apill_siklus_mode"] = siklus_mode_apill

        siklus_manual_apill = None
        if str(siklus_mode_apill).startswith("Manual"):
            siklus_manual_apill = st.number_input(
                "Waktu Siklus Manual s (detik)",
                min_value=20.0,
                max_value=300.0,
                value=parse_angka_aman(st.session_state.get("apill_siklus_manual"), 80.0, min_val=20.0, max_val=300.0),
                step=5.0,
                key="apill_siklus_manual_inp"
            )
            st.session_state["apill_siklus_manual"] = float(siklus_manual_apill)

        with st.expander("📐 Pengaturan Tipe Pendekat (P/O) & Lebar Pendekat per Lengan (Opsional)", expanded=False):
            st.caption("Pilih tipe **P (Terlindung)** atau **O (Terlawan)** serta sesuaikan lebar pendekat `L` (m) dan `L_BKiJT` (m) untuk skenario perencanaan APILL.")
            cols_p_apill = st.columns(len(pendekat_aktif_list))
            for idx_p, p in enumerate(pendekat_aktif_list):
                with cols_p_apill[idx_p]:
                    st.markdown(f"**{format_label_pendekat(p, st.session_state.keterangan_pendekat, mode='inline')}**")
                    tipe_cur = "O" if str(st.session_state.get(f"apill_tipe_{p}", data_input.get(p, DEFAULT_INPUT[p]).get("tipe", "P"))).upper() == "O" else "P"
                    tipe_ap = st.selectbox(
                        f"Tipe [{p}]",
                        ["P", "O"],
                        index=0 if tipe_cur == "P" else 1,
                        key=f"apill_tipe_sel_{p}"
                    )
                    st.session_state[f"apill_tipe_{p}"] = tipe_ap

                    l_ap = st.number_input(
                        f"Lebar L (m) [{p}]",
                        min_value=0.5,
                        max_value=60.0,
                        value=parse_angka_aman(st.session_state.get(f"apill_L_{p}"), default_l_safe[p], min_val=0.5, max_val=60.0),
                        step=0.5,
                        key=f"apill_L_inp_{p}"
                    )
                    st.session_state[f"apill_L_{p}"] = float(l_ap)

                    bk_ap = st.number_input(
                        f"BKiJT (m) [{p}]",
                        min_value=0.0,
                        max_value=30.0,
                        value=parse_angka_aman(st.session_state.get(f"apill_BK_{p}"), default_bk_safe[p], min_val=0.0, max_val=30.0),
                        step=0.5,
                        key=f"apill_BK_inp_{p}"
                    )
                    st.session_state[f"apill_BK_{p}"] = float(bk_ap)

        override_tipe_apill = {p: st.session_state[f"apill_tipe_{p}"] for p in pendekat_aktif_list}
        override_L_apill = {p: st.session_state[f"apill_L_{p}"] for p in pendekat_aktif_list}
        override_BK_apill = {p: st.session_state[f"apill_BK_{p}"] for p in pendekat_aktif_list}

        apill_res = hitung_perencanaan_apill_webster(
            data_input=data_input,
            custom_emp_map=custom_emp_map,
            pendekat_aktif=pendekat_aktif_list,
            jumlah_fase=int(n_fase_apill),
            w_MS=float(w_ms_apill),
            w_K=float(w_k_apill),
            F_UK=F_UK,
            override_L=override_L_apill,
            override_BK=override_BK_apill,
            override_tipe=override_tipe_apill,
            override_siklus_manual=siklus_manual_apill,
        )
        df_apill = apill_res["df_apill"]
        detail_apill = apill_res["detail_per_pendekat"]

        apill_res_d = aman_dict(apill_res)
        n_fase_res = max(1, int(round(aman_float(apill_res_d.get("n_fase"), n_fase_apill, min_val=1, max_val=8))))
        whh_res = aman_float(apill_res_d.get("w_HH"), 0.0, min_val=0.0)
        ras_res = aman_float(apill_res_d.get("ras"), 0.0, min_val=0.0)
        s0_res = aman_float(apill_res_d.get("s0"), 60.0, min_val=0.0)
        s_sel_res = aman_float(apill_res_d.get("s_terpilih"), 60.0, min_val=0.0)
        gtot_res = aman_float(apill_res_d.get("hijau_efektif_total"), 0.0, min_val=0.0)
        kritis_fase_d = aman_dict(apill_res_d.get("kritis_per_fase"))
        wh_fase_d = aman_dict(apill_res_d.get("wh_per_fase"))
        detail_apill_d = aman_dict(detail_apill)
        dj_max_res = aman_float(df_apill["DJ"].max() if (isinstance(df_apill, pd.DataFrame) and not df_apill.empty and "DJ" in df_apill.columns) else 0.0, 0.0, min_val=0.0)
        los_max_res = str(df_apill["LOS"].max()) if (isinstance(df_apill, pd.DataFrame) and not df_apill.empty and "LOS" in df_apill.columns and not df_apill["LOS"].dropna().empty) else ("F" if ras_res >= 0.95 or dj_max_res >= 1.0 else "A")
        catatan_ras_res = str(apill_res_d.get("catatan_ras") or (
            "RAS ≥ 0,95 (mendekati/melebihi kapasitas jenuh)." if ras_res >= 0.95 else "Evaluasi rasio arus simpang (RAS) aktif."
        ))

        st.markdown("#### 2. Ringkasan Waktu Siklus, RAS & Alokasi Hijau Efektif per Fase")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Waktu Hilang Total (WHH)", f"{whh_res:.1f} s", f"{n_fase_res} fase")
        m2.metric("Rasio Arus Simpang (RAS)", f"{ras_res:.3f}", f"s0 = {s0_res:.1f} s")
        m3.metric("Waktu Siklus Terpilih (s)", f"{s_sel_res:.1f} s", f"g_tot = {gtot_res:.1f} s")
        m4.metric("DJ Maks / LOS APILL", f"{dj_max_res:.3f}", f"LOS {los_max_res}")

        st.info(catatan_ras_res)

        rows_fase_tbl = []
        for f_idx in range(1, n_fase_res + 1):
            p_f = [
                p for p in pendekat_aktif_list
                if int(round(aman_float(aman_dict(detail_apill_d.get(p)).get("fase"), 0))) == f_idx
            ]
            kritis_val = aman_float(kritis_fase_d.get(f_idx, kritis_fase_d.get(str(f_idx), 0.0)), 0.0, min_val=0.0)
            wh_val = aman_float(wh_fase_d.get(f_idx, wh_fase_d.get(str(f_idx), 0.0)), 0.0, min_val=0.0)
            rows_fase_tbl.append({
                "Fase": f"Fase {f_idx}",
                "Pendekat pada Fase": ", ".join(aman_label_pendekat(p, st.session_state.keterangan_pendekat, mode="inline") for p in p_f) if p_f else "-",
                "Pendekat Kritis": aman_penentu_fase_label(apill_res_d, f_idx, st.session_state.keterangan_pendekat),
                "(Rq/J)_kritis": round(kritis_val, 3),
                "Waktu Hijau Efektif w_H (s)": round(wh_val, 1),
            })
        render_tabel_cantik(
            pd.DataFrame(rows_fase_tbl),
            format_cols={"(Rq/J)_kritis": "{:.3f}", "Waktu Hijau Efektif w_H (s)": "{:.1f}"}
        )

        st.markdown("#### 3. Tabel Hasil Perencanaan & Kinerja APILL per Pendekat")
        render_tabel_cantik(
            df_apill,
            format_cols={
                "L_E (m)": "{:.2f}",
                "J_0 (smp/jam)": "{:,.1f}",
                "J (smp/jam)": "{:,.1f}",
                "Q (smp/jam)": "{:,.1f}",
                "Rq/J": "{:.3f}",
                "RF": "{:.3f}",
                "w_H (s)": "{:.1f}",
                "C (smp/jam)": "{:,.1f}",
                "DJ": "{:.3f}",
                "Nq (smp)": "{:.2f}",
                "PA (m)": "{:.1f}",
                "RKH": "{:.3f}",
                "NKH (smp)": "{:,.1f}",
                "T_LL (s/smp)": "{:.2f}",
                "T_G (s/smp)": "{:.2f}",
                "Tundaan (s/smp)": "{:.2f}",
            },
            ket_pendekat_map=st.session_state.keterangan_pendekat
        )

        # ----------------------------------------------------------
        # INSPEKTUR RUMUS & SUBSTITUSI PERHITUNGAN (LANGKAH DEMI LANGKAH)
        # ----------------------------------------------------------
        st.markdown("#### 4. 🔍 Inspektur Rumus & Substitusi Perhitungan (Langkah demi Langkah)")
        st.caption(
            "Klik tombol parameter cepat atau pilih parameter pada dropdown di bawah untuk melihat "
            "**1. Rumus (PKJI 2023)**, **2. Substitusi Angka**, dan **3. Hasil Akhir** secara langsung."
        )

        col_ins_p, col_ins_dd = st.columns([2.2, 1.8])
        with col_ins_p:
            pendekat_inspektur = st.selectbox(
                "Pilih Pendekat Aktif",
                pendekat_aktif_list,
                format_func=lambda p: format_label_pendekat(p, st.session_state.keterangan_pendekat, mode="inline"),
                key="inspektur_pendekat_sel"
            )

        param_aktif_key = st.session_state.get("inspektur_param_terpilih", "DJ")
        if param_aktif_key not in OPSI_INSPEKTUR_SA:
            param_aktif_key = "DJ"
            st.session_state["inspektur_param_terpilih"] = "DJ"

        if "inspektur_param_sel" not in st.session_state or st.session_state["inspektur_param_sel"] not in OPSI_INSPEKTUR_SA:
            st.session_state["inspektur_param_sel"] = param_aktif_key

        with col_ins_dd:
            st.selectbox(
                "Pilih Parameter (Dropdown)",
                OPSI_INSPEKTUR_SA,
                key="inspektur_param_sel",
                on_change=cb_sync_inspektur_dropdown
            )

        param_terpilih_final = st.session_state.get("inspektur_param_terpilih", "DJ")

        st.markdown("**Pilihan Parameter Cepat:**")
        cols_qp = st.columns(7)
        for idx_qp, qp_key in enumerate(QUICK_PARAMS_INSPEKTUR):
            with cols_qp[idx_qp % 7]:
                is_selected_qp = (qp_key == param_terpilih_final)
                btn_lbl = f"✓ {qp_key}" if is_selected_qp else qp_key
                st.button(
                    btn_lbl,
                    key=f"btn_qp_ins_{qp_key}",
                    type="primary" if is_selected_qp else "secondary",
                    on_click=cb_set_inspektur_param,
                    args=(qp_key,),
                    use_container_width=True
                )

        label_pend_ins = format_label_pendekat(pendekat_inspektur, st.session_state.keterangan_pendekat, mode="inline")
        render_inspektur_rumus_apill(
            param_key=param_terpilih_final,
            det=detail_apill.get(pendekat_inspektur, {}),
            label_pendekat=f"Pendekat {label_pend_ins}"
        )

        # ----------------------------------------------------------
        # PERBANDINGAN SKENARIO FASE (2, 3 & 4 FASE)
        # ----------------------------------------------------------
        st.markdown("#### 5. ⚖️ Perbandingan Skenario Pengaturan Fase (2, 3 & 4 Fase)")
        st.caption(
            "Membandingkan kinerja simpang (WHH, RAS, siklus Webster, DJ maksimum, panjang antrean maksimum, "
            "RKH, NKH, tundaan rata-rata, dan LOS terburuk) untuk skenario **2 Fase**, **3 Fase**, dan **4 Fase**."
        )

        df_band_fase_ui, skenario_terbaik_ui = hitung_perbandingan_skenario_fase(
            data_input=data_input,
            custom_emp_map=custom_emp_map,
            pendekat_aktif=pendekat_aktif_list,
            w_MS=float(w_ms_apill),
            w_K=float(w_k_apill),
            F_UK=F_UK,
            override_L=override_L_apill,
            override_BK=override_BK_apill,
            override_tipe=override_tipe_apill,
            override_siklus_manual=None,
            daftar_fase=[2, 3, 4],
        )

        render_tabel_cantik(
            df_band_fase_ui,
            format_cols={
                "WHH (s)": "{:.1f}",
                "RAS": "{:.3f}",
                "Siklus Webster s (s)": "{:.1f}",
                "Max DJ": "{:.3f}",
                "Max PA (m)": "{:.1f}",
                "RKH Rata-rata": "{:.3f}",
                "Total NKH (smp)": "{:,.1f}",
                "Tundaan Rata-rata (s/smp)": "{:.2f}",
            }
        )

        if skenario_terbaik_ui:
            st.markdown(
                f"""
                <div class="rekom-card rekom-ok">
                    <div class="rekom-title">💡 Rekomendasi Skenario Fase Terbaik: {html_lib.escape(skenario_terbaik_ui['label'])}</div>
                    <p style="margin-bottom:0;">Pada pengaturan <strong>{html_lib.escape(skenario_terbaik_ui['label'])}</strong>, diperoleh tundaan rata-rata <strong>{skenario_terbaik_ui['tundaan_avg']:.2f} s/smp</strong>, DJ maksimum <strong>{skenario_terbaik_ui['max_dj']:.3f}</strong>, panjang antrean maksimum <strong>{skenario_terbaik_ui['max_pa']:.1f} m</strong>, siklus Webster <strong>{skenario_terbaik_ui['siklus']:.1f} s</strong>, dan LOS terburuk <strong>{html_lib.escape(skenario_terbaik_ui['los_worst'])}</strong>.</p>
                </div>
                """,
                unsafe_allow_html=True
            )

        st.markdown("#### 6. Perbandingan Kinerja: Kondisi Awal vs Rencana APILL")
        render_tabel_cantik(
            df_banding_global,
            format_cols={
                "w_H Awal (s)": "{:.1f}",
                "w_H APILL (s)": "{:.1f}",
                "DJ Awal": "{:.3f}",
                "DJ APILL": "{:.3f}",
                "ΔDJ": "{:+.3f}",
                "PA Awal (m)": "{:.1f}",
                "PA APILL (m)": "{:.1f}",
                "ΔPA (m)": "{:+.1f}",
                "Tundaan Awal": "{:.2f}",
                "Tundaan APILL": "{:.2f}",
                "ΔTundaan": "{:+.2f}",
            },
            ket_pendekat_map=st.session_state.keterangan_pendekat
        )

    # ==========================================================
    # MODE 4: MATERI, RUMUS PKJI, CONTOH SOAL & QUOTE ANTI BURNOUT
    # ==========================================================
    else:
        st.subheader("📚 Mode 4 — Materi & Rumus-Rumus Perhitungan PKJI")

        st.markdown(
            """
            <div class="materi-card">
                <h4>📖 Pengantar Pedoman Kapasitas Jalan Indonesia (PKJI) — Simpang Bersinyal</h4>
                <p><strong>PKJI (Pedoman Kapasitas Jalan Indonesia)</strong> merupakan acuan teknis untuk mengevaluasi dan merencanakan kinerja operasional jalan serta persimpangan di Indonesia. Pada persimpangan bersinyal (APILL), pergerakan lalu lintas diatur menggunakan fase sinyal agar konflik antar-arus dapat dikendalikan dan kapasitas simpang dimanfaatkan secara terukur.</p>
                <p><strong>Konsep Utama:</strong></p>
                <ul>
                    <li><strong>Arus Lalu Lintas (Q):</strong> Seluruh kendaraan bermotor dan tak bermotor yang melewati pendekat dikonversi ke satuan mobil penumpang (<strong>smp</strong>) menggunakan ekivalensi mobil penumpang (<strong>eMP</strong>) sesuai tipe pendekat (<strong>P</strong> = terlindung, <strong>O</strong> = terlawan).</li>
                    <li><strong>Lebar Efektif (L_E) &amp; Kapasitas (C):</strong> Lebar pendekat efektif menentukan arus jenuh dasar (<strong>J_0</strong>) dan arus jenuh tersesuaikan (<strong>J</strong>), yang kemudian dikalikan dengan rasio waktu hijau terhadap waktu siklus (<strong>w_H / c_s</strong>) untuk memperoleh kapasitas pendekat (<strong>C</strong>).</li>
                    <li><strong>Derajat Kejenuhan (DJ):</strong> Rasio <strong>Q / C</strong> yang menjadi indikator utama tingkat pembebanan lalu lintas (batas acuan umum <strong>DJ ≤ 0,85</strong>).</li>
                    <li><strong>Antrean, Kendaraan Henti, Tundaan &amp; LOS:</strong> Menggambarkan panjang barisan kendaraan (<strong>PA</strong>), jumlah kendaraan yang berhenti (<strong>NKH</strong>), waktu tundaan rata-rata (<strong>T</strong>), serta tingkat pelayanan (<strong>Level of Service / LOS</strong> dari A hingga F).</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True
        )

        st.markdown("### 📐 Kumpulan Rumus & Penjelasan Variabel")

        with st.expander("1. Konversi Arus Lalu Lintas ke Satuan Mobil Penumpang (smp)", expanded=True):
            st.latex(r"Q = \sum (N_i \times eMP_i) = (MP \times eMP_{MP}) + (KB \times eMP_{KB}) + (SM \times eMP_{SM}) + (KTB \times eMP_{KTB})")
            st.markdown(
                "* **MP:** Mobil Penumpang | **KB:** Kendaraan Berat | **SM:** Sepeda Motor | **KTB:** Kendaraan Tidak Bermotor.\n"
                "* Nilai **eMP** menyesuaikan jenis kendaraan dan tipe pendekat (**P** = Terlindung, **O** = Terlawan)."
            )

        with st.expander("2. Lebar Efektif (L_E), Arus Jenuh (J_0 & J) dan Kapasitas (C)", expanded=True):
            st.latex(r"L_E = L - L_{BKiJT} \qquad ; \qquad J_0 = 600 \times L_E \qquad ; \qquad J = J_0 \times F_{UK}")
            st.latex(r"C = J \times \frac{w_H}{c_s}")
            st.markdown(
                "* **L_E:** Lebar efektif pendekat (m) | **L:** Lebar pendekat (m) | **L_BKiJT:** Lebar bagian jalan untuk Belok Kiri Jalan Terus (m).\n"
                "* **J_0:** Arus jenuh dasar (smp/jam hijau) | **F_UK:** Faktor penyesuaian ukuran kota | **J:** Arus jenuh tersesuaikan (smp/jam hijau).\n"
                "* **w_H:** Waktu hijau efektif (detik) | **c_s:** Waktu siklus (detik) | **C:** Kapasitas pendekat (smp/jam)."
            )

        with st.expander("3. Derajat Kejenuhan (DJ), Antrean (NQ & PA), Kendaraan Henti (NKH) & Tundaan (LOS)", expanded=True):
            st.latex(r"DJ = \frac{Q}{C}")
            st.latex(r"NQ_1 = 0{,}25 \times C \left[(DJ - 1) + \sqrt{(DJ - 1)^2 + \frac{8(DJ - 0{,}5)}{C}}\right] \quad (\text{untuk } DJ > 0{,}5)")
            st.latex(r"NQ_2 = \frac{1 - (w_H / c_s)}{1 - \min(1;\ DJ \cdot w_H / c_s)} \times \frac{Q}{3600} \times (c_s - w_H) \qquad ; \qquad NQ_{\text{total}} = NQ_1 + NQ_2")
            st.latex(r"PA = \frac{NQ_{\text{total}} \times 20}{L_E} \qquad ; \qquad RKH = 0{,}9 \times \frac{1 - (w_H / c_s)}{1 - \min(1;\ DJ \cdot w_H / c_s)} \qquad ; \qquad NKH = Q \times RKH")
            st.latex(r"T_{LL} = \frac{0{,}5 \times c_s \times (1 - w_H/c_s)^2}{1 - \min(1;\ DJ \cdot w_H/c_s)} + \frac{NQ_1 \times 3600}{C} \qquad ; \qquad T_G = (1 - RKH) \times 4 + RKH \times 6 \qquad ; \qquad T_{\text{total}} = T_{LL} + T_G")
            st.markdown(
                "* **Ambang Batas DJ:** Umumnya **DJ ≤ 0,85** menjadi acuan kinerja yang masih dapat diterima; bila **DJ > 0,85** berpotensi terjadi antrean panjang dan ketidakstabilan arus.\n"
                "* **Klasifikasi LOS (Tingkat Pelayanan) Berdasarkan Tundaan Rata-Rata (T_total):**\n"
                "  * **LOS A:** ≤ 5,0 detik/smp\n"
                "  * **LOS B:** > 5,0 – 15,0 detik/smp\n"
                "  * **LOS C:** > 15,0 – 25,0 detik/smp\n"
                "  * **LOS D:** > 25,0 – 40,0 detik/smp\n"
                "  * **LOS E:** > 40,0 – 60,0 detik/smp\n"
                "  * **LOS F:** > 60,0 detik/smp"
            )

        st.markdown("### ✏️ Contoh Soal & Pembahasan Langkah demi Langkah")
        with st.expander("Lihat Contoh Soal Perhitungan Pendekat Simpang Bersinyal", expanded=False):
            st.markdown(
                "**Soal:** Suatu pendekat tipe **P** memiliki lebar pendekat **L = 7,0 m**, **L_BKiJT = 0 m**, waktu hijau **w_H = 25 detik**, waktu siklus **c_s = 80 detik**, dan faktor ukuran kota **F_UK = 1,00**. "
                "Arus lalu lintas per jam tercatat: **MP = 500 kend**, **KB = 40 kend**, **SM = 900 kend**, **KTB = 0 kend**, dengan **eMP: MP = 1,0; KB = 1,3; SM = 0,2; KTB = 0,0**. "
                "Hitunglah **Q**, **L_E**, **J**, **C**, dan **DJ**!"
            )
            render_kotak_hitungan([
                "1) Q  = (500 × 1,0) + (40 × 1,3) + (900 × 0,2) + (0 × 0,0) = 500 + 52 + 180 + 0 = 732,0 smp/jam",
                "2) L_E = 7,0 - 0,0 = 7,00 m",
                "3) J_0 = 600 × 7,00 = 4.200,0 smp/jam hijau  -->  J = 4.200,0 × 1,00 = 4.200,0 smp/jam hijau",
                "4) C  = 4.200,0 × (25 / 80) = 1.312,5 smp/jam",
                "5) DJ = 732,0 / 1.312,5 = 0,558  (≤ 0,85, kapasitas masih mencukupi)"
            ])

        st.markdown("### 🌱 Jeda Sejenak & Semangat Belajar")
        st.markdown(
            f"""
            <div class="quote-box">
                <p>"{html_lib.escape(st.session_state.quote_sesi_ini)}"</p>
            </div>
            """,
            unsafe_allow_html=True
        )
        if st.button("✨ Ganti Quote Semangat", key="btn_ganti_quote"):
            st.session_state.quote_sesi_ini = pilih_quote_berbeda(st.session_state.quote_sesi_ini)
            st.rerun()
