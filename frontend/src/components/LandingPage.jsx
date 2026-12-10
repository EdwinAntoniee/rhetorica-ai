import React, { useState } from 'react';
import {
  Activity,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Captions,
  CheckCircle2,
  EyeOff,
  FileText,
  Gauge,
  Mic,
  PauseCircle,
  Plus,
  Sparkles,
  X,
} from 'lucide-react';
import { BrandMark, Button } from '@/components/ui/primitives';
import { cn } from '@/lib/utils';

const FAQ_ITEMS = [
  {
    q: 'Apakah saya harus membuat akun atau login terlebih dahulu?',
    a: 'Tidak perlu. Rhetorica AI berjalan langsung tanpa halaman registrasi atau login agar Anda bisa langsung memulai simulasi wawancara kapan saja.',
    defaultOpen: true,
  },
  {
    q: 'Apakah saya bisa memasukkan daftar pertanyaan wawancara sendiri?',
    a: 'Ya. Selain 40 bank soal bawaan (20 HR Behavioral & 20 Tech Interview), Anda dapat mengetik atau mengunggah daftar pertanyaan sendiri berformat .txt atau .json di halaman pemilihan soal.',
  },
  {
    q: 'Bagaimana sistem membedakan jeda bernapas dan jeda ragu?',
    a: 'Model analisis audio (Silero VAD) mengukur durasi hening antar frasa. Jeda singkat terukur di batas kalimat dihitung sebagai jeda retoris alami, sedangkan hening panjang (> 0,6 detik) di tengah frasa atau dekat kata pengisi ditandai sebagai jeda ragu.',
  },
  {
    q: 'Apakah rekaman suara saya disimpan secara permanen?',
    a: 'Tidak. Seluruh inferensi berjalan 100% lokal di server perangkat Anda untuk menghasilkan transkrip verbatim dan skor retorika, lalu rapor dapat langsung Anda unduh dalam format PDF atau JSON.',
  },
];

export default function LandingPage({ onStartSetup, onOpenLastReport, hasSavedReport }) {
  const [slide, setSlide] = useState(0);
  const totalSlides = 3;

  const goToSlide = (next) => {
    setSlide((next + totalSlides) % totalSlides);
  };

  return (
    <div className="relative z-10 min-h-[100dvh] text-on-background font-body">
      {/* Floating Minimalist Pill Navbar */}
      <header className="fixed top-4 inset-x-0 z-50 px-4 md:px-6 pointer-events-none">
        <nav
          aria-label="Navigasi Utama"
          className="pointer-events-auto max-w-5xl mx-auto rounded-full bg-surface/95 border border-primary/25 backdrop-blur-md px-4 md:px-6 py-2.5 flex items-center justify-between gap-4"
        >
          <a
            href="#hero"
            className="focus-visible:outline-2 focus-visible:outline-primary rounded-full pr-2"
          >
            <BrandMark />
          </a>

          <div className="hidden md:flex items-center gap-6">
            <a
              href="#pratinjau"
              className="font-label text-[14px] font-bold text-primary/80 hover:text-primary transition-colors duration-150"
            >
              Pratinjau
            </a>
            <a
              href="#cara-kerja"
              className="font-label text-[14px] font-bold text-primary/80 hover:text-primary transition-colors duration-150"
            >
              Cara Kerja
            </a>
            <a
              href="#keunggulan"
              className="font-label text-[14px] font-bold text-primary/80 hover:text-primary transition-colors duration-150"
            >
              Keunggulan
            </a>
            <a
              href="#faq"
              className="font-label text-[14px] font-bold text-primary/80 hover:text-primary transition-colors duration-150"
            >
              FAQ
            </a>
          </div>

          <div className="flex items-center gap-2">
            {hasSavedReport && (
              <Button variant="subtle" size="sm" onClick={onOpenLastReport} className="hidden sm:inline-flex">
                <FileText className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Rapor</span>
              </Button>
            )}
            <Button variant="primary" size="sm" onClick={onStartSetup} className="px-4 py-2 text-[13px]">
              Mulai Latihan
            </Button>
          </div>
        </nav>
      </header>

      <main>
        {/* Section 1: True 100dvh Full-Screen Hero (No Leak of Section 2) */}
        <section
          id="hero"
          className="relative min-h-[100dvh] w-full flex flex-col items-center justify-between px-6 pt-28 pb-10"
        >
          <div aria-hidden="true" className="h-2" />

          <div className="max-w-4xl mx-auto text-center flex flex-col items-center gap-6">
            <h1 className="font-display text-[32px] leading-[42px] sm:text-[42px] sm:leading-[52px] md:text-[52px] md:leading-[62px] font-bold tracking-[-0.75px] md:tracking-[-1px] text-primary text-balance">
              Kuasai Cara Bicaramu Sebelum Ruang Wawancara.
            </h1>

            <p className="font-body text-[15px] leading-[25px] md:text-[17px] md:leading-[28px] text-primary max-w-2xl text-pretty">
              Latih simulasi wawancara HR &amp; Tech berbahasa Indonesia tanpa login. Dapatkan
              transkrip verbatim, sorotan kata pengisi, dan analisis tempo secara langsung.
            </p>

            <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
              <Button variant="primary" size="lg" onClick={onStartSetup}>
                <Mic className="w-[18px] h-[18px]" aria-hidden="true" />
                <span>Mulai Simulasi Sekarang</span>
              </Button>
              {hasSavedReport && (
                <Button variant="surface" size="lg" onClick={onOpenLastReport}>
                  <FileText className="w-[18px] h-[18px]" aria-hidden="true" />
                  <span>Buka Rapor Terakhir</span>
                </Button>
              )}
            </div>
          </div>

          <a
            href="#pratinjau"
            className="inline-flex items-center gap-2 rounded-full bg-surface/90 border border-primary/25 px-4 py-2 font-label text-[12px] font-bold text-primary hover:bg-surface transition-colors duration-150"
          >
            <ArrowDown className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Lihat Pratinjau Analisis</span>
          </a>
        </section>

        <div className="max-w-7xl mx-auto px-6">
          <hr className="border-t-2 border-warm-cream/70" />
        </div>

        {/* Section 2: Pratinjau Analisis Vokal Real-Time */}
        <section id="pratinjau" className="py-20 px-6 max-w-7xl mx-auto">
          <div className="max-w-2xl flex flex-col gap-2 mb-12">
            <h2 className="font-display text-[26px] leading-[34px] md:text-[38px] md:leading-[48px] font-bold tracking-[-0.5px] text-primary text-balance">
              Pratinjau Analisis Vokal Real-Time
            </h2>
            <p className="font-body text-[15px] leading-[25px] md:text-[17px] md:leading-[28px] text-primary text-pretty">
              Empat indikator penyampaian yang dipantau otomatis detik demi detik saat Anda menjawab
              pertanyaan wawancara.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-stretch">
            {/* Card 1: Deteksi Filler Words */}
            <article className="h-full rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col justify-between gap-6">
              <header className="flex items-start justify-between gap-4">
                <div className="flex flex-col gap-1">
                  <h3 className="font-headline text-[19px] leading-[28px] font-bold text-on-surface">
                    Deteksi Filler Words
                  </h3>
                  <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                    Sorotan otomatis kata pengisi di transkrip verbatim
                  </p>
                </div>
                <Captions className="w-6 h-6 text-accent-crimson shrink-0" aria-hidden="true" />
              </header>

              <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex flex-col gap-3">
                <p className="font-body text-[15px] leading-[26px] text-primary">
                  “Di proyek akhir kemarin saya{' '}
                  <span className="inline-flex items-center rounded-[6px] bg-accent-crimson text-on-accent-crimson px-2 py-0.5 font-label text-[12px] font-bold mx-0.5">
                    ehm
                  </span>{' '}
                  memimpin tim backend dan{' '}
                  <span className="inline-flex items-center rounded-[6px] bg-accent-crimson text-on-accent-crimson px-2 py-0.5 font-label text-[12px] font-bold mx-0.5">
                    kayak
                  </span>{' '}
                  mengoptimalkan query.”
                </p>
                <div className="flex items-center justify-between pt-2 border-t border-primary/20">
                  <span className="font-label text-[12px] font-bold text-primary/80">
                    Terdeteksi: “ehm”, “kayak”
                  </span>
                  <span className="font-mono text-[14px] font-bold text-accent-crimson tabular-nums">
                    2 kata
                  </span>
                </div>
              </div>
            </article>

            {/* Card 2: Tempo Bicara (WPM) */}
            <article className="h-full rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col justify-between gap-6">
              <header className="flex items-start justify-between gap-4">
                <div className="flex flex-col gap-1">
                  <h3 className="font-headline text-[19px] leading-[28px] font-bold text-on-surface">
                    Tempo Bicara (WPM)
                  </h3>
                  <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                    Zona ideal wawancara: 130–160 kata per menit
                  </p>
                </div>
                <Gauge className="w-6 h-6 text-accent-emerald shrink-0" aria-hidden="true" />
              </header>

              <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex flex-col gap-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[24px] leading-[32px] font-bold text-primary tabular-nums">
                    144 WPM
                  </span>
                  <span className="font-label text-[12px] font-bold text-accent-emerald">
                    Ritme Ideal
                  </span>
                </div>
                <div className="w-full h-2.5 rounded-full bg-primary/20 overflow-hidden flex">
                  <div className="w-1/4 h-full bg-transparent" />
                  <div className="w-2/4 h-full bg-accent-emerald rounded-full" />
                  <div className="w-1/4 h-full bg-transparent" />
                </div>
                <div className="flex justify-between font-mono text-[12px] text-primary/80 tabular-nums">
                  <span>110 (Pelan)</span>
                  <span className="text-accent-emerald font-bold">130–160</span>
                  <span>&gt;165 (Cepat)</span>
                </div>
              </div>
            </article>

            {/* Card 3: Deteksi Jeda Ragu */}
            <article className="h-full rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col justify-between gap-6">
              <header className="flex items-start justify-between gap-4">
                <div className="flex flex-col gap-1">
                  <h3 className="font-headline text-[19px] leading-[28px] font-bold text-on-surface">
                    Deteksi Jeda Ragu
                  </h3>
                  <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                    Membedakan jeda napas alami dan jeda gugup
                  </p>
                </div>
                <PauseCircle className="w-6 h-6 text-accent-amber shrink-0" aria-hidden="true" />
              </header>

              <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex flex-col gap-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-body text-[13px] text-primary">“...arsitektur API”</span>
                  <span className="inline-flex items-center rounded-[6px] bg-accent-amber text-on-accent-amber px-2 py-0.5 font-mono text-[12px] font-bold tabular-nums">
                    [Jeda 1.1d]
                  </span>
                  <span className="font-body text-[13px] text-primary">“lalu kami migrasi...”</span>
                </div>
                <div className="flex items-center justify-between pt-2 border-t border-primary/20">
                  <span className="font-label text-[12px] font-bold text-primary/80">
                    Jeda Ragu (&gt; 0,6 detik)
                  </span>
                  <span className="font-mono text-[14px] font-bold text-accent-amber tabular-nums">
                    1 kejadian
                  </span>
                </div>
              </div>
            </article>

            {/* Card 4: Dinamika Intonasi */}
            <article className="h-full rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col justify-between gap-6">
              <header className="flex items-start justify-between gap-4">
                <div className="flex flex-col gap-1">
                  <h3 className="font-headline text-[19px] leading-[28px] font-bold text-on-surface">
                    Dinamika Intonasi
                  </h3>
                  <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                    Mengukur variasi nada (σ F0) agar jawaban tidak datar
                  </p>
                </div>
                <Activity className="w-6 h-6 text-accent-emerald shrink-0" aria-hidden="true" />
              </header>

              <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex flex-col gap-3">
                <svg viewBox="0 0 320 64" className="w-full h-14 overflow-visible" aria-hidden="true">
                  <path
                    d="M 4 42 Q 36 14, 68 36 T 132 24 T 196 44 T 260 18 T 316 34"
                    fill="none"
                    stroke="#0E4D42"
                    strokeWidth="3"
                    strokeLinecap="round"
                  />
                  <circle cx="132" cy="24" r="5" fill="#CFEAE0" stroke="#0E4D42" strokeWidth="2.5" />
                  <circle cx="260" cy="18" r="5" fill="#CFEAE0" stroke="#0E4D42" strokeWidth="2.5" />
                </svg>
                <div className="flex items-center justify-between pt-2 border-t border-primary/20">
                  <span className="font-label text-[12px] font-bold text-primary/80">
                    Variasi Nada (Pitch σ F0)
                  </span>
                  <span className="font-mono text-[14px] font-bold text-accent-emerald tabular-nums">
                    Dinamis
                  </span>
                </div>
              </div>
            </article>
          </div>
        </section>

        <div className="max-w-7xl mx-auto px-6">
          <hr className="border-t-2 border-warm-cream/70" />
        </div>

        {/* Section 3: How It Works (Interactive Slidable Carousel) */}
        <section id="cara-kerja" className="py-20 px-6 max-w-7xl mx-auto">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-6 mb-10">
            <div className="max-w-2xl flex flex-col gap-2">
              <h2 className="font-display text-[26px] leading-[34px] md:text-[38px] md:leading-[48px] font-bold tracking-[-0.5px] text-primary text-balance">
                Tiga Langkah Menuju Jawaban Tajam
              </h2>
              <p className="font-body text-[15px] leading-[25px] md:text-[17px] md:leading-[28px] text-primary text-pretty">
                Alur latihan dirancang ringkas agar Anda bisa langsung fokus berbicara tanpa
                konfigurasi rumit.
              </p>
            </div>

            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => goToSlide(slide - 1)}
                aria-label="Langkah sebelumnya"
                className="inline-flex items-center justify-center w-11 h-11 rounded-full bg-surface text-on-surface border border-primary/30 transition-colors duration-150 hover:bg-primary hover:text-on-primary cursor-pointer"
              >
                <ArrowLeft className="w-5 h-5" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={() => goToSlide(slide + 1)}
                aria-label="Langkah berikutnya"
                className="inline-flex items-center justify-center w-11 h-11 rounded-full bg-surface text-on-surface border border-primary/30 transition-colors duration-150 hover:bg-primary hover:text-on-primary cursor-pointer"
              >
                <ArrowRight className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>
          </div>

          <div className="overflow-hidden rounded-[28px] border border-primary/25 bg-surface">
            <div
              className="flex transition-transform duration-500 ease-out"
              style={{ transform: `translateX(-${slide * 100}%)` }}
            >
              {/* Slide 01 */}
              <article className="w-full shrink-0 p-6 md:p-12 grid grid-cols-1 md:grid-cols-12 gap-8 items-center">
                <div className="md:col-span-7 flex flex-col gap-4">
                  <span className="font-mono text-[32px] md:text-[48px] leading-none font-bold text-primary tabular-nums">
                    01
                  </span>
                  <h3 className="font-headline text-[22px] md:text-[26px] leading-[34px] font-bold text-primary">
                    Pilih Soal Sesuai Target Posisi
                  </h3>
                  <p className="font-body text-[15px] md:text-[17px] leading-[28px] text-on-surface max-w-prose">
                    Pilih bank pertanyaan <strong>HR Behavioral</strong>,{' '}
                    <strong>Tech Interview</strong>, atau unggah daftar soal Anda sendiri dalam satu
                    layar tanpa perlu membuat akun.
                  </p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <span className="rounded-full bg-background/25 border border-primary/25 px-3 py-1 font-label text-[12px] font-bold text-primary">
                      HR Behavioral
                    </span>
                    <span className="rounded-full bg-background/25 border border-primary/25 px-3 py-1 font-label text-[12px] font-bold text-primary">
                      Tech Interview
                    </span>
                    <span className="rounded-full bg-background/25 border border-primary/25 px-3 py-1 font-label text-[12px] font-bold text-primary">
                      Input Soal Sendiri
                    </span>
                  </div>
                </div>
                <div className="md:col-span-5 rounded-[20px] bg-background/25 border border-primary/25 p-6 flex flex-col gap-3">
                  <div className="flex items-center justify-between text-[12px] font-bold text-primary">
                    <span>Kategori Aktif</span>
                    <span className="font-mono tabular-nums">5 Soal</span>
                  </div>
                  <div className="rounded-[14px] bg-surface border border-primary/30 p-4">
                    <p className="font-headline text-[14px] font-bold text-primary">
                      Tech Interview — Backend &amp; Sistem
                    </p>
                    <p className="font-body text-[13px] text-on-surface/80 mt-1">
                      Uji mikrofon sekali klik — engine ASR lokal langsung siap otomatis.
                    </p>
                  </div>
                </div>
              </article>

              {/* Slide 02 */}
              <article className="w-full shrink-0 p-6 md:p-12 grid grid-cols-1 md:grid-cols-12 gap-8 items-center">
                <div className="md:col-span-7 flex flex-col gap-4">
                  <span className="font-mono text-[32px] md:text-[48px] leading-none font-bold text-primary tabular-nums">
                    02
                  </span>
                  <h3 className="font-headline text-[22px] md:text-[26px] leading-[34px] font-bold text-primary">
                    Record &amp; Live Coach
                  </h3>
                  <p className="font-body text-[15px] md:text-[17px] leading-[28px] text-on-surface max-w-prose">
                    Jawab pertanyaan di ruang rekam bersih bebas distraksi. Sistem menampilkan
                    transkrip verbatim secara langsung beserta penanda kata pengisi dan kecepatan
                    WPM.
                  </p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <span className="rounded-full bg-background/25 border border-primary/25 px-3 py-1 font-label text-[12px] font-bold text-primary">
                      Transkrip Verbatim
                    </span>
                    <span className="rounded-full bg-background/25 border border-primary/25 px-3 py-1 font-label text-[12px] font-bold text-primary">
                      Rolling WPM
                    </span>
                  </div>
                </div>
                <div className="md:col-span-5 rounded-[20px] bg-background/25 border border-primary/25 p-6 flex flex-col gap-3">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-2 font-label text-[12px] font-bold text-primary">
                      <span className="w-2.5 h-2.5 rounded-full bg-accent-crimson" />
                      Merekam Suara
                    </span>
                    <span className="font-mono text-[14px] font-bold text-primary tabular-nums">
                      00:42
                    </span>
                  </div>
                  <div className="rounded-[14px] bg-surface border border-primary/30 p-4 font-body text-[13px] leading-[20px] text-on-surface">
                    “...kami membagi layanan menjadi modul terpisah agar latensi tetap stabil.”
                  </div>
                </div>
              </article>

              {/* Slide 03 */}
              <article className="w-full shrink-0 p-6 md:p-12 grid grid-cols-1 md:grid-cols-12 gap-8 items-center">
                <div className="md:col-span-7 flex flex-col gap-4">
                  <span className="font-mono text-[32px] md:text-[48px] leading-none font-bold text-primary tabular-nums">
                    03
                  </span>
                  <h3 className="font-headline text-[22px] md:text-[26px] leading-[34px] font-bold text-primary">
                    Summary &amp; Evaluasi
                  </h3>
                  <p className="font-body text-[15px] md:text-[17px] leading-[28px] text-on-surface max-w-prose">
                    Tinjau skor retorika menyeluruh (0–100), distribusi kata pengisi, rasio jeda
                    napas vs jeda ragu, serta transkrip lengkap per pertanyaan di akhir sesi.
                  </p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <span className="rounded-full bg-background/25 border border-primary/25 px-3 py-1 font-label text-[12px] font-bold text-primary">
                      Skor 0–100
                    </span>
                    <span className="rounded-full bg-background/25 border border-primary/25 px-3 py-1 font-label text-[12px] font-bold text-primary">
                      Unduh Rapor PDF
                    </span>
                  </div>
                </div>
                <div className="md:col-span-5 rounded-[20px] bg-background/25 border border-primary/25 p-6 flex items-center justify-between gap-4">
                  <div>
                    <p className="font-label text-[12px] font-bold text-primary">Skor Retorika Sesi</p>
                    <p className="font-mono text-[32px] leading-[38px] font-bold text-primary tabular-nums mt-1">
                      86<span className="text-[15px] font-normal text-primary/75">/100</span>
                    </p>
                  </div>
                  <BadgeCheck className="w-10 h-10 text-primary shrink-0" aria-hidden="true" />
                </div>
              </article>
            </div>
          </div>

          {/* Step Indicator Dots */}
          <div className="flex items-center justify-center gap-3 mt-6" role="tablist" aria-label="Pilih langkah">
            {[0, 1, 2].map((idx) => (
              <button
                key={idx}
                type="button"
                role="tab"
                aria-selected={slide === idx}
                aria-label={`Langkah 0${idx + 1}`}
                onClick={() => goToSlide(idx)}
                className={cn(
                  'h-2.5 rounded-full transition-all duration-150 cursor-pointer',
                  slide === idx
                    ? 'w-8 bg-primary'
                    : 'w-2.5 bg-surface border border-primary/40 hover:bg-primary/40'
                )}
              />
            ))}
          </div>
        </section>

        <div className="max-w-7xl mx-auto px-6">
          <hr className="border-t-2 border-warm-cream/70" />
        </div>

        {/* Section 4: Keunggulan (2-Column Comparison) */}
        <section id="keunggulan" className="py-20 px-6 max-w-7xl mx-auto">
          <div className="max-w-2xl flex flex-col gap-2 mb-12">
            <h2 className="font-display text-[26px] leading-[34px] md:text-[38px] md:leading-[48px] font-bold tracking-[-0.5px] text-primary text-balance">
              Mengapa Berlatih Bersama Rhetorica AI?
            </h2>
            <p className="font-body text-[15px] leading-[25px] md:text-[17px] md:leading-[28px] text-primary text-pretty">
              Menghafal skrip di depan cermin sering membuat suara terdengar kaku dan menyembunyikan
              kebiasaan bicara yang muncul saat gugup.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-stretch">
            <article className="h-full rounded-[20px] bg-surface/75 border border-primary/20 p-6 md:p-8 flex flex-col gap-4">
              <div className="flex items-center justify-between gap-4">
                <h3 className="font-headline text-[19px] font-bold text-primary/80">
                  Latihan Hafalan di Cermin
                </h3>
                <EyeOff className="w-5 h-5 text-primary/70 shrink-0" aria-hidden="true" />
              </div>
              <ul className="flex flex-col gap-3 font-body text-[15px] leading-[24px] text-primary/80">
                <li className="flex items-start gap-2.5">
                  <X className="w-4 h-4 text-accent-crimson shrink-0 mt-1" aria-hidden="true" />
                  <span>
                    Sulit menyadari kata pengisi seperti “ehm” atau “kayak” saat fokus mengingat
                    materi.
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <X className="w-4 h-4 text-accent-crimson shrink-0 mt-1" aria-hidden="true" />
                  <span>
                    Tidak ada ukuran objektif apakah tempo bicara terlalu cepat atau monoton.
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <X className="w-4 h-4 text-accent-crimson shrink-0 mt-1" aria-hidden="true" />
                  <span>
                    Tidak ada catatan transkrip untuk mengevaluasi struktur kalimat setelah selesai.
                  </span>
                </li>
              </ul>
            </article>

            <article className="h-full rounded-[20px] bg-surface border-2 border-primary p-6 md:p-8 flex flex-col gap-4">
              <div className="flex items-center justify-between gap-4">
                <h3 className="font-headline text-[19px] font-bold text-primary">
                  Analisis Vokal Real-Time Rhetorica AI
                </h3>
                <Sparkles className="w-5 h-5 text-accent-emerald shrink-0" aria-hidden="true" />
              </div>
              <ul className="flex flex-col gap-3 font-body text-[15px] leading-[24px] text-on-surface">
                <li className="flex items-start gap-2.5">
                  <CheckCircle2
                    className="w-4 h-4 text-accent-emerald shrink-0 mt-1"
                    aria-hidden="true"
                  />
                  <span>
                    Transkrip verbatim langsung menyoroti filler words dan jeda ragu secara
                    context-aware.
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <CheckCircle2
                    className="w-4 h-4 text-accent-emerald shrink-0 mt-1"
                    aria-hidden="true"
                  />
                  <span>
                    Metrik WPM dan variasi intonasi terukur secara presisi untuk menjaga ketenangan
                    suara.
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <CheckCircle2
                    className="w-4 h-4 text-accent-emerald shrink-0 mt-1"
                    aria-hidden="true"
                  />
                  <span>
                    Akses instan tanpa akun: buka halaman, uji mikrofon, dan langsung berlatih.
                  </span>
                </li>
              </ul>
            </article>
          </div>
        </section>

        <div className="max-w-7xl mx-auto px-6">
          <hr className="border-t-2 border-warm-cream/70" />
        </div>

        {/* Section 5: FAQ Accordion */}
        <section id="faq" className="py-20 px-6 max-w-4xl mx-auto">
          <div className="text-center flex flex-col items-center gap-2 mb-10">
            <h2 className="font-display text-[26px] leading-[34px] md:text-[38px] md:leading-[48px] font-bold tracking-[-0.5px] text-primary text-balance">
              Pertanyaan yang Sering Diajukan
            </h2>
            <p className="font-body text-[15px] leading-[25px] text-primary max-w-prose">
              Informasi singkat mengenai cara kerja simulasi, privasi audio, dan dukungan bahasa.
            </p>
          </div>

          <div className="flex flex-col gap-3">
            {FAQ_ITEMS.map((item) => (
              <details
                key={item.q}
                name="faq-group"
                open={item.defaultOpen}
                className="rounded-[20px] bg-surface border border-primary/25 overflow-hidden"
              >
                <summary className="flex items-center justify-between gap-4 p-6 cursor-pointer select-none hover:bg-surface/90 transition-colors duration-150">
                  <span className="font-headline text-[17px] md:text-[19px] leading-[26px] font-bold text-primary">
                    {item.q}
                  </span>
                  <Plus className="icon-plus w-5 h-5 text-primary shrink-0" aria-hidden="true" />
                  <X className="icon-close w-5 h-5 text-primary shrink-0" aria-hidden="true" />
                </summary>
                <div className="px-6 pb-6 pt-3 border-t border-primary/20">
                  <p className="font-body text-[15px] leading-[25px] text-on-surface">{item.a}</p>
                </div>
              </details>
            ))}
          </div>
        </section>

        <div className="max-w-7xl mx-auto px-6">
          <hr className="border-t-2 border-warm-cream/70" />
        </div>

        {/* Closing CTA Banner */}
        <section id="mulai" className="py-20 px-6 max-w-5xl mx-auto">
          <div className="rounded-[28px] bg-primary text-on-primary border-4 border-surface p-8 md:p-14 text-center flex flex-col items-center gap-6">
            <h2 className="font-display text-[26px] leading-[34px] md:text-[38px] md:leading-[48px] font-bold tracking-[-0.5px] text-on-primary text-balance">
              Siap Melatih Kepercayaan Diri Suaramu?
            </h2>
            <p className="font-body text-[15px] leading-[25px] md:text-[17px] md:leading-[28px] text-on-primary/90 max-w-prose">
              Mulai simulasi wawancara pertamamu dalam 10 detik. Gratis, tanpa akun, dan langsung
              terukur.
            </p>
            <Button
              variant="surface"
              size="lg"
              onClick={onStartSetup}
              className="px-8 py-4 border-0"
            >
              <Mic className="w-[18px] h-[18px]" aria-hidden="true" />
              <span>Mulai Simulasi Sekarang</span>
            </Button>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t-2 border-warm-cream/70 bg-background/90 py-10 px-6">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-4">
          <BrandMark compact />
          <p className="font-body text-[13px] text-primary text-center">
            Latih suaramu hari ini, masuk ruang wawancara dengan percaya diri besok.
          </p>
          <div className="flex items-center gap-4 font-label text-[12px] font-bold text-primary">
            <a href="#pratinjau" className="hover:opacity-75 transition-opacity duration-150">
              Pratinjau
            </a>
            <a href="#cara-kerja" className="hover:opacity-75 transition-opacity duration-150">
              Cara Kerja
            </a>
            <a href="#faq" className="hover:opacity-75 transition-opacity duration-150">
              FAQ
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
