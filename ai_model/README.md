# Deteksi anomali pada data lingkungan

Isolation Forest dari scikit-learn menandai pembacaan yang berbeda dari pola umum dalam data. Model membaca suhu (°C), kelembapan relatif (%), konsentrasi PM2.5 dan CO₂ (ppm untuk CO₂), intensitas cahaya, serta kebisingan (dB).

## Melatih model

Jalankan dari folder utama repositori.

```sh
python ai_model/train_anomaly_model.py
```

Contoh pengaturan tambahan

```sh
python ai_model/train_anomaly_model.py --contamination 0.05 --seed 42 --estimators 100
```

Program membaca `dataset/clean_data.csv`, menambahkan hasil prediksi ke `ai_model/anomaly_result.csv`, dan menyimpan model terlatih di `ai_model/isolation_forest_model.pkl`. Lokasi berkas mengikuti letak skrip.

| Parameter | Fungsi |
|---|---|
| `contamination=0.05` | Perkiraan proporsi pencilan sebesar 5%. Nilainya harus lebih dari 0 dan paling tinggi 0,5. |
| `random_state=42` | Menetapkan nilai awal pengacakan agar percobaan dapat diulang dengan data dan versi pustaka yang sama. |
| `n_estimators=100` | Jumlah pohon dalam model. |

## Memeriksa dan membaca hasil

```sh
python -m unittest tests.test_anomaly_model -v
python scripts/validate_datasets.py
```

Pelatihan menolak data dengan kurang dari dua baris, kolom wajib yang hilang, angka tidak valid, atau proporsi pencilan di luar batas. Setelah melatih ulang, jalankan `python scripts/validate_datasets.py` untuk memeriksa kesesuaian data dan hasil prediksi.

- `anomaly_score` bernilai `1` untuk `Normal` dan `-1` untuk `Anomaly`. Nama kategorinya disimpan di `anomaly_label`.
- `decision_margin` menyimpan hasil `decision_function`. Nilai negatif menandakan anomali. Besarnya bergantung pada model. CSV lama tetap bisa dibaca tanpa kolom ini.
- Penanda di dasbor menggunakan suhu sebagai posisi vertikal. Karena model membaca enam variabel, posisi penanda tidak menjelaskan variabel penyebab prediksi.

## Menguji data yang belum dilihat model

    python -m ai_model.evaluate --seeds 7 42 123
    python -m ai_model.evaluate --seeds 7 42 123 --paired --strength 0.25 --json

Dari 1.000 sampel berurutan, 750 pertama digunakan untuk pelatihan dan 250 berikutnya untuk pengujian. Penanda gangguan buatan disimpan terpisah. Aturan status `Poor` diuji pada bagian data yang sama sebagai pembanding. Proses ini tidak mengubah CSV maupun model tersimpan.

Pada uji berpasangan, gangguan kuat dan lemah memakai nilai awal pengacakan yang sama. Setiap tingkat gangguan memiliki model sendiri. Selisih dihitung dari hasil gangguan yang disesuaikan dikurangi hasil gangguan penuh, hanya untuk pasangan dengan nilai yang tersedia. Tentukan kekuatan gangguan sebelum pengujian agar data uji tetap independen.

| Ukuran | Pertanyaan yang dijawab |
|---|---|
| Presisi | Dari semua sampel yang ditandai, berapa bagian yang benar-benar diberi gangguan? |
| Sensitivitas (*recall*) | Dari semua sampel yang diberi gangguan, berapa bagian yang terdeteksi? |
| Alarm palsu | Berapa bagian sampel tanpa gangguan yang ikut ditandai? |
| Deteksi per kejadian | Berapa bagian rangkaian gangguan berurutan yang terdeteksi setidaknya sekali? |
| Rata-rata keterlambatan | Berapa sampel dari awal kejadian hingga deteksi pertama untuk kejadian yang terdeteksi? |
| ROC AUC dan presisi rata-rata | Seberapa baik model mengurutkan sampel berdasarkan kebalikan tanda margin keputusan? |

Jika pembagi nol, hasil berupa `null` di JSON atau `n/a` di ringkasan. Simpangan baku populasi dihitung dari percobaan yang valid. Laporan mencantumkan jumlah percobaan tersebut dan hingga lima kesalahan dengan nilai mutlak margin terbesar. Kejadian yang melintasi batas pengujian dihitung mulai dari sampel uji pertamanya.

## Batas interpretasi

Beberapa sensor sengaja digeser bersamaan sehingga gangguannya mudah terdeteksi. Skor sempurna pada data sintetis belum membuktikan kinerja di lapangan. Hasil ini tidak dapat memastikan kerusakan sensor, paparan polusi, atau kepatuhan terhadap standar lingkungan.
