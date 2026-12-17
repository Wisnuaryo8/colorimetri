"""UI text in Indonesian and English, plus number and time formatting.

Each entry is (Indonesian, English). Indonesian is the default on the
device; the wording of the screens follows the design document.
"""
from __future__ import annotations

from datetime import datetime

from app.core.quant import MG_DL_PER_MM

_LANG = {"id": 0, "en": 1}
_lang = "id"

MONTHS = {
    "id": ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}

S: dict[str, tuple[str, str]] = {
    # general
    "app_title": ("Kolorimeter Kreatinin", "Creatinine Colorimeter"),
    "ok": ("OK", "OK"), "cancel": ("Batal", "Cancel"), "close": ("Tutup", "Close"),
    "back": ("Kembali", "Back"), "home": ("Beranda", "Home"), "next": ("Lanjut", "Next"),
    "save": ("Simpan", "Save"), "yes": ("ya", "yes"), "no": ("tidak", "no"),
    "on": ("menyala", "on"), "off": ("mati", "off"), "refresh": ("Perbarui", "Refresh"),
    "error": ("Terjadi kesalahan", "Something went wrong"),
    "error_generic": ("Gagal: {msg}", "Failed: {msg}"),
    "working": ("Sedang bekerja…", "Working…"), "waiting": ("menunggu", "waiting"),
    "not_set": ("belum ada", "not set"), "other": ("Lain…", "Other…"),
    "step": ("Langkah {n}/4", "Step {n} of 4"),
    "not_a_number": ("Isi berupa angka, misalnya 2,5.", "Enter a number, for example 2.5."),
    "pass": ("lolos", "passed"), "warn": ("peringatan", "warning"), "fail": ("gagal", "failed"),
    "kb_shift": ("Huruf besar", "Shift"), "kb_space": ("Spasi", "Space"),
    "kb_delete": ("Hapus", "Delete"),
    "pin_prompt": ("PIN teknisi", "Technician PIN"),
    "pin_wrong_title": ("PIN salah", "Wrong PIN"),
    "pin_wrong": ("PIN tidak cocok. Pengaturan ini hanya untuk teknisi.",
                  "The PIN does not match. This setting is for technicians only."),

    # home
    "tile_measure": ("Ukur sampel", "Measure sample"),
    "tile_calibration": ("Kalibrasi", "Calibration"),
    "tile_history": ("Riwayat", "History"), "tile_device": ("Perangkat", "Device"),
    "cal_active_line": ("Kalibrasi aktif: Batch {batch} · {date} · R² {r2}",
                        "Active calibration: batch {batch} · {date} · R² {r2}"),
    "no_calibration": ("Belum ada kalibrasi aktif. Buat kalibrasi sebelum mengukur sampel.",
                       "No active calibration. Make a calibration before measuring samples."),
    "calibration_profile_changed": (
        "Kalibrasi aktif tidak berlaku karena setelan kamera, lampu, atau ROI berubah. "
        "Buat kalibrasi baru.",
        "The active calibration no longer applies because the camera, lamp or ROI settings "
        "changed. Make a new calibration."),
    "incubation": ("Inkubasi", "Incubating"),
    "incubation_none": ("tidak ada kuvet yang sedang diinkubasi", "no cuvettes incubating"),
    "queue_ready": ("{code}  siap difoto", "{code}  ready for photos"),
    "queue_left": ("{code}  {time} tersisa", "{code}  {time} left"),
    "queue_pre": ("{code}  pra-reaksi {time}", "{code}  pre-reaction {time}"),
    "queue_add": ("{code}  tambahkan sampel", "{code}  add the sample"),
    "warn_clock": ("Jam alat belum diatur (tidak ada RTC). Atur di Perangkat › Sistem agar "
                   "riwayat tidak kacau.",
                   "The clock is not set (no RTC). Set it in Device › System so the history "
                   "stays in order."),
    "warn_cal_old": ("Kalibrasi aktif sudah {days} hari. Pertimbangkan kalibrasi ulang.",
                     "The active calibration is {days} days old. Consider recalibrating."),
    "warn_disk": ("Ruang penyimpanan tinggal {gb} GB. Ekspor lalu hapus foto lama.",
                  "Only {gb} GB of storage left. Export, then remove old photos."),
    "warn_camera": ("Kamera tidak terdeteksi: {msg}", "Camera not detected: {msg}"),

    # identity
    "new_sample": ("Sampel baru", "New sample"),
    "sample_code": ("Kode sampel", "Sample code"),
    "code_auto": ("otomatis, bisa diubah", "automatic, can be changed"),
    "dilution": ("Pengenceran", "Dilution"),
    "dilution_other": ("Faktor pengenceran", "Dilution factor"),
    "dilution_invalid": ("Faktor pengenceran minimal 1.", "The dilution factor must be 1 or more."),
    "operator": ("Operator", "Operator"),
    "operator_pick": ("Pilih operator", "Choose the operator"),
    "operator_pick_short": ("Pilih", "Choose"),
    "operator_new": ("Nama baru", "New name"),
    "operator_none": ("Belum ada operator tersimpan.", "No operators saved yet."),
    "no_operator": ("tanpa operator", "no operator"),
    "note": ("Catatan", "Note"),
    "sample_code_required": ("Kode sampel wajib diisi.", "Enter a sample code."),

    # prep
    "prep_step1": ("1. Campur 0,2 mL bufer fosfat pH 6 + 2 mL GSH-AuNPs, tunggu {pre} menit",
                   "1. Mix 0.2 mL phosphate buffer pH 6 + 2 mL GSH-AuNPs, wait {pre} min"),
    "prep_step2": ("2. Tambahkan {what}, campur, lalu tekan Mulai",
                   "2. Add {what}, mix, then press Start"),
    "what_sample": ("1 mL sampel", "1 mL of sample"),
    "what_standard": ("1 mL larutan standar {conc} mM", "1 mL of the {conc} mM standard"),
    "what_blank": ("1 mL air tanpa kreatinin (blanko)", "1 mL of water without creatinine (blank)"),
    "start_pre": ("Mulai", "Start"), "start_pre_n": ("Mulai {n} menit", "Start {n} min"),
    "start_reaction": ("Mulai", "Start"),
    "start_reaction_n": ("Mulai {n} menit", "Start {n} min"),
    "pre_left": ("sisa waktu pra-reaksi", "pre-reaction time left"),
    "reaction_left": ("sisa waktu reaksi", "reaction time left"),
    "reaction_time": ("waktu reaksi", "reaction time"),
    "ready_photo": ("Siap difoto", "Ready for photos"),
    "ready_late": ("Lewat 30 menit sejak sampel ditambahkan. Selisih waktunya dicatat.",
                   "More than 30 min since the sample was added. The delay is recorded."),
    "ready_skipped": ("Timer dilewati. Hasil ditandai waktu reaksi tidak sesuai.",
                      "Timer skipped. The result is marked as off-protocol timing."),
    "add_other": ("Tambah sampel lain", "Add another sample"),
    "cancel_cuvette": ("Batalkan kuvet", "Cancel cuvette"),
    "cancel_text": ("Hapus {code} dari antrean? Data yang sudah tersimpan tetap ada.",
                    "Remove {code} from the queue? Data already saved is kept."),
    "skip": ("Lewati", "Skip"), "skip_title": ("Lewati timer?", "Skip the timer?"),
    "skip_text": ("Foto bisa diambil sekarang, tetapi hasilnya ditandai \"waktu reaksi tidak "
                  "sesuai\".",
                  "You can take the photos now, but the result is marked \"off-protocol "
                  "timing\"."),
    "skip_confirm": ("Lewati dan foto", "Skip and take photos"),
    "go_photo": ("Lanjut ke foto", "Go to photos"),

    # photo
    "photo": ("Foto", "Photo"),
    "chk_cuvette": ("Kuvet terpasang", "Cuvette inserted"),
    "chk_lamp": ("Lampu stabil", "Lamp stable"),
    "chk_locked": ("Setelan terkunci", "Settings locked"),
    "roi_sample": ("sampel", "sample"), "roi_reference": ("referensi", "reference"),
    "not_yet": ("belum", "not yet"), "not_set_up": ("belum diatur", "not set up"),
    "stable": ("stabil", "stable"), "unstable": ("tidak stabil", "unstable"),
    "warming": ("pemanasan {s} dtk", "warming up {s} s"),
    "settling": ("menunggu stabil, SD {sd}", "settling, SD {sd}"),
    "lamp_service_down": ("layanan LED mati", "LED service down"),
    "lamp_timeout": ("Lampu tidak stabil dalam {s} detik. Periksa daya LED, lalu tekan Coba lagi.",
                     "The lamp did not settle within {s} s. Check the LED power, then press "
                     "Try again."),
    "settings_mismatch": ("Kamera tidak memakai setelan profil. Hubungi teknisi.",
                          "The camera is not using the profile settings. Call a technician."),
    "presence_not_set": ("Cek kuvet belum diatur: rekam ruang kosong di Perangkat › Penyetelan.",
                         "Cuvette check not set up: record the empty chamber in Device › Setup."),
    "blank_reinsert": ("Lepas lalu pasang lagi kuvet blanko sebelum setiap ulangan.",
                       "Take the blank cuvette out and put it back before each replicate."),
    "camera_lost": ("Kamera tidak merespons. Periksa kabel kamera, lalu tekan Coba lagi.",
                    "The camera is not responding. Check the camera cable, then press Try again."),
    "roi_bad": ("ROI berada di luar gambar. Atur ulang di Perangkat.",
                "The ROI is outside the image. Set it again in Device."),
    "try_again": ("Coba lagi", "Try again"),
    "take_photos": ("Ambil {n} foto", "Take {n} photos"),
    "take_replicate": ("Ambil ulangan {k}/{n}", "Take replicate {k}/{n}"),
    "capturing": ("Memotret {i}/{n}…", "Taking photo {i}/{n}…"),
    "qc_failed": ("Foto tidak dipakai", "Photos not used"),
    "replicate_saved": ("Ulangan {k}/{n} tersimpan.", "Replicate {k}/{n} saved."),
    "standard_saved": ("Tersimpan: R {r}", "Saved: R {r}"),
    "next_standard": ("Foto berikutnya: {label}", "Next photo: {label}"),
    "back_to_cal": ("Kembali ke kalibrasi", "Back to calibration"),
    "qc_lamp_msg": ("Area referensi gelap, lampu mati atau rusak. Hubungi teknisi.",
                    "The reference area is dark: the lamp is off or broken. Call a technician."),
    "qc_presence_msg": ("Kuvet belum terpasang. Pasang kuvet, lalu ulangi.",
                        "No cuvette in the holder. Insert it, then try again."),
    "qc_saturated_msg": ("Gambar terlalu terang. Hubungi teknisi.",
                         "The image is too bright. Call a technician."),
    "qc_uniformity_msg": ("Ada gelembung atau pantulan. Ketuk kuvet, lap, lalu ulangi.",
                          "Bubbles or a reflection. Tap the cuvette, wipe it, then try again."),
    "qc_repeat_msg": ("Lampu belum stabil. Tunggu dan ulangi.",
                      "The lamp is not steady yet. Wait, then try again."),
    "qc_meta_msg": ("Setelan kamera tidak diterapkan. Hubungi teknisi.",
                    "The camera did not apply its settings. Call a technician."),

    # result
    "held": ("Hasil ditahan", "Result held"),
    "estimate": ("perkiraan, di bawah LoQ", "estimate, below LoQ"),
    "std_uncertainty": ("ketidakpastian baku", "standard uncertainty"),
    "lod_note": ("batas deteksi × pengenceran", "detection limit × dilution"),
    "upper_note": ("batas atas kurva × pengenceran", "upper end of the curve × dilution"),
    "in_cuvette": ("Di kuvet {conc} mM × pengenceran {dil}",
                   "In the cuvette {conc} mM × dilution {dil}"),
    "rgb_line": ("R {r}   G {g}   B {b}   ·   SD antar foto {sd} count",
                 "R {r}   G {g}   B {b}   ·   SD between photos {sd} count"),
    "cal_used": ("Kalibrasi: Batch {batch}, {date}", "Calibration: batch {batch}, {date}"),
    "st_ok": ("Dalam rentang kurva", "Within the curve range"),
    "st_below_loq": ("Di bawah LoQ (perkiraan)", "Below LoQ (estimate)"),
    "st_below_lod": ("Di bawah LoD", "Below LoD"),
    "st_above": ("Di atas batas kurva", "Above the curve range"),
    "st_hold": ("Ditahan: lampu bergeser", "Held: lamp drift"),
    "qc_passed": ("QC lolos", "QC passed"),
    "qc_passed_with": ("QC lolos dengan catatan:", "QC passed with notes:"),
    "qc_drift_msg": ("Lampu bergeser lebih dari 3 count dari saat kalibrasi.",
                     "The lamp moved more than 3 counts from the calibration."),
    "qc_drift_warn": ("lampu bergeser 1 sampai 3 count", "lamp moved 1 to 3 counts"),
    "qc_timing_early_warn": ("waktu reaksi tidak sesuai (timer dilewati)",
                             "off-protocol timing (timer skipped)"),
    "qc_timing_late_warn": ("difoto lebih dari 30 menit setelah sampel ditambahkan",
                            "photographed more than 30 min after the sample was added"),
    "qc_cal_old_warn": ("kalibrasi lebih dari 7 hari", "calibration older than 7 days"),
    "adv_less_dilution": ("Kurangi pengenceran bila memungkinkan.",
                          "Use less dilution if possible."),
    "adv_more_dilution": ("Encerkan lebih banyak, lalu ulangi.", "Dilute more, then repeat."),
    "adv_recalibrate": ("Buat kalibrasi baru, lalu ukur ulang sampel ini.",
                        "Make a new calibration, then measure this sample again."),
    "photo_detail": ("Detail foto", "Photo details"),
    "repeat": ("Ulangi", "Repeat"),
    "repeat_text": ("Hasil ini tetap tersimpan. Pengukuran ulang dibuat sebagai data baru.",
                    "This result stays saved. The repeat is stored as a new measurement."),
    "repeat_same": ("Foto ulang kuvet ini", "Photograph this cuvette again"),
    "repeat_new": ("Siapkan kuvet baru", "Prepare a new cuvette"),
    "next_sample": ("Sampel berikutnya", "Next sample"),

    # calibration
    "calibration": ("Kalibrasi", "Calibration"),
    "cal_new": ("Kalibrasi baru", "New calibration"),
    "cal_basis_note": ("Isi konsentrasi larutan standar 1 mL yang ditambahkan, bukan konsentrasi "
                       "akhir di kuvet.",
                       "Enter the concentration of the 1 mL standard you add, not the final "
                       "concentration in the cuvette."),
    "reagent_batch": ("Batch reagen", "Reagent batch"),
    "standards": ("Standar", "Standards"),
    "tpl_paper": ("12 standar (paper)", "12 standards (paper)"),
    "tpl_custom": ("Daftar sendiri", "Own list"),
    "tpl_custom_prompt": ("Konsentrasi (mM), pisahkan dengan ;",
                          "Concentrations (mM), separated by ;"),
    "tpl_parse_error": ("Daftar konsentrasi tidak terbaca. Contoh: 0; 0,5; 1; 1,5; 2",
                        "The list could not be read. Example: 0; 0.5; 1; 1.5; 2"),
    "cal_summary": ("{n} standar: {list} mM, ditambah blanko {blanks} ulangan.",
                    "{n} standards: {list} mM, plus {blanks} blank replicates."),
    "cal_start": ("Mulai kalibrasi", "Start calibration"),
    "batch_required": ("Batch reagen wajib diisi.", "Enter the reagent batch."),
    "conc_negative": ("Konsentrasi tidak boleh negatif.", "Concentrations cannot be negative."),
    "cal_need_points": ("Perlu minimal 5 standar dengan konsentrasi berbeda.",
                        "Needs at least 5 standards with different concentrations."),
    "cal_need_blanks": ("Perlu 10 ulangan blanko untuk LoD dan LoQ.",
                        "Needs 10 blank replicates for LoD and LoQ."),
    "cal_low_r2": ("R² di bawah 0,99, kalibrasi belum bisa diaktifkan.",
                   "R² is below 0.99, so the calibration cannot be activated."),
    "session_closed": ("Sesi kalibrasi ini sudah ditutup.", "This calibration session is closed."),
    "session_profile_changed": ("Setelan kamera berubah sejak kalibrasi ini dimulai. Mulai "
                                "kalibrasi baru.",
                                "The camera settings changed after this calibration started. "
                                "Start a new calibration."),
    "cal_active": ("Kalibrasi aktif", "Active calibration"),
    "cal_active_detail": ("{eq}  ·  R² {r2}\nLoD {lod} mM  ·  LoQ {loq} mM  ·  {n} titik\n"
                          "Batch {batch}  ·  {date}",
                          "{eq}  ·  R² {r2}\nLoD {lod} mM  ·  LoQ {loq} mM  ·  {n} points\n"
                          "Batch {batch}  ·  {date}"),
    "cal_valid": ("berlaku", "valid"),
    "cal_history": ("Riwayat kalibrasi", "Calibration history"),
    "cal_history_empty": ("Belum ada kalibrasi.", "No calibrations yet."),
    "cal_history_row": ("{date} · Batch {batch} · kanal {ch} · R² {r2}",
                        "{date} · batch {batch} · channel {ch} · R² {r2}"),
    "active": ("aktif", "active"),
    "cal_title_batch": ("Kalibrasi · Batch {batch}", "Calibration · batch {batch}"),
    "hint_photo": ("Berikutnya: foto {label}", "Next: photograph {label}"),
    "hint_start": ("Mulai kuvet berikutnya: {label}. Beri jeda sekitar 2 menit antar kuvet.",
                   "Start the next cuvette: {label}. Leave about 2 min between cuvettes."),
    "hint_wait": ("Semua kuvet sudah dimulai. Tunggu timer.", "All cuvettes started. Wait for "
                  "the timers."),
    "hint_all_done": ("Semua kuvet sudah difoto. Periksa kurva, lalu aktifkan.",
                      "Every cuvette is photographed. Check the curve, then activate."),
    "row_not_started": ("belum disiapkan", "not prepared"),
    "row_pre": ("pra-reaksi {time}", "pre-reaction {time}"),
    "row_add": ("tambahkan standar", "add the standard"),
    "row_incubating": ("inkubasi {time}", "incubating {time}"),
    "row_ready": ("siap difoto", "ready for photos"),
    "blank_progress": ("ulangan {k}/{n}", "replicate {k}/{n}"),
    "blank_done": ("{k} ulangan selesai", "{k} replicates done"),
    "excluded": ("dikecualikan: {reason}", "excluded: {reason}"),
    "channel": ("Kanal", "Channel"),
    "chart_x": ("Standar (mM)", "Standard (mM)"),
    "chart_empty": ("Grafik muncul setelah dua standar difoto.",
                    "The chart appears after two standards are photographed."),
    "channel_note": ("Hasil sampel memakai kanal yang aktif saat kalibrasi diaktifkan. Paper "
                     "memakai kanal R.",
                     "Samples use the channel selected at activation. The paper uses R."),
    "cal_ready": ("Siap diaktifkan.", "Ready to activate."),
    "activate": ("Aktifkan", "Activate"),
    "activate_text": ("Aktifkan kalibrasi ini? Kalibrasi aktif sebelumnya tetap tersimpan di "
                      "riwayat.",
                      "Activate this calibration? The previous one stays in the history."),
    "activated": ("Kalibrasi aktif. Sampel sekarang bisa diukur.",
                  "Calibration active. Samples can be measured now."),
    "add_point": ("Tambah titik", "Add point"),
    "add_point_prompt": ("Konsentrasi standar (mM)", "Standard concentration (mM)"),
    "cal_abandon_short": ("Batalkan", "Abandon"),
    "cal_abandon": ("Batalkan kalibrasi", "Abandon calibration"),
    "cal_abandon_text": ("Sesi ini ditutup tanpa diaktifkan. Foto dan data tetap tersimpan.",
                         "This session closes without activation. Photos and data are kept."),
    "open_timer": ("Buka timer", "Open timer"),
    "exclude": ("Kecualikan", "Exclude"),
    "exclude_reason": ("Alasan dikecualikan", "Reason for excluding"),
    "exclude_reason_required": ("Alasan wajib diisi.", "A reason is required."),
    "include": ("Sertakan lagi", "Include again"),
    "add_cuvette": ("Tambah ulangan kuvet", "Add another cuvette"),
    "standard_label": ("Standar {conc} mM", "Standard {conc} mM"),
    "blank_label": ("Blanko", "Blank"),

    # history and detail
    "history": ("Riwayat", "History"),
    "today": ("Hari ini", "Today"), "days7": ("7 hari", "7 days"),
    "all_dates": ("Semua tanggal", "All dates"),
    "all_status": ("Semua status", "All results"),
    "attention": ("Perlu perhatian", "Needs attention"),
    "export_usb": ("Ekspor ke USB", "Export to USB"),
    "history_empty": ("Belum ada hasil untuk pilihan ini.", "No results for this filter yet."),
    "history_count": ("{n} hasil", "{n} results"),
    "usb_none": ("Flashdisk tidak ditemukan. Pasang flashdisk, tunggu beberapa detik, lalu coba "
                 "lagi.",
                 "No USB stick found. Plug one in, wait a few seconds, then try again."),
    "usb_pick": ("Pilih flashdisk tujuan.", "Choose the USB stick."),
    "exporting": ("Mengekspor {n} hasil…", "Exporting {n} results…"),
    "export_done": ("Ekspor selesai: {folder}", "Export finished: {folder}"),
    "export_failed": ("Ekspor gagal: {msg}", "Export failed: {msg}"),
    "detail_title": ("{code} · detail", "{code} · details"),
    "roi_crop": ("potongan ROI sampel", "sample ROI crop"),
    "roi_hist": ("Histogram ROI", "ROI histogram"),
    "col_sd_r": ("SD R", "SD R"), "col_ref_r": ("Ref R", "Ref R"),
    "detail_cal": ("Kalibrasi: {eq} · Batch {batch} · {date}",
                   "Calibration: {eq} · batch {batch} · {date}"),
    "no_photos": ("Tidak ada foto untuk hasil ini.", "No photos for this result."),
    "photo_missing": ("Berkas foto tidak ditemukan: {path}", "Photo file not found: {path}"),
    "qc_lamp_name": ("Lampu", "Lamp"), "qc_presence_name": ("Kuvet terpasang", "Cuvette"),
    "qc_saturated_name": ("Saturasi", "Saturation"),
    "qc_uniformity_name": ("Keseragaman ROI", "ROI uniformity"),
    "qc_repeat_name": ("Keterulangan foto", "Photo repeatability"),
    "qc_drift_name": ("Drift lampu", "Lamp drift"),
    "qc_timing_name": ("Waktu reaksi", "Reaction time"),
    "qc_timing_early_name": ("Waktu reaksi", "Reaction time"),
    "qc_timing_late_name": ("Waktu reaksi", "Reaction time"),

    # device
    "device": ("Perangkat", "Device"),
    "tab_status": ("Status", "Status"), "tab_lamp": ("Lampu & ROI", "Lamp & ROI"),
    "tab_setup": ("Penyetelan", "Setup"), "tab_drift": ("Uji drift", "Drift test"),
    "tab_display": ("Tampilan", "Display"), "tab_system": ("Sistem", "System"),
    "tab_sim": ("Simulator", "Simulator"),
    "st_camera": ("Kamera", "Camera"), "st_light": ("Lampu LED", "LED lamp"),
    "st_profile": ("Profil", "Profile"), "st_calibration": ("Kalibrasi", "Calibration"),
    "st_storage": ("Penyimpanan", "Storage"), "st_version": ("Versi", "Version"),
    "st_mode": ("Mode", "Mode"),
    "light_status": ("{on}, GPIO {pin}", "{on}, GPIO {pin}"),
    "tuning_unknown": ("Kunci tuning tidak dikenal: {keys}", "Unknown tuning keys: {keys}"),
    "free_gb": ("{gb} GB kosong", "{gb} GB free"),
    "mode_sim": ("simulator (tanpa alat)", "simulator (no device)"),
    "mode_device": ("perangkat Raspberry Pi", "Raspberry Pi device"),
    "lamp_on": ("Nyalakan", "Turn on"), "lamp_off": ("Matikan", "Turn off"),
    "preview_off": ("Pratinjau mati. Tekan Nyalakan.", "Preview off. Press Turn on."),
    "roi_edit": ("Atur ROI", "Edit ROI"),
    "roi_left": ("geser ROI ke kiri", "move ROI left"), "roi_right": ("geser ROI ke kanan", "move ROI right"),
    "roi_up": ("geser ROI ke atas", "move ROI up"), "roi_down": ("geser ROI ke bawah", "move ROI down"),
    "roi_narrower": ("ROI lebih sempit", "narrower ROI"), "roi_wider": ("ROI lebih lebar", "wider ROI"),
    "roi_shorter": ("ROI lebih pendek", "shorter ROI"), "roi_taller": ("ROI lebih tinggi", "taller ROI"),

    "roi_info": ("x {x}, y {y}, {w} × {h} piksel", "x {x}, y {y}, {w} × {h} px"),
    "roi_save": ("Simpan ROI", "Save ROI"),
    "no_change": ("Tidak ada perubahan.", "Nothing changed."),
    "profile_change_text": ("Setelan baru disimpan sebagai profil baru. Kalibrasi aktif tidak "
                            "berlaku lagi dan harus dibuat ulang.",
                            "The settings are saved as a new profile. The active calibration "
                            "stops applying and must be made again."),
    "profile_saved": ("Profil baru tersimpan. Buat kalibrasi baru.",
                      "New profile saved. Make a new calibration."),
    "setup_intro": ("Pasang kuvet blanko dan nyalakan lampu 10 menit sebelum mulai. Kerjakan "
                    "berurutan dari atas.",
                    "Insert a blank cuvette and let the lamp run 10 min first. Work from the "
                    "top down."),
    "setup_auto": ("1. Ukur otomatis", "1. Auto measure"),
    "setup_expo_now": ("exposure {e} µs, gain {g}, white balance {cg}",
                       "exposure {e} µs, gain {g}, white balance {cg}"),
    "setup_expo_done": ("Exposure dikunci di kelipatan 2.500 µs dengan gain 1,0.",
                        "Exposure locked on a 2,500 µs step with gain 1.0."),
    "lens": ("Fokus", "Focus"),
    "lens_now": ("2. Fokus: lensa {v} dioptri", "2. Focus: lens {v} dioptres"),
    "lens_score": ("2. Fokus: lensa {v} dioptri, ketajaman {s}",
                   "2. Focus: lens {v} dioptres, sharpness {s}"),
    "setup_empty": ("3. Ruang kosong", "3. Empty chamber"),
    "setup_empty_text": ("Keluarkan kuvet dari dudukan, lalu tekan Rekam.",
                         "Take the cuvette out of the holder, then press Record."),
    "setup_empty_go": ("Rekam", "Record"),
    "empty_now": ("ruang kosong RGB {rgb}", "empty chamber RGB {rgb}"),
    "setup_bright": ("4. Cek terang", "4. Brightness"),
    "setup_bright_text": ("Pasang kuvet blanko, lalu tekan Cek.",
                          "Insert the blank cuvette, then press Check."),
    "setup_bright_go": ("Cek", "Check"),
    "bright_result": ("R blanko {r} (sasaran sekitar 200), referensi {ref} (batas 245)",
                      "blank R {r} (target about 200), reference {ref} (limit 245)"),
    "bright_ok": ("Terang sesuai. Simpan profil, lalu buat kalibrasi.",
                  "Brightness is fine. Save the profile, then calibrate."),
    "bright_adjust": ("Atur exposure per 2.500 µs sampai R blanko sekitar 200 dan referensi di "
                      "bawah 245.",
                      "Adjust the exposure in 2,500 µs steps until blank R is about 200 and the "
                      "reference stays below 245."),
    "setup_save": ("Simpan sebagai profil baru", "Save as new profile"),
    "drift_intro": ("Pasang kuvet blanko. Alat memotret sekali per menit selama 60 menit. "
                    "Perubahan R setelah 10 menit pertama harus 1 count atau kurang.",
                    "Insert a blank cuvette. One photo per minute for 60 minutes. After the "
                    "first 10 minutes R should change by 1 count or less."),
    "drift_start": ("Mulai uji drift", "Start drift test"),
    "drift_cancel": ("Hentikan", "Stop"),
    "drift_empty": ("Belum ada data uji drift.", "No drift test data yet."),
    "drift_progress": ("Menit {m} dari {n}", "Minute {m} of {n}"),
    "drift_result": ("Perubahan R setelah pemanasan: {d} count (batas {limit}).",
                     "R change after warm-up: {d} count (limit {limit})."),
    "drift_short": ("Uji dihentikan sebelum ada cukup data.",
                    "The test stopped before there was enough data."),
    "minutes": ("menit", "minutes"),
    "language": ("Bahasa", "Language"),
    "lang_saved": ("Bahasa tersimpan. Berlaku setelah aplikasi dibuka ulang.",
                   "Language saved. It applies after the app restarts."),
    "restart_app": ("Buka ulang aplikasi", "Restart the app"),
    "unit": ("Satuan hasil", "Result unit"),
    "unit_hint": ("1 mM kreatinin = 11,312 mg/dL. Perhitungan tetap dalam mM.",
                  "1 mM creatinine = 11.312 mg/dL. Calculations stay in mM."),
    "unit_saved": ("Satuan tersimpan.", "Unit saved."),
    "date_time": ("Tanggal dan jam", "Date and time"),
    "date_hint": ("Raspberry Pi 4 tidak punya jam berbaterai. Periksa jam setiap alat "
                  "dinyalakan tanpa jaringan.",
                  "The Raspberry Pi 4 has no battery clock. Check the time whenever it starts "
                  "without a network."),
    "set_time": ("Atur tanggal & jam", "Set date & time"),
    "set_time_prompt": ("Tanggal dan jam (YYYY-MM-DD HH:MM)", "Date and time (YYYY-MM-DD HH:MM)"),
    "power": ("Daya", "Power"),
    "exit_desktop": ("Keluar ke desktop", "Exit to desktop"),
    "shutdown": ("Matikan alat", "Shut down"),
    "shutdown_text": ("Tunggu layar mati sebelum mencabut daya. Mencabut daya langsung bisa "
                      "merusak kartu SD.",
                      "Wait for the screen to go dark before unplugging. Pulling the power "
                      "directly can damage the SD card."),
    "sim_command": ("Simulator: perintah tidak dijalankan ({cmd})",
                    "Simulator: command not run ({cmd})"),
    "command_failed": ("Perintah gagal: {cmd}\n{msg}", "Command failed: {cmd}\n{msg}"),
    "sim_intro": ("Simulator membuat foto kuvet dari kurva R, G, B pada paper. Konsentrasi di "
                  "sini memakai basis kurva (di kuvet, sebelum dikali pengenceran).",
                  "The simulator draws cuvette photos from the paper's R, G and B curves. The "
                  "concentration here is on the curve basis (in the cuvette, before dilution)."),
    "sim_next": ("Sampel berikutnya", "Next sample"),
    "sim_random": ("Acak", "Random"),
    "sim_random_on": ("acak 0,1 sampai 1,9 mM", "random 0.1 to 1.9 mM"),
    "sim_failures": ("Picu kondisi gagal", "Trigger a failure"),
    "sim_fail_drift": ("Lampu meredup", "Lamp drifting"),
    "sim_fail_bubble": ("Gelembung", "Bubbles"),
    "sim_fail_saturated": ("Gambar jenuh", "Saturated image"),
    "sim_fail_empty": ("Kuvet kosong", "No cuvette"),
    "sim_fail_camera": ("Kamera terputus", "Camera unplugged"),
}


def set_language(lang: str) -> None:
    global _lang
    _lang = lang if lang in _LANG else "id"


def current_language() -> str:
    return _lang


def t(key: str, **kw) -> str:
    entry = S.get(key)
    if entry is None:
        return key
    text = entry[_LANG[_lang]]
    return text.format(**kw) if kw else text


def tr_or(key: str, default: str) -> str:
    return t(key) if key in S else default


def fmt(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "–"
    text = f"{value:.{digits}f}"
    if text.startswith("-"):
        text = "−" + text[1:]
    return text.replace(".", ",") if _lang == "id" else text


def signed(value: float, digits: int = 2) -> str:
    return f"{'−' if value < 0 else '+'} {fmt(abs(value), digits)}"


def mmss(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def date_text(utc_iso: str | None, with_time: bool = True, iso: bool = False) -> str:
    dt = datetime.fromisoformat(utc_iso).astimezone() if utc_iso else datetime.now().astimezone()
    if iso:
        return dt.strftime("%Y-%m-%d %H:%M")
    text = f"{dt.day} {MONTHS[_lang][dt.month - 1]} {dt.year}"
    return f"{text}  {dt:%H:%M}" if with_time else text


def unit(ctx) -> str:
    return ctx.db.get_setting("unit", ctx.cfg["display"].get("unit", "mM"))


def conc_text(ctx, mM: float | None, with_unit: bool = True) -> str:
    if mM is None:
        return "–"
    if unit(ctx) == "mg/dL":
        v, u = mM * MG_DL_PER_MM, "mg/dL"
        digits = 1 if abs(v) >= 1 else 2
    else:
        v, u = mM, "mM"
        digits = 3 if abs(v) < 1 else (2 if abs(v) < 10 else 1)
    return f"{fmt(v, digits)} {u}" if with_unit else fmt(v, digits)


def run_title(run: dict) -> str:
    if run["kind"] == "standard":
        return t("standard_label", conc=fmt(run["std_conc_mM"] or 0, 2))
    if run["kind"] == "blank":
        return t("blank_label")
    d = run["dilution"]
    return f"{run['label']} · {fmt(d, 0 if d == int(d) else 1)}×"
