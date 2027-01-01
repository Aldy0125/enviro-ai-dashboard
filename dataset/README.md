# Data lingkungan sintetis

Folder ini menyimpan data simulasi sebelum dan sesudah dibersihkan. Semua perintah dijalankan dari folder utama repositori.

## Membuat data

```sh
python dataset/generate_dataset.py
```

Contoh pengaturan tambahan

```sh
python dataset/generate_dataset.py --rows 1000 --seed 42
```

Secara bawaan, `generate_dataset.py` menghasilkan 1.000 baris di `raw_data.csv`. Pengacakan lokal menjaga agar percobaan dapat diulang tanpa mengubah keadaan acak global NumPy. Hasil disimpan di sebelah skrip.

## Membersihkan data

```sh
python dataset/preprocess_data.py
```

Skrip `preprocess_data.py` memeriksa kolom wajib dan waktu pencatatan, mengubah pembacaan ke angka, mengisi nilai kosong dengan rata-rata kolom, lalu menghapus duplikat. Hasil di `clean_data.csv` mencakup tanggal, jam, kategori udara, dan kondisi lingkungan. Pembacaan dibulatkan menjadi dua angka desimal sebelum kategori udara dan kondisi lingkungan dihitung, sehingga label konsisten dengan angka yang tersimpan. Kolom status asli tetap dipertahankan.

### Aturan pengelompokan dalam simulasi

- Kualitas udara berdasarkan PM2.5 bernilai `Good` hingga 35, `Moderate` di atas 35 sampai 75, dan `Poor` di atas 75.
- Kondisi `Unsafe` berlaku jika PM2.5 melebihi 100, CO₂ melebihi 1.000, suhu melebihi 38, atau kebisingan melebihi 80.
- Jika hanya ambang peringatan yang terlewati, kondisinya `Warning`. Jika tidak ada ambang terlewati, kondisinya `Normal`.

Aturan ini digunakan untuk demonstrasi dengan gangguan buatan. Penilaian kondisi lingkungan sebenarnya memerlukan pengukuran lapangan yang terkalibrasi.

## Memeriksa berkas

```sh
python scripts/validate_datasets.py
```

Pemeriksaan mencakup susunan kolom, angka, waktu, tanggal dan jam turunan, kategori, jumlah baris, serta kesesuaian prediksi dan label Isolation Forest. CSV tidak diubah.

## Mengimpor data simulasi kampus

[Simulator kampus](https://github.com/Aldy0125/enterprise-network-automation-monitoring/tree/main/netauto/iot) menghasilkan JSON Lines versi 1 dengan penyandian UTF-8. Contoh `lab-east` berisi sembilan pesan, dua di antaranya duplikat. Satu nomor urut hilang. Pengimpor mengurutkan tujuh sampel unik dan mempertahankan jeda waktunya.

    python -m dataset.telemetry tests/fixtures/campus.jsonl --inspect --expected 8
    python -m dataset.telemetry tests/fixtures/campus.jsonl --output imports/example --expected 8 --max-loss 12.5

Setiap baris memuat `version`, `device`, `sequence`, `timestamp`, `temperature`, `humidity`, `pm25`, `co2`, `light`, dan `noise`. Waktu menggunakan UTC hingga detik dan diakhiri `Z`. Nomor berurutan berjarak sepuluh menit.

Pilih satu perangkat dengan `--device lab-east` jika berkas memuat banyak perangkat. Tanpa `--expected`, jumlah yang diharapkan mengikuti nomor tertinggi yang diterima. Masukkan jumlah aslinya untuk mendeteksi kehilangan di akhir. Batas kehilangan berlaku saat pelatihan. Opsi `--inspect` hanya melaporkan pengiriman.

Batas masukan adalah 32 MiB, 65.536 pesan, 4.096 bita per baris, dan 32 perangkat. Pesan identik dihitung sebagai duplikat. Isi berbeda untuk perangkat dan nomor yang sama ditolak.

## Hasil impor

Gunakan folder baru setiap kali mengimpor. Program memeriksa `raw_data.csv`, `clean_data.csv`, dan `anomaly_result.csv` sebelum menyimpannya bersama `delivery.json` yang merangkum sensor, pengiriman, waktu UTC, dan jumlah anomali. Git mengabaikan folder `imports`.

Model dilatih dan dijalankan pada data impor yang sama. Tujuh baris contoh hanya menguji perpindahan data. Gunakan [panduan evaluasi](../ai_model/README.md) untuk mengukur kemampuan model pada data terpisah.

Untuk mencoba simulasi dua hari, buat `lab-east.jsonl` sesuai panduan di repositori jaringan dan sesuaikan lokasinya.

    python -m dataset.telemetry lab-east.jsonl --device lab-east --expected 288 --max-loss 0 --output imports/east

Hasil yang diharapkan adalah 288 sampel unik tanpa kehilangan atau duplikat. Bandingkan peningkatan PM2.5 pada sampel 200–205 dengan tanda anomali dari model.
