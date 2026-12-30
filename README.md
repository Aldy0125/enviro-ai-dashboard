# Enviro AI Dashboard — Pemantauan lingkungan dan deteksi anomali

Dasbor ini membantu saya memeriksa perubahan kondisi lingkungan dari waktu ke waktu. Misalnya, saat kadar PM2.5 meningkat, saya bisa membandingkan grafiknya dengan waktu ketika model menandai anomali.

Data sensor dibuat melalui simulasi. Layanan informasi gempa memakai data BMKG dan berjalan terpisah dari simulasi.

## Dari sensor ke grafik

Program membuat data, membersihkannya, lalu menggunakan Isolation Forest untuk menandai pola yang tidak biasa. Flask menyediakan hasil melalui API dan Chart.js menampilkannya di peramban.

| Kolom | Arti |
|---|---|
| `timestamp`, `date`, `hour` | Waktu pencatatan serta tanggal dan jam turunannya |
| `temperature`, `humidity` | Suhu dalam °C dan kelembapan relatif dalam persen |
| `pm25`, `co2` | Konsentrasi PM2.5 dan CO₂ |
| `light`, `noise` | Intensitas cahaya dan kebisingan dalam dB untuk kolom `noise` |
| `status`, `air_quality` | Status saat simulasi dan kategori berdasarkan PM2.5 |
| `environment_condition` | Kondisi berdasarkan aturan, yaitu `Normal`, `Warning`, atau `Unsafe` |
| `anomaly_score`, `anomaly_label` | Prediksi model, yaitu `1` untuk `Normal` atau `-1` untuk `Anomaly` |

Pada percobaan awal, sekitar 950 dari 1.000 catatan tergolong normal dan 50 ditandai sebagai anomali. Hasil dapat berubah jika data atau parameter pelatihan berubah.

### Mengapa dua label bisa berbeda?

Kolom `environment_condition` membandingkan nilai sensor dengan ambang yang ditentukan program. Kolom `anomaly_label` menunjukkan apakah kombinasi enam pembacaan tampak tidak biasa bagi model. Sebagai contoh, perubahan cahaya dapat memengaruhi prediksi model walaupun cahaya tidak dipakai dalam aturan kondisi lingkungan.

## Berkas utama proyek

```text
enviro-ai-dashboard/
├── ai_model/
│   ├── evaluate.py
│   ├── sensitivity.py
│   ├── opposing.py
│   ├── train_anomaly_model.py
│   ├── anomaly_result.csv
│   └── isolation_forest_model.pkl
├── backend/
│   ├── analytics.py
│   └── app.py
├── dataset/
│   ├── generate_dataset.py
│   ├── preprocess_data.py
│   ├── raw_data.csv
│   └── clean_data.csv
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── script.js
├── tests/
│   ├── test_flask_api.py
│   ├── test_data_pipeline.py
│   ├── test_anomaly_model.py
│   └── test_bmkg_api.py
├── main.py
├── requirements.txt
└── README.md
```

## Pemasangan

Gunakan Python 3.10 atau lebih baru. Buat lingkungan virtual dari folder utama.

```sh
python -m venv .venv
```

Aktifkan di Windows PowerShell dengan perintah berikut.

```powershell
.venv\Scripts\Activate.ps1
```

Untuk Linux atau macOS, gunakan perintah ini.

```sh
source .venv/bin/activate
```

Pasang pustaka yang diperlukan.

```sh
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Tahapan pengolahan

### 1. Buat data sensor

```sh
python dataset/generate_dataset.py
```

Contoh dengan pengaturan tambahan

```sh
python dataset/generate_dataset.py --rows 1000 --seed 42
```

Hasil disimpan di `dataset/raw_data.csv`. Pengacakan lokal menjaga keadaan acak global NumPy tetap sama.

### 2. Bersihkan data

```sh
python dataset/preprocess_data.py
```

Program memeriksa kolom dan waktu pencatatan, mengubah nilai ke angka, mengisi data kosong dengan rata-rata kolom, menghapus duplikat, lalu menyimpan hasil dan kategori turunan di `dataset/clean_data.csv`.

### 3. Latih model

```sh
python ai_model/train_anomaly_model.py
```

Contoh pengaturan pelatihan

```sh
python ai_model/train_anomaly_model.py --contamination 0.05 --seed 42 --estimators 100
```

Model membaca enam variabel sensor. Nilai bawaan menggunakan 100 pohon, perkiraan pencilan 5%, dan nilai awal pengacakan 42. Hasilnya tersimpan di `ai_model/anomaly_result.csv` dan `ai_model/isolation_forest_model.pkl`.

### 4. Jalankan API Flask

```sh
python backend/app.py
```

Alamat bawaan adalah http://127.0.0.1:5000.

| Rute | Isi respons |
|---|---|
| `/` | Status dan daftar rute |
| `/api/data/raw` | Data mentah |
| `/api/data/clean` | Data bersih |
| `/api/summary` | Ringkasan statistik |
| `/api/daily` | Jumlah sampel, persentase anomali, dan puncak PM2.5 per hari |
| `/api/anomaly` | Hanya catatan anomali |
| `/api/visualization` | Data untuk grafik |

Empat rute terakhir menerima tanggal awal dan akhir inklusif (`YYYY-MM-DD`), label, kondisi, dan batas 1–10.000 catatan. Penyaringan dilakukan sebelum pemilihan sampel terbaru. Tanpa batas, seluruh hasil yang sesuai dikembalikan. Rute anomali selalu menggunakan label `Anomaly`.

    curl "http://127.0.0.1:5000/api/daily?start=2026-01-01&end=2026-01-03"
    curl "http://127.0.0.1:5000/api/visualization?label=Anomaly&condition=Unsafe&limit=5"

Rentang kosong menghasilkan daftar kosong atau ringkasan dengan jumlah nol dan statistik `null`. Filter tidak dikenal, berulang, atau salah format menghasilkan HTTP 400. Data yang hilang atau tidak valid menghasilkan HTTP 503 dengan kode `dataset_unavailable`. Kolom kategori wajib memiliki nilai yang dikenal: `status` dan `air_quality` hanya menerima `Good`, `Moderate`, atau `Poor`; `environment_condition` menerima `Normal`, `Warning`, atau `Unsafe`; `anomaly_label` menerima `Normal` atau `Anomaly`. Nilai kosong atau kategori lain ditolak agar ringkasan dan filter tidak mengabaikan data secara diam-diam. API menyajikan waktu sensor dalam format tetap `YYYY-MM-DD HH:MM:SS`, termasuk jika CSV memuat angka bulan, tanggal, atau jam tanpa nol awal yang masih valid. Normalisasi hanya dilakukan di memori; berkas sumber tidak diubah.

CORS mengizinkan `http://127.0.0.1:5500` dan `http://localhost:5500`. Untuk mengubah daftar, isi `ENVIRO_CORS_ORIGINS` dengan alamat yang dipisahkan koma. Gunakan `FLASK_DEBUG=1` hanya saat pengembangan lokal.

### 5. Jalankan informasi gempa jika diperlukan

Buka terminal lain untuk FastAPI.

```sh
python main.py
```

Di http://127.0.0.1:8000, rute `/` memeriksa layanan dan `/api/v1/gempa-realtime` mengubah buletin XML terbaru BMKG menjadi JSON. Jika waktu tunggu habis, API mengembalikan HTTP 504. Jika data tidak tersedia atau tidak valid, API mengembalikan HTTP 502.

## Membaca dasbor

Biarkan Flask berjalan. Buka `frontend/index.html` melalui Live Server di VS Code.

```text
http://127.0.0.1:5500/frontend/index.html
```

Untuk mengubah alamat API, tetapkan `window.ENVIRO_API_BASE_URL` sebelum `frontend/script.js` dimuat.

Kartu atas merangkum seluruh data. Pilih tanggal, label, dan kondisi untuk menyaring grafik, statistik pilihan, dan tabel. Tombol `Reset` mengembalikan 50 pembacaan terbaru. Tabel memuat 20 baris per halaman dari yang terbaru. Unduhan CSV memuat seluruh pilihan dari yang terlama.

Di `Selection trends`, rata-rata enam sampel menghasilkan 45 titik dari 50 pembacaan berurutan. Setiap jeda memulai perhitungan baru. Jika titik tidak muncul, pilih `Observed readings` untuk melihat data asli. Nilai minimum, median, persentil ke-95, maksimum, dan tabel harian selalu memakai pembacaan asli. Perhatikan perubahan skala vertikal dan waktu saat membandingkan grafik.

Jika Chart.js gagal dimuat, grafik SVG, filter, tabel, navigasi halaman, dan unduhan CSV tetap tersedia selama Flask dapat dijangkau. Gunakan `Refresh data` untuk mencoba kembali.

## Mencoba data sensor kampus

Buat folder uji terpisah sesuai [panduan impor](dataset/README.md).

    python -m dataset.telemetry tests/fixtures/campus.jsonl --expected 8 --output imports/example

Di PowerShell, jalankan perintah berikut.

    $env:ENVIRO_DATA_DIR = "imports/example"
    python backend/app.py

Setelah menghentikan Flask, jalankan `Remove-Item Env:ENVIRO_DATA_DIR` untuk kembali ke data biasa. Di Linux atau WSL, gunakan pengaturan untuk satu perintah.

    ENVIRO_DATA_DIR=imports/example python backend/app.py

Periksa penanda UTC dan tujuh pembacaan di dasbor. Untuk menguji data yang terpisah dari data latih, ikuti [panduan evaluasi](ai_model/README.md).

    python -m ai_model.evaluate --paired --strength 0.25 --seeds 7 42 123

## Laporan dan pengujian

Dua perintah ini dapat dijalankan tanpa Flask. Filter juga bisa menimbulkan jeda pada grafik. Lihat [panduan analisis](backend/ANALYTICS.md).

    python -m scripts.sensor_report --channels temperature humidity --format markdown
    python -m scripts.sensor_report --format daily --start 2026-01-01 --end 2026-01-02

Jalankan pemeriksaan otomatis dari folder utama.

```sh
python -m compileall -q backend dataset ai_model tests main.py
python -m unittest discover -s tests -v
node --check frontend/script.js
node --test tests/readings.test.js
```

Pengujian mencakup Flask, CORS, data, model, konsistensi CSV, dan respons XML BMKG yang disimulasikan. Dengan Chrome dan Playwright untuk Python, jalankan `python scripts/browser_smoke.py` untuk memeriksa tampilan komputer dan ponsel saat sumber grafik tidak tersedia. GitHub Actions menjalankan pemeriksaan pada perubahan di `main` dan permintaan penggabungan.

## Seberapa peka model terhadap perubahan sensor?

Jalankan `python -m ai_model.sensitivity --seed 42` untuk satu percobaan. Gunakan `python -m ai_model.sensitivity --reference 2` untuk menghasilkan ulang `ai_model/benchmarks/2_channels.csv`. Pilih 1 atau 3 untuk tabel lainnya. Versi acuan menggunakan Python 3.13.13, NumPy 2.4.2, pandas 3.0.1, dan scikit-learn 1.8.0. Versi pustaka dapat memengaruhi margin.

Setiap percobaan melatih model pada 750 pembacaan pertama. Sisa pembacaan tanpa gangguan buatan menjadi pembanding. Ada 144 skenario untuk masing-masing dari lima nilai awal pengacakan. Satu atau dua sensor digeser setengah atau sepenuhnya ke arah batas atas atau bawah simulasi. Tiga sensor diuji dengan pergeseran penuh ke bawah serta setengah dan penuh ke atas.

| Sensor yang mencapai batas atas | Ditandai dari total | Persentase |
|---|---:|---:|
| Satu | 1.421 dari 7.092 | 20,0% |
| Dua | 16.503 dari 17.730 | 93,1% |
| Tiga | 23.640 dari 23.640 | 100% |

`baseline` dan `flagged` menghitung margin negatif sebelum dan sesudah perubahan. `new_flags` dan `cleared` menunjukkan perpindahan label. Perubahan rata-rata margin dihitung dari nilai sesudah dikurangi nilai awal.

### Sensor bergerak berlawanan

Jalankan `python -m ai_model.opposing` untuk 510 hasil berpasangan. Pada `temperature+50 humidity-50`, suhu bergerak setengah jarak menuju batas atas dan kelembapan setengah jarak menuju batas bawah. Setiap pasangan diuji dalam kedua arah.

| Berkas di `ai_model/benchmarks` | Ditandai | Diuji |
|---|---:|---:|
| single_25.csv | 59 | 14.184 |
| pair_25.csv | 351 | 35.460 |
| pair_50.csv | 3.415 | 35.460 |
| pair_100.csv | 23.343 | 35.460 |

Model sering melewatkan perubahan ekstrem pada satu sensor. Angka di atas menggabungkan pengujian berulang atas sampel yang sama. Batas simulasi tidak menentukan kondisi aman dan hasil ini belum mengukur akurasi lapangan. Percobaan memakai model baru tanpa mengganti model tersimpan.

[Repositori Enviro AI Dashboard](https://github.com/Aldy0125/enviro-ai-dashboard)
