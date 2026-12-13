# Eksperimen Ablasi Sliding Window (`WINDOW_SEC` & `OVERLAP_SEC`)

- **Jumlah klip uji:** 1
- **Engine diuji:** `large-v3-turbo`, `whisper-small`, `sherpa-onnx`

| Engine | Konfigurasi | Hop | Jml Jendela | **Stream WER** | Filler F1 | Mean / p95 Latency | Load/Hop | Target <800ms |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `large-v3-turbo` | W3.0 / O0.5 (Default Role 1) | 2.5s | 8 | **30.0%** | 50.0% (1/2 (pred 2)) | **232.0 ms** / 312.5 ms | 0.093 | **PASS** |
| `large-v3-turbo` | W4.0 / O0.75 | 3.25s | 6 | **70.0%** | 40.0% (1/2 (pred 3)) | **269.8 ms** / 314.6 ms | 0.083 | **PASS** |
| `large-v3-turbo` | W4.5 / O0.8 | 3.7s | 5 | **33.33%** | 66.67% (1/2 (pred 1)) | **304.5 ms** / 330.2 ms | 0.082 | **PASS** |
| `large-v3-turbo` | W5.0 / O1.0 | 4.0s | 5 | **16.67%** | 50.0% (1/2 (pred 2)) | **264.9 ms** / 284.8 ms | 0.066 | **PASS** |
| `large-v3-turbo` | W6.0 / O1.0 | 5.0s | 4 | **46.67%** | 50.0% (1/2 (pred 2)) | **340.8 ms** / 533.9 ms | 0.068 | **PASS** |
| `whisper-small` | W3.0 / O0.5 (Default Role 1) | 2.5s | 8 | **43.33%** | 50.0% (1/2 (pred 2)) | **160.5 ms** / 232.7 ms | 0.064 | **PASS** |
| `whisper-small` | W4.0 / O0.75 | 3.25s | 6 | **43.33%** | 40.0% (1/2 (pred 3)) | **182.8 ms** / 235.4 ms | 0.056 | **PASS** |
| `whisper-small` | W4.5 / O0.8 | 3.7s | 5 | **53.33%** | 40.0% (1/2 (pred 3)) | **215.8 ms** / 304.1 ms | 0.058 | **PASS** |
| `whisper-small` | W5.0 / O1.0 | 4.0s | 5 | **30.0%** | 50.0% (1/2 (pred 2)) | **188.6 ms** / 263.6 ms | 0.047 | **PASS** |
| `whisper-small` | W6.0 / O1.0 | 5.0s | 4 | **26.67%** | 50.0% (1/2 (pred 2)) | **223.9 ms** / 284.2 ms | 0.045 | **PASS** |
| `sherpa-onnx` | W3.0 / O0.5 (Default Role 1) | 2.5s | 8 | **33.33%** | 0.0% (0/2 (pred 0)) | **127.1 ms** / 160.1 ms | 0.051 | **PASS** |
| `sherpa-onnx` | W4.0 / O0.75 | 3.25s | 6 | **33.33%** | 66.67% (1/2 (pred 1)) | **161.0 ms** / 186.9 ms | 0.05 | **PASS** |
| `sherpa-onnx` | W4.5 / O0.8 | 3.7s | 5 | **36.67%** | 66.67% (1/2 (pred 1)) | **164.3 ms** / 186.1 ms | 0.044 | **PASS** |
| `sherpa-onnx` | W5.0 / O1.0 | 4.0s | 5 | **33.33%** | 0.0% (0/2 (pred 0)) | **191.0 ms** / 231.7 ms | 0.048 | **PASS** |
| `sherpa-onnx` | W6.0 / O1.0 | 5.0s | 4 | **26.67%** | 0.0% (0/2 (pred 0)) | **290.2 ms** / 346.2 ms | 0.058 | **PASS** |

## Perbandingan Transkrip Streaming

- **Ground Truth:** Perkenalkan, nama saya Yosuke. Saya terbiasa membangun sistem backend dan pengolahan sinyal audio. Ehm, jadi kemarin saya mengerjakan proyek speech recognition. Lalu mengekstrak fitur suara dan jeda secara real-time.
- **`large-v3-turbo` (W3.0 / O0.5 (Default Role 1)):** Perkenalkan Dan nama saya Yosuke. Saya terbiasa Biasa membangun sistem backend dan pengualangan sinyal Tio. Umm, Jadi, kemarin saya mengajakan proyek Space Lalu, mengekstrak Itu suara dan jeda secara real time.
- **`large-v3-turbo` (W4.0 / O0.75):** Perkenalkan nama saya Saya terbiasa membangun sistem backend Dan membalang sinyal audio. Hmm, Hmm, jadi kemahin saya mengajakkan proyek Space Recognition. Lalu, mengekstrak fitur suara dan jeda secara Terakhir, saya akan menggunakan pengalaman untuk menggunakannya untuk menggantikan pengalatan. Terakhiri, saya sudah menonton!
- **`large-v3-turbo` (W4.5 / O0.8):** Perkenalkan nama saya Yosuke. Saya terbiasa membangun sistem backend dan mengualangkan sinyal Jadi, kemahin saya Mengerjakan proyek Space Recognition. Lalu mengekstrak Setelah, kita bisa melihat video suara dan jeda secara real time.
- **`large-v3-turbo` (W5.0 / O1.0):** Perkenalkan nama saya Yosuke, Saya terbiasa membangun sistem backend dan mengualangkan sinyal audio. Hmm, jadi kemarin saya mengajakkan proyek Lalu, mengekstrak fitur suara dan jeda Secara real time.
- **`large-v3-turbo` (W6.0 / O1.0):** Perkenalkan nama saya Yosuke, saya terbiasa Biasa membangun sistem backend dan mengolahkan sinyal audio. Hmm, Jadi, kemahin saya mengejarkan proyek Space Recordingation. Lalu, mengekstrak Terima kasih.
- **`whisper-small` (W3.0 / O0.5 (Default Role 1)):** Perkenalkan Dan nama saya Yosuke. Saya terpiasa. Biasa membangun sistem backend dan mengualan senyala Audio. Umm, Jadi, keman saya mengajakan proyek space coordination. Koordinasi. Lalu mengextrak Itu suara dan jeda secara real time.
- **`whisper-small` (W4.0 / O0.75):** Perkenalkan namasa Ya, suke, saya terpiasa menggunakan sistem backend Dan mengawalan senyala audio. Umm, Jadi, kemarin saya mengajakan proyek Special Collision. Lalu, mengekstrak fitur suara dan jeda secara Terus waktu.
- **`whisper-small` (W4.5 / O0.8):** Perkenalkan namasa Yosuke Saya terbiasa membangun sistem backend dan mengawalan sinyal Yang audio. Eee, jadi keman saya Dan menerjakan proyek spesie co -lection. Lalu mengekstrak Terus kita akan membuat video suara dan jeda secara real time.
- **`whisper-small` (W5.0 / O1.0):** Perkenalkan nama saya Yosuke, Saya terbiasa membangun sistem backend dan mengualan sinyal audio. Jadi, keman saya mengajakan proyek Spitsy Collision. Lalu mengekstrak fitur suara dan jeda Terus ceritakan tim.
- **`whisper-small` (W6.0 / O1.0):** Perkenalkan nama saya Yosuke. Saya terbiasa Biasa membangun sistem backend dan mengawalan sinyal audio. Eee, Jadi keman saya mengajakan proyek space collision. Lalu mengekstrak fitur Itu suara dan jeda secara real time.
- **`sherpa-onnx` (W3.0 / O0.5 (Default Role 1)):** perkenalkan a nama saya yusuke saya jasa membangun sistem bagian dan pengolahan sinyal audio njati kemarin saya mengerjakan proyek speed nation lalu mengekstrak itu suara dan cegah secara real time
- **`sherpa-onnx` (W4.0 / O0.75):** perkenalkan nama saya yusuke saya terbiasa membangun sistem bagian antar bengalan sinyal audio om jadi kemarin saya mengerjakan proyek speed seconnition lalu mengekstrak fitur suara dan cerdas trail time
- **`sherpa-onnx` (W4.5 / O0.8):** perkenalkan nama saya yosuke e saya terbiasa membangun sistem bagian dan pengolahan alatyo jadi kemarin saya asalkan proyek speed syc collition lalu mengekstrak ak fitur suara dan cedera secara real time
- **`sherpa-onnx` (W5.0 / O1.0):** perkenalkan nama saya yosuke saya terbiasa membangun sistem bagian dan pengolahan sinyal audio menjadi kemarin saya mengerjakan proyek speed schol nation lalu mengekstrak fitur suara dan astra realtime
- **`sherpa-onnx` (W6.0 / O1.0):** perkenalkan nama saya yosuke saya jasa membangun sistem bagian dan pengolahan sinyal audio njati kemarin saya mengerjakan proyek speed psikolition lalu mengekstrak itu suara dan cegah secara real time
