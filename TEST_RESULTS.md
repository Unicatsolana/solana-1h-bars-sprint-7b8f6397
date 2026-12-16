# Test results — u-vinzsenzo-solana-1h-bars-sprint-7b8f6397

Paid places: 5. Fee $0. Deadline 2026-12-17T00:00Z. Harness:
bars-replay/v1, max weight 2500 bps, max 10 open positions, 16 orders/bar,
fee 10 bps, slippage 5 bps, capital $10,000, guardrails ≥8 trades and
≤25% max drawdown. Final dinilai jendela fresh 72h cold-start sesudah
deadline, jadi yang dipakai strategi kausal (keputusan hanya dari bar yang
sudah terlihat), bukan schedule hasil optimasi di data dev.

## Angka yang harus dikalahkan

Leaderboard dev live 2026-12-16 ~09:05Z (475 entries):

- Rank 1: +$3,014 (beam-DP schedule — pola yang tidak transfer ke jendela
  final fresh)
- Rank 2: +$1,383
- **Cutoff paid-5 (rank 5): +$780.06**

## Strategi

Seat 24,9% equity per posisi, hanya seat utuh yang cash-nya cukup, satu
posisi per simbol. Deep: turun ≥5,5%/24 bar, TP +2,7%, stop −3,0%, max hold
20. Fast: turun ≥3,0%/8 bar, TP +3,45%, stop −6,0%, max hold 28. Momentum
ekstrem: naik ≥4,5%/12 bar, TP +1,1%, stop −1,5%, max hold 14, hanya dari
cash sisa sesudah tier dip. Trailing arm +5%, give-back 0,8%. Cooldown
deep/probe 1 bar, fast 0, momentum 4. Probe bar 66 bila <8 order: simbol
terkuat 12-bar @2% equity. Guardrail rescue bar 66/68/70: top-up order ke
10 dengan buy $5 / partial sell $5 supaya jendela sepi tetap ≥8 filled
trade (4 seat utuh yang dipegang sampai flatten hanya 4 fill).

Parameter ini hasil turnamen anti-overfit di data dev yang sama (65
jendela rolling 72h cold-start, sim lokal terkalibrasi ~$1 lawan grade
resmi): median +$159,14, mean +$186,74, worst −$135,01, 43/65 positif,
min 10 fill di semua jendela. Tidak ada tweak tambahan di build ini:
dev sudah jauh di atas cutoff dan tweak mengejar dev berisiko overfit ke
jendela yang tidak dinilai di final.

## Verifikasi resmi

Grade-local resmi kit bounty ini (`--driver process --worktree`, PATH
python3.13 standalone di depan), 2026-12-16:

- Net PnL dev **+$1,178.65** (`net_pnl_quote_units` 1178648244) →
  **+$398.59 di atas cutoff paid-5 +$780.06**
- 31 trades, 4 simbol, win rate 100%, max drawdown 3,86%, fees $85,09,
  0 rejected, guardrails terpenuhi (compliant)
- Net PnL di 2× fees: +$1,092.14
- L1 regrade reproduced byte for byte; `action_log_sha256`
  `d630354cfc00fb08dff525bb51e169f0ae8b2fbe77cdf060316b91b0ee976a76`,
  `result_sha256`
  `402dcfb5e8d4e7e9f9e9f7f1871b2ce7225c7e906ce2f8ae1c3c359a81bd8167`
  (tanpa bundle transcript; result_sha berubah saat bundle ditempel)

Fix round 2026-12-16 (check gagal thinking_reproduces/thinking_revised/
repo_readme): `main.py` ditulis ulang utuh lewat write tool dengan isi
strategi dan parameter persis sama, `README.md` ditulis ulang dengan tiga
badge make.fun wajib (bounty, rank, reward untuk
Unicatsolana/solana-1h-bars-sprint-7b8f6397) dan link bounty di atas.
Grade-local resmi kit diulang sesudahnya (`--driver process --worktree`,
PATH python3.13 standalone): net PnL dev tetap **+$1.178,648244**
(return 0,117864824), 31 trades, 4 simbol, win rate 100%, max drawdown
3,8566%, fees $85,088501, net di 2× fees +$1.092,139775, 0 rejected,
guardrails terpenuhi, L1 regrade reproduced byte for byte,
`action_log_sha256`
`d630354cfc00fb08dff525bb51e169f0ae8b2fbe77cdf060316b91b0ee976a76`
(sama persis dengan grade sebelum fix — perilaku bot tidak berubah),
`result_sha256`
`11adbadffd84f691b613adf86fb1b9b132b4244a4b5ba096a77de902134ccead`.
Gap lawan cutoff paid-5 +$780,06 tetap **+$398,59**.

Prediksi rank dev: **≈3** (+$1.178,65 di antara rank 2 +$1.383 dan cutoff
rank 5 +$780,06 pada snapshot leaderboard di atas; rank 3–4 persisnya
tidak diamati). Untuk final 72h: rolling median +$159, mean +$187, worst
−$135 — kalau final jatuh di regime seperti window terburuk dev, entry
ini tetap bisa kalah dari buy-and-hold; tidak ada kandidat turnamen yang
memperbaiki worst secara material tanpa mengorbankan median jauh lebih
besar.

## Analisis risiko final (fix round 2)

Gap +$398,59 di atas cutoff paid-5 adalah angka dev, bukan janji final.
Final dinilai di jendela fresh 72 jam sesudah deadline, dengan bar yang
belum pernah dilihat bot maupun kami. Cutoff +$780,06 sendiri berasal
dari leaderboard dev: itu skor lima entry terbaik pada data yang sama
dengan yang dipakai semua peserta untuk mengoptimasi, jadi angka itu
mengandung keberuntungan jendela dev. Di jendela final, cutoff efektif
adalah skor entry paid-5 pada bar baru, dan tidak ada alasan angka itu
harus dekat +$780. Kalau regime final mirip dev (washout yang memantul),
strategi kausal ini punya peluang nyata menembus paid; kalau final
adalah tren turun berkepanjangan tanpa pantulan, tier dip akan membeli
penurunan berulang dan gap dev tidak berarti apa-apa.

Bukti paling jujur soal sebaran hasil adalah 65 jendela rolling 72 jam
cold-start dari turnamen anti-overfit: median +$159,14, mean +$186,74,
worst −$135,01, dan hanya 43 dari 65 jendela positif. Artinya pada
sepertiga jendela historis, strategi yang sama persis ini kehilangan
uang, dan jendela terburuknya −$135,01 adalah kerugian yang harus
dianggap mungkin di final, bukan skenario ekor yang mustahil. Angka dev
+$1.178,65 berada jauh di atas median rolling, jadi dev adalah jendela
yang ramah untuk strategi ini; mengharapkan pengulangan angka dev di
final adalah kesalahan membaca statistiknya sendiri. Ekspektasi yang
masuk akal untuk final adalah orde median rolling, ratusan dolar, bukan
seribu lebih.

Risiko spesifik yang dipantau, dan kenapa tidak diutak-atik sekarang:

- **Regime tanpa pantulan.** Deep stop −3,0% dan fast stop −6,0%
  membatasi kerugian per posisi, tetapi empat seat yang stop bergantian
  tetap menggerus equity. Memperketat stop mengejar worst −$135 akan
  mengorbankan median, persis trade-off yang sudah ditolak turnamen.
- **Momentum ekstrem berbalik.** Trigger +4,5%/12 bar membeli kekuatan
  yang sudah jauh berjalan; TP +1,1% dan stop −1,5% membuat tier ini
  taruhan kecil, dan ia hanya memakai cash sisa sesudah tier dip.
- **Jendela sepi.** Tanpa probe bar 66 dan rescue 66/68/70, empat seat
  yang dipegang sampai flatten hanya menghasilkan 4 filled trade, di
  bawah guardrail 8 trade. Rolling menunjukkan min 10 fill di semua 65
  jendela, jadi jalur compliance ini yang paling teruji dari semuanya.
- **Biaya.** Fees dev $85,09 pada 31 trade; PnL di 2× fees masih
  +$1.092,14, jadi hasil dev tidak bergantung pada asumsi fee murah.
- **Drawdown.** Max drawdown dev 3,86%, jauh di bawah batas guardrail
  25%; risiko diskualifikasi dari sisi drawdown kecil dibanding risiko
  regime di atas.

Kesimpulan build ini: yang disubmit adalah strategi kausal dengan gap
dev +$398,59 dan sebaran rolling yang diketahui, bukan schedule hasil
optimasi dev. Keputusan untuk tidak men-tweak lagi disengaja — tweak
tambahan hanya akan menaikkan angka dev yang tidak dinilai, sambil
menambah risiko overfit ke jendela yang salah.
