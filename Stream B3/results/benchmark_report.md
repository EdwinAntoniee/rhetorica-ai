# Hasil Benchmark Head-to-Head Stream B3 (`large-v3-turbo`)

- **Jumlah klip uji:** 1
- **Konfigurasi streaming Role 1:** `WINDOW_SEC = 3.0s`, `OVERLAP_SEC = 0.5s`, `HOP = 2.5s`, `beam_size = 1`

| Engine | Hardware | Full WER | Stream WER | Filler F1 (Hits) | Full Latency / RTF | Stream Mean / p95 | Target <800ms |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `large-v3-turbo` | cuda/int8_float16 (beam=1) | **20.0%** | 30.0% | 50.0% (1/2 (pred 2)) | 960.4 ms / 0.0522 | **247.5 ms** / 313.8 ms | **PASS** |
| `whisper-small` | cuda/int8_float16 (beam=1) | **23.33%** | 43.33% | 50.0% (1/2 (pred 2)) | 602.2 ms / 0.0327 | **134.0 ms** / 174.8 ms | **PASS** |
| `sherpa-onnx` | cpu/onnx-int8 | **16.67%** | 33.33% | 66.67% (1/2 (pred 1)) | 729.0 ms / 0.0396 | **130.2 ms** / 177.7 ms | **PASS** |

## Perbandingan Transkrip Sampel

- **Ground Truth:** Perkenalkan, nama saya Yosuke. Saya terbiasa membangun sistem backend dan pengolahan sinyal audio. Ehm, jadi kemarin saya mengerjakan proyek speech recognition. Lalu mengekstrak fitur suara dan jeda secara real-time.
- **`large-v3-turbo` (Full):** Perkenalkan nama saya Yosuke. Saya terbiasa membangun sistem backend dan pengualangan sinyal audio. Hmm, jadi kemarin saya mengejarkan proyek Space Recognition, lalu mengekstrak fitur suara dan jeda secara real time. selamat menikmati
- **`large-v3-turbo` (Stream 3.0s):** Perkenalkan Dan nama saya Yosuke. Saya terbiasa Biasa membangun sistem backend dan pengualangan sinyal Tio. Umm, Jadi, kemarin saya mengajakan proyek Space Lalu, mengekstrak Itu suara dan jeda secara real time.
- **`whisper-small` (Full):** Perkenalkan nama saya Yosuke. Saya terbiasa membangun sistem backend dan mengawalan sinyal audio. Eee, jadi kemaren saya mengajakan proyek speed seek coordination. Lalu mengekstrak fitur suara dan jeda secara real time.
- **`whisper-small` (Stream 3.0s):** Perkenalkan Dan nama saya Yosuke. Saya terpiasa. Biasa membangun sistem backend dan mengualan senyala Audio. Umm, Jadi, keman saya mengajakan proyek space coordination. Koordinasi. Lalu mengextrak Itu suara dan jeda secara real time.
- **`sherpa-onnx` (Full):** perkenalkan nama saya yosuke saya terbiasa membangun sistem bagian dan pengolahan sinyal audio jadi kemarin saya mengerjakan proyek speed secolation lalu mengekstrak fitur suara dan cedera secara real time
- **`sherpa-onnx` (Stream 3.0s):** perkenalkan a nama saya yusuke saya jasa membangun sistem bagian dan pengolahan sinyal audio njati kemarin saya mengerjakan proyek speed nation lalu mengekstrak itu suara dan cegah secara real time
