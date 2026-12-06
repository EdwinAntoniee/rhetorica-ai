"""
Owner Role: Role 3 (Stream A & Aggregator)
Purpose: Unit test untuk memverifikasi regex pemangkas huruf kembar, deteksi non-lexical & context-aware lexical filler, perhitungan Rolling WPM, dan pause classifier pada aggregator.py.

Input / Output Contract:
Input: Mock data transkrip verbatim + timestamps dan mock metrik Stream A.
Output: Assertion pytest untuk memastikan tidak ada regresi logika deteksi filler & WPM.

TODO Checklist:
- [ ] Uji regex pemangkas huruf kembar pada berbagai variasi ejaan disfluensi bahasa Indonesia.
- [ ] Uji kasus positif & negatif context-aware lexical filler (misal 'kayak gitu' vs 'seperti kayak').
- [ ] Uji threshold Rolling WPM (> 165 memicu warning badge).
- [ ] Uji klasifikasi jeda pendek vs jeda gugup.
"""
