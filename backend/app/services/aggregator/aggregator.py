"""
Owner Role: Role 3 (Stream A & Aggregator)
Purpose: Menggabungkan sinyal akustik Stream A dan transkrip Stream B untuk menghitung Rolling WPM (>165 warning), klasifikasi jeda (pause classifier), deteksi context-aware filler (berbasis data/fillers_id.json), serta regex pemangkas huruf kembar.

Input / Output Contract:
Input: Output metrik Stream A (VAD, silence_duration, pitch F0) dan output BaseASREngine Stream B (text, words+timestamp).
Output: Payload teragregasi sesuai skema ws_payload.py (rolling_wpm, wpm_warning, pause_label, detected_fillers, normalized_text, rhetoric_score).

TODO Checklist:
- [ ] Implementasikan regex pemangkas huruf kembar (misal: 'eeemmm' -> 'em', 'aaannnuu' -> 'anu') sebelum pencocokan kamus.
- [ ] Muat kamus non_lexical & lexical fillers dari data/fillers_id.json.
- [ ] Implementasikan aturan context-aware untuk lexical fillers ambigu (misal: 'kayak', 'gitu', 'sih') agar tidak false positive pada kalimat bermakna.
- [ ] Implementasikan perhitungan Rolling WPM (jendela waktu berjalan) dengan threshold warning > 165 WPM.
- [ ] Implementasikan Pause Classifier (natural breath pause vs nervous hesitation pause) dan kalkulator skor retorika 0-100.
"""
