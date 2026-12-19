# Research bibliography — Live Intelligence

Compiled 2026-12-19. Every entry was opened (page, abstract, README, API spec or Crossref record)
during this review. The **Verified** line says what was actually read. Where only an abstract or
repository metadata was read, method details beyond that are not claimed. Sources that could not
be opened are listed at the end and are not cited as evidence.

Keys in `[brackets]` are the short keys used in `recommendations.md`.

---

## 1. Computer vision: esports and HUD extraction

### [Q3Vision] Q3Vision: A Vision-Based Framework for Game-State Reconstruction in Quake III Arena
- Duc-Minh Pham, Jaehee Kim, Daniel Franklin, Mehran Abolhasan, Raymond Owen. 2026. Proc. Australasian Computer Science Week 2026, pp. 100–108. <https://doi.org/10.1145/3793811.3793821> (open copy: <https://opus.lib.uts.edu.au/bitstream/10453/197175/2/2140149.pdf>)
- **Verified:** title, authors, venue, pages via Crossref. The PDF body could not be text-extracted; the method summary comes from a search-engine summary only.
- **Methodology:** Reconstructs game state from video by combining object detection with OCR-based HUD parsing (per search summary). The authors reportedly name HUD fonts and visual noise as the limiting factor.
- **Applicability:** Closest published analogue to this project: video in, structured game state out.
- **Limitations:** Arena shooter with a much simpler HUD; numbers not verified here.
- **Decision informed:** Treat HUD-font OCR as the accuracy bottleneck and build a font-specific digit reader instead of relying on general OCR.

### [Wutti18] Automated Killstreak Extraction in CS:GO Tournaments
- Michael Wutti. 2018. MediaEval 2018 Working Notes, CEUR-WS Vol-2283, paper 43. <https://ceur-ws.org/Vol-2283/MediaEval_18_paper_43.pdf>
- **Verified:** title and author from the CEUR volume index. PDF body not text-extractable here; method from a search summary.
- **Methodology:** Content-based detection of a fixed HUD icon (a skull beside the kill counter) plus an SVM digit classifier to read the count (per search summary).
- **Applicability:** Same pattern as Deadlock's top bar: a fixed anchor icon, then a tiny classifier on fixed digit cells.
- **Limitations:** Workshop note, one tournament's HUD, 2018.
- **Decision informed:** Anchor on fixed icons, then classify digits with a small supervised model.

### [ScoreSight] ScoreSight — open-source real-time scoreboard OCR
- Roy Shilkrot (royshil). MIT. <https://github.com/royshil/scoresight>
- **Verified:** README read.
- **Methodology:** Per-box OCR on user-drawn regions using PaddleOCR recognition models or bundled Tesseract models (including scoreboard-specific ones). Each box has a field type (number, time, text), format presets or a custom regex, a confidence threshold, binarization options and output averaging; misreads are rejected by filters. Outputs go to OBS via WebSocket v5, a local HTTP server (JSON/XML/CSV), and atomically written files.
- **Applicability:** A working reference design for exactly our loop: fixed ROIs → OCR → validation → OBS. Runs on macOS 15+ Apple Silicon.
- **Limitations:** README self-reports "about 95% of real scoreboard values read right" and up to 15 reads/s per box; neither figure is independently checked. Aimed at physical scoreboards, not game HUDs.
- **Decision informed:** Per-field type + regex + confidence gate + averaging as the validation layer; atomic file writes and a local HTTP JSON endpoint as outputs.

### [LeagueOCRHUD] League-OCR-HUD
- Dan Shields. <https://github.com/Dan-Shields/League-OCR-HUD> (no licence declared; last push 2024-03).
- **Verified:** repository metadata and description only ("OCR-driven Node.js program to scrape data from League of Legends, useful for creating custom HUDs"). README not read.
- **Methodology:** OCR over a MOBA spectator HUD to drive custom broadcast overlays.
- **Applicability:** Shows the approach is used in practice for MOBA spectator HUDs.
- **Limitations:** Unmaintained; no licence, so do not copy code.
- **Decision informed:** None beyond precedent.

### [Shah21] Distantly Supervised Semantic Text Detection and Recognition for Broadcast Sports Videos Understanding
- Avijit Shah, Topojoy Biswas, Sathish Ramadoss, Deven Santosh Shah. 2021. arXiv:2111.00629. <https://arxiv.org/abs/2111.00629>
- **Verified:** abstract.
- **Methodology:** Targets very accurate reading of sports clocks, where general pre-trained detectors and recognisers fall short. Builds clock datasets automatically by distant supervision (known game data supplies the labels) and trains standard architectures with augmentation.
- **Applicability:** We have the same lever: the match API gives the true souls and clock per timestamp, so HUD crops can be labelled automatically.
- **Limitations:** Accuracy figures are not in the abstract.
- **Decision informed:** Auto-label digit crops by aligning VOD frames with API time series, instead of hand labelling.

### [Harris24] A Simple and Effective Temporal Grounding Pipeline for Basketball Broadcast Footage
- Levi Harris. 2024. arXiv:2411.00862. <https://arxiv.org/abs/2411.00862>
- **Verified:** abstract.
- **Methodology:** Reads quarter and time-remaining from broadcast frames and aligns video to a play-by-play log. Notes that clock graphics differ per broadcaster, so hard-coded solutions do not transfer; includes interpolation between reads.
- **Applicability:** The game clock is the key that joins video to external data; interpolate the clock between reads.
- **Limitations:** No numbers in the abstract; multi-broadcaster problem, whereas we have one fixed layout.
- **Decision informed:** Use the clock as the join key, with interpolation and monotonicity checks; a hard-coded layout is acceptable for one HUD but must be versioned.

### [SoccerNetV2] SoccerNet-v2: A Dataset and Benchmarks for Holistic Understanding of Broadcast Soccer Videos
- Adrien Deliège, Anthony Cioppa, Silvio Giancola, Meisam J. Seikavandi, Jacob V. Dueholm, Kamal Nasrollahi, Bernard Ghanem, Thomas B. Moeslund, Marc Van Droogenbroeck. 2021 (CVsports workshop at CVPR 2021). arXiv:2011.13367. <https://arxiv.org/abs/2011.13367>
- **Verified:** abstract.
- **Methodology:** About 300k annotations on 500 broadcast matches, with three tasks: action spotting, camera shot segmentation with boundary detection, and replay grounding (linking a replay to the live moment it shows).
- **Applicability:** Frames the replay problem correctly: a replay is a second view of an event that already happened and must be linked, not counted again.
- **Limitations:** Learned video models are far heavier than we need; our events come from the HUD, not from scene understanding.
- **Decision informed:** Do not build learned action spotting. Detect events from HUD state changes and treat replays as a gating problem.

### [Javed22] Shot classification and replay detection for sports video summarization
- Ali Javed, Amen Ali Khan. 2022. Frontiers of Information Technology & Electronic Engineering 23, 790–800. <https://doi.org/10.1631/FITEE.2000414>
- **Verified:** title, authors, journal via Crossref; method from a search summary.
- **Methodology:** A lightweight CNN classifies shots; replay segments are found by detecting the runs of logo-transition frames that bracket them.
- **Applicability:** Broadcast stingers bracket replays in esports too.
- **Limitations:** Sports footage; needs the broadcaster's transition graphic.
- **Decision informed:** Optional stinger detector as a second replay signal.

### [Zhao12] Matching logos for slow motion replay detection in broadcast sports video
- Feng Zhao, Yuan Dong, Zhe Wei, Haila Wang. 2012. IEEE ICASSP 2012, pp. 1409–1412. <https://doi.org/10.1109/ICASSP.2012.6288154>
- **Verified:** title, authors, venue via Crossref; method from a search summary.
- **Methodology:** Find candidate logo frames, match the logo pattern through the video, and pair detections to delimit replays.
- **Applicability / Limitations / Decision informed:** As [Javed22]; pairing start and end transitions is the standard technique.

## 2. OCR engines and digit reading

### [Tesseract] Tesseract documentation — Improving the quality of the output
- Tesseract OCR project. <https://tesseract-ocr.github.io/tessdoc/ImproveQuality.html> (engine: <https://github.com/tesseract-ocr/tesseract>, Apache-2.0)
- **Verified:** documentation page read.
- **Methodology:** Works best around 300 DPI, so small text needs upscaling; prefers dark text on a light background (4.x+); add a ~10 px border to tight crops; use `--psm 7/8/10/13` for a line/word/character; restrict with `tessedit_char_whitelist`; turn off dictionaries for non-words.
- **Applicability:** Required preprocessing if Tesseract is used as a fallback on HUD digits (light text on dark must be inverted).
- **Limitations:** General-purpose; the page says retraining rarely helps with common fonts, and stylised HUD fonts are not common fonts.
- **Decision informed:** Tesseract only as a fallback/cross-check, always with invert + upscale + whitelist + `--psm 7`.

### [PPOCRv3] PP-OCRv3: More Attempts for the Improvement of Ultra Lightweight OCR System
- Chenxia Li, Weiwei Liu, Ruoyu Guo, Xiaoting Yin, Kaitao Jiang, Yongkun Du, Yuning Du, Lingfeng Zhu, Baohua Lai, Xiaoguang Hu, Dianhai Yu, Yanjun Ma. 2022. arXiv:2206.03001. <https://arxiv.org/abs/2206.03001> (code: <https://github.com/PaddlePaddle/PaddleOCR>, Apache-2.0)
- **Verified:** abstract; repository metadata.
- **Methodology:** Lightweight detection + recognition; recogniser moves from CRNN to an SVTR-based network (SVTR-LCNet). Reports hmean 5% above PP-OCRv2 at comparable speed.
- **Applicability:** Strongest general recogniser for free-form text such as player names in the kill feed.
- **Limitations:** Heavy dependency (PaddlePaddle); Apple Silicon speed not measured here.
- **Decision informed:** Not for digits. Candidate for names only if Apple Vision proves inadequate.

### [ocrmac] ocrmac — Python wrapper for Apple Vision / LiveText OCR
- Maximilian Strauss. MIT. <https://github.com/straussmaximilian/ocrmac>
- **Verified:** README read. (Apple's own `VNRecognizeTextRequest` page, <https://developer.apple.com/documentation/vision/vnrecognizetextrequest>, did not render for the fetcher and is unverified.)
- **Methodology:** Calls `VNRecognizeTextRequest` through `pyobjc-framework-Vision`; returns text, confidence and bounding box; `fast` and `accurate` levels plus a LiveText backend (macOS Sonoma+).
- **Applicability:** No model download, runs on the Neural Engine/GPU, good on mixed-case names.
- **Limitations:** README timings on an M3 Max: 207 ms (`accurate`), 131 ms (`fast`), 174 ms (LiveText) per image. Too slow to run on every ROI every frame.
- **Decision informed:** Use Apple Vision only on demand (new kill-feed row, calibration, disagreement), never in the per-frame digit loop.

### [EasyOCR] EasyOCR
- JaidedAI. Apache-2.0. <https://github.com/JaidedAI/EasyOCR>
- **Verified:** repository metadata only.
- **Methodology / Applicability:** PyTorch detection + recognition; a possible cross-check.
- **Limitations:** Speed and accuracy on HUD fonts not measured; adds PyTorch.
- **Decision informed:** Not selected; listed for completeness.

## 3. In-game win probability: esports

### [DWP] deadlock-win-prob — Win probability in Deadlock
- Peter Xenopoulos. MIT. Created 2026-10, last push 2026-12-16. <https://github.com/pnxenopoulos/deadlock-win-prob> (explorer: deadlock.nyc; parser: <https://github.com/pnxenopoulos/boon>)
- **Verified:** README read.
- **Methodology:** Parses `.dem` replays into game states and trains three models: a GLM (logistic regression on the draft plus team differences in souls, living heroes, objectives, buffs and zipline control), a graph transformer over players/objectives, and a tabular model with one row of team stats per tick. All snapshots of a match stay in one split; evaluation is calibration on unseen matches. Output is `hidden_king` / `archmother` probabilities.
- **Applicability:** Direct prior art for this game by the author of the CS:GO win-probability papers. Its GLM feature list is nearly all readable from the spectator HUD.
- **Limitations:** Trained on replays (full information), not on broadcast-visible state. Requires Python 3.14+. Reported metrics not read.
- **Decision informed:** Feature set (soul difference, heroes alive, objective counts, buffs); match-grouped splits; a logistic GLM as the interpretable baseline. Its released models are a candidate external benchmark.

### [VladWP] deadlock-match-win-probability-predictor
- vladshvets222. MIT. 2026-09. <https://github.com/vladshvets222/deadlock-match-win-probability-predictor>
- **Verified:** README (first part) read.
- **Methodology:** Snapshots built from historical match metadata; separate XGBoost + CatBoost ensembles per time bucket (5, 10, …, 40 min); features cover team economy, combat, objectives, heroes, lanes and player stats; live overlay.
- **Applicability:** Confirms match-metadata time series are sufficient training data and that GBDTs are the community default.
- **Limitations:** No metrics read; per-bucket models give discontinuities at bucket edges.
- **Decision informed:** Prefer one model with game time as a feature over per-bucket models; compare against a bucketed variant only if calibration by time is poor.

### [NSLens] NightshiftLens — Soul Swing overlay
- ameloneGHS. MIT. 2026-12. <https://github.com/AmeloneGHS/NightshiftLens>
- **Verified:** README (first part) read.
- **Methodology:** Static page used as an OBS browser source (transparent background, 800×360). Reads live matches from the Deadlock API (watch-tab list or the match's spectator broadcast) and shows soul difference, swing markers and a win probability from souls and map state.
- **Applicability:** Another entry in the same hackathon. Shows that live state is obtainable from the API without CV when a match is on the watch tab or has a spectator broadcast.
- **Limitations:** Depends on API availability for the match; model details not read.
- **Decision informed:** Our differentiator is reading the broadcast itself; keep an API-fed mode for ground truth and as a fallback.

### [Yang16] Real-time eSports Match Result Prediction
- Yifan Yang, Tian Qin, Yu-Heng Lei. 2016. arXiv:1701.03162. <https://arxiv.org/abs/1701.03162>
- **Verified:** abstract.
- **Methodology:** Dota 2; pre-match features plus per-minute real-time features; logistic regression and a proposed "Attribute Sequence Model". 78,362 matches, 20,631 with replays.
- **Applicability:** Per-minute snapshots as training rows; shows how much in-game state adds over the draft.
- **Limitations:** Pre-match features alone 58.69%→71.49%; with real-time features up to 93.73% at minute 40. Accuracy only; no calibration.
- **Decision informed:** Expect a steep accuracy-versus-time curve; always report metrics per game-time bucket.

### [Hodge17] Win Prediction in Esports: Mixed-Rank Match Prediction in Multi-player Online Battle Arena Games
- Victoria Hodge, Sam Devlin, Nick Sephton, Florian Block, Anders Drachen, Peter Cowling. 2017. arXiv:1711.06498. <https://arxiv.org/abs/1711.06498>
- **Verified:** abstract.
- **Methodology:** Tests whether models trained on mixed-rank public Dota 2 matches predict professional matches, because professional data is scarce and professionals play differently.
- **Applicability:** Our exact data situation: millions of public matches, a few hundred Night Shift matches.
- **Limitations:** Finding is qualitative in the abstract: mixed-rank data works with slightly reduced accuracy.
- **Decision informed:** Train on public (high-rank) matches; evaluate and recalibrate on league matches.

### [Hodge21] Win Prediction in Multiplayer Esports: Live Professional Match Prediction
- Victoria J. Hodge, Sam Devlin, Nick Sephton, Florian Block, Peter I. Cowling, Anders Drachen. 2021. IEEE Transactions on Games 13(4), 368–379. <https://doi.org/10.1109/TG.2019.2948469> (accepted copy: <https://eprints.whiterose.ac.uk/152931/>)
- **Verified:** title, authors, journal via Crossref. The "up to 85% accuracy after 5 minutes" figure comes from a search summary of the repository abstract and was not read directly.
- **Methodology:** Live win prediction for professional Dota 2 from in-game telemetry with standard ML models.
- **Applicability:** Precedent for a live, broadcast-facing predictor.
- **Limitations:** Accuracy-centred; a different game.
- **Decision informed:** Standard tabular models on aggregate team state are adequate for live use.

### [Kim20] A Confidence-Calibrated MOBA Game Winner Predictor
- Dong-Hee Kim, Changwoo Lee, Ki-Seok Chung. 2020 (submitted to IEEE CoG 2020). arXiv:2006.15521. <https://arxiv.org/abs/2006.15521>
- **Verified:** abstract.
- **Methodology:** League of Legends winner prediction with calibration that accounts for input-dependent data uncertainty. Reports ECE 0.57% versus 1.11% for plain temperature scaling.
- **Applicability:** Establishes calibration, not accuracy, as the target for a MOBA win predictor, and gives a reference ECE level.
- **Limitations:** Neural model; method details not in the abstract.
- **Decision informed:** Report ECE alongside Brier; an ECE around 1% is achievable with simple post-hoc calibration on large data.

### [Junior23] League of Legends: Real-Time Result Prediction
- Jailson B. S. Junior, Claudio E. C. Campelo. 2023. arXiv:2309.02449. <https://arxiv.org/abs/2309.02449>
- **Verified:** abstract.
- **Methodology:** Compares models at different stages of a match. LightGBM is best in intermediate stages (81.62% average accuracy at 60–80% of match time); logistic regression and gradient boosting do better early.
- **Applicability:** Evidence for GBDT as the main model with logistic regression as a strong early-game baseline.
- **Limitations:** Uses fraction of match elapsed, which is unknown live; accuracy only.
- **Decision informed:** Ship GBDT and logistic side by side; index by absolute game time, never by fraction elapsed.

### [Xeno20] Valuing Player Actions in Counter-Strike: Global Offensive
- Peter Xenopoulos, Harish Doraiswamy, Cláudio T. Silva. 2020. IEEE Big Data 2020. arXiv:2011.01324. <https://arxiv.org/abs/2011.01324>
- **Verified:** abstract.
- **Methodology:** Values actions by the change they cause in the team's win probability (win probability added), over more than 70 million game events.
- **Applicability:** Defines the WPA construct we can attach to detected events (kills, objectives).
- **Limitations:** Round-based game; model family not stated in the abstract.
- **Decision informed:** Store probability before and after each event so WPA per event is a simple difference.

### [Xeno22] Analyzing the Differences between Professional and Amateur Esports through Win Probability
- Peter Xenopoulos, William Robert Freeman, Cláudio Silva. 2022. Proc. ACM Web Conference 2022, pp. 3418–3427. <https://doi.org/10.1145/3485447.3512277>
- **Verified:** title, authors, venue via Crossref; findings from a search summary of the abstract.
- **Methodology:** Interpretable win-probability models on large professional and matchmaking CS:GO datasets; team HP and equipment value matter at all skill levels; Elo-style skill estimates add a small benefit.
- **Applicability:** Supports interpretable models and a quantified pro-versus-amateur comparison.
- **Limitations:** Different game; details not read.
- **Decision informed:** Report the model separately on ranked and league matches; team skill priors are a small optional gain.

### [RiotWP23] Dev Diary: Win Probability Powered by AWS at Worlds
- LoL Esports Staff (introduction by John "Riot JPham" Pham). 2023-10-09. <https://lolesports.com/article/dev-diary-win-probability-powered-by-aws-at-worlds/blt403ee07f98e2e0fc>
- **Verified:** article read.
- **Methodology:** XGBoost on game time, gold percentage (team gold / total gold), team XP, players alive, towers, dragons (and soul), Herald, inhibitor respawn timers, Baron/Elder timers and holders. Trained on professional games since patch 10.4 and retrained as results arrive.
- **Applicability:** The production precedent for a broadcast MOBA win probability; feature list maps onto Deadlock (souls share, alive, Guardians/Walkers, Mid Boss/Rejuvenator timers).
- **Limitations:** No calibration results published. States that the stat is shown after key plays or post-match, at the stats team's discretion, and is not a prediction of the eventual winner.
- **Decision informed:** GBDT; souls as a share of the total; objective counts and buff timers; a cautious display policy.

### [Choi23] Rethinking Evaluation Metric for Probability Estimation Models Using Esports Data
- Euihyeon Choi, Jooyoung Kim, Wonkyung Lee. 2023. arXiv:2309.06248. <https://arxiv.org/abs/2309.06248>
- **Verified:** abstract.
- **Methodology:** Argues accuracy is the wrong metric for win-probability models, examines Brier score and ECE, and proposes a "Balance score" approximating true calibration error.
- **Applicability:** Justifies leading with proper scoring rules and calibration.
- **Limitations:** New metric with little uptake; not needed.
- **Decision informed:** Headline metrics are log loss, Brier and calibration; accuracy is secondary.

### [EventGate26] EventGate: Event-Triggered Refresh Scheduling for Live Counter-Strike Round-Win Probability Displays
- Zhilei Qu, Yunchang Jiang, Beichen Ming, Enyi Yao. 2026 (v1 2026-12-04). arXiv:2612.07298. <https://arxiv.org/abs/2612.07298>
- **Verified:** abstract.
- **Methodology:** Refreshes a displayed win probability only when the scoreboard changes, and scores every policy on a common last-observation-carried-forward clock over 2.3M states. Versus 10 s polling: 43.4% fewer model calls and lower displayed log loss. On 2 Hz feeds: 95.3% fewer calls, micro-jitter share 88.8%→10.4%, about 0.0032 nats cost. A timeout plus a health trigger removes 80.5% of staleness error; coalescing bursts beats cooldowns.
- **Applicability:** Directly about what to show on an overlay and how to evaluate what was shown.
- **Limitations:** Two-week-old preprint, not peer reviewed; Counter-Strike rounds.
- **Decision informed:** Event-triggered refresh with a timeout; coalesce multi-kill bursts; evaluate the displayed value, not only the model output.

## 4. Win probability in traditional sports

### [Lock14] Using random forests to estimate win probability before each play of an NFL game
- Dennis Lock, Dan Nettleton. 2014. Journal of Quantitative Analysis in Sports 10. <https://doi.org/10.1515/jqas-2013-0100>
- **Verified:** title, authors, journal, year via Crossref; publisher page blocked. Method as stated in the title.
- **Methodology:** A random forest trained on game-state rows (one per play) estimates win probability before each play.
- **Applicability:** The canonical "many state rows per game, tree ensemble" design.
- **Limitations:** Details (features, evaluation) not re-read here.
- **Decision informed:** One row per snapshot with the final result as label; tree ensembles on state features.

### [Stern94] A Brownian Motion Model for the Progress of Sports Scores
- Hal S. Stern. 1994. Journal of the American Statistical Association 89, 1128–1134. <https://doi.org/10.1080/01621459.1994.10476851>
- **Verified:** title, author, journal via Crossref.
- **Methodology:** Models the score difference as Brownian motion, giving a closed-form win probability from the lead and the time remaining.
- **Applicability:** A lead matters relative to the remaining variance. Deadlock has no fixed end time, so elapsed time and structural progress must stand in for time remaining.
- **Limitations:** Fixed-length games; no comeback mechanics.
- **Decision informed:** Include lead × time interactions; use a lead-and-time-only model as the sanity baseline.

### [Robberechts21] A Bayesian Approach to In-Game Win Probability in Soccer
- Pieter Robberechts, Jan Van Haaren, Jesse Davis. 2021. KDD 2021, pp. 3512–3521. arXiv:1906.05029. <https://arxiv.org/abs/1906.05029>
- **Verified:** abstract; venue via Crossref.
- **Methodology:** Shows that win-probability models from other sports are inaccurate for soccer, especially near the end of matches, and proposes a Bayesian model evaluated on calibration.
- **Applicability:** Calibration can look fine overall and still fail late in games.
- **Limitations:** Low-scoring sport with draws.
- **Decision informed:** Reliability diagrams per game-time bucket, with attention to late game.

## 5. Calibration and evaluation

### [NM05] Predicting good probabilities with supervised learning
- Alexandru Niculescu-Mizil, Rich Caruana. 2005. ICML 2005, pp. 625–632. <https://doi.org/10.1145/1102351.1102430>
- **Verified:** title, authors, venue via Crossref. Content not re-read; the practical guidance used here is taken from [SklCal].
- **Methodology:** Empirical comparison of the probability quality of supervised learners and of Platt scaling and isotonic regression as corrections.
- **Decision informed:** Post-hoc calibration of the boosted model on held-out matches.

### [ZE02] Transforming classifier scores into accurate multiclass probability estimates
- Bianca Zadrozny, Charles Elkan. 2002. KDD 2002, pp. 694–699. <https://doi.org/10.1145/775047.775151>
- **Verified:** title, authors, venue via Crossref. The standard reference for isotonic-regression calibration.
- **Decision informed:** Isotonic regression as the non-parametric calibrator.

### [Guo17] On Calibration of Modern Neural Networks
- Chuan Guo, Geoff Pleiss, Yu Sun, Kilian Q. Weinberger. 2017. ICML 2017. arXiv:1706.04599. <https://arxiv.org/abs/1706.04599>
- **Verified:** abstract.
- **Methodology:** Modern networks are poorly calibrated; temperature scaling, a one-parameter form of Platt scaling, fixes most of it.
- **Applicability:** Only relevant if a sequence/neural model is tried.
- **Decision informed:** If a neural model is added, calibrate it with temperature scaling.

### [Nixon19] Measuring Calibration in Deep Learning
- Jeremy Nixon, Mike Dusenberry, Ghassen Jerfel, Timothy Nguyen, Jeremiah Liu, Linchuan Zhang, Dustin Tran. 2019. arXiv:1904.01685. <https://arxiv.org/abs/1904.01685>
- **Verified:** abstract.
- **Methodology:** ECE has several flaws; adaptive (equal-mass) binning keeps rankings stable as the bin count changes.
- **Decision informed:** Report ECE with equal-mass bins and state the bin count; never rely on ECE alone.

### [Brier50] Verification of Forecasts Expressed in Terms of Probability
- Glenn W. Brier. 1950. Monthly Weather Review 78, 1–3. DOI 10.1175/1520-0493(1950)078<0001:VOFEIT>2.0.CO;2
- **Verified:** title, author, journal via Crossref. Defines the Brier score.

### [Murphy73] A New Vector Partition of the Probability Score
- Allan H. Murphy. 1973. Journal of Applied Meteorology 12, 595–600. DOI 10.1175/1520-0450(1973)012<0595:ANVPOT>2.0.CO;2
- **Verified:** title, author, journal via Crossref. The reliability–resolution–uncertainty decomposition, as referenced by [SklCal].
- **Decision informed (both):** Report Brier with its three components, since a lower Brier can come from better discrimination and not from better calibration.

### [SklCal] scikit-learn user guide — Probability calibration (v1.10)
- scikit-learn developers. <https://scikit-learn.org/stable/modules/calibration.html>
- **Verified:** page read.
- **Methodology:** Sigmoid is "most effective for small sample sizes"; isotonic "will perform as well as or better than 'sigmoid' when there is enough data (greater than ~ 1000 samples)" but overfits small sets and can create ties. Logistic regression tends to be calibrated by construction. Calibration data must be disjoint from training data (`FrozenEstimator` for a pre-fitted model). `method="temperature"` is available. Brier and log loss mix calibration with discrimination.
- **Limitations:** The ~1000 threshold counts independent samples; our snapshots are correlated within a match.
- **Decision informed:** Isotonic on the large public set; sigmoid for any recalibration on the small league set; count matches, not rows.

### [SklCV] scikit-learn user guide — Cross-validation
- scikit-learn developers. <https://scikit-learn.org/stable/modules/cross_validation.html>
- **Verified:** page read.
- **Methodology:** With grouped data, validation folds must contain only groups absent from training (`GroupKFold`, `StratifiedGroupKFold`, `GroupShuffleSplit`). For time-dependent data, shuffled splits give "an inflated validation score"; use time-aware splits.
- **Decision informed:** Group by `match_id` always; test set strictly later in time (and later in patch) than training.

### [Grinsztajn22] Why do tree-based models still outperform deep learning on tabular data?
- Léo Grinsztajn, Edouard Oyallon, Gaël Varoquaux. 2022. arXiv:2207.08815. <https://arxiv.org/abs/2207.08815>
- **Verified:** abstract.
- **Methodology:** On 45 tabular datasets, tree ensembles stay ahead of neural networks at medium size (~10K samples), even ignoring speed.
- **Decision informed:** GBDT over sequence/neural models for the first system.

### [XGB16] XGBoost: A Scalable Tree Boosting System
- Tianqi Chen, Carlos Guestrin. 2016. KDD 2016, pp. 785–794. arXiv:1603.02754. <https://arxiv.org/abs/1603.02754>
- **Verified:** abstract; venue via Crossref.
- **Methodology:** Scalable tree boosting with a sparsity-aware split-finding algorithm for sparse inputs.
- **Applicability:** Boosted trees accept missing feature values directly, which matches a CV front end that sometimes fails to read a field. (The abstract does not spell out the missing-value behaviour; confirm it in the library documentation of whichever GBDT is used.)
- **Decision informed:** Pass unread fields as NaN and train with simulated missingness, instead of imputing.

## 6. Deadlock data and mechanics

### [DLAPI] Deadlock API — OpenAPI specification and data lake
- deadlock-api project (Manuel Raimann and contributors). Spec version 0.1.0, MIT per the spec. <https://api.deadlock-api.com/docs>, <https://api.deadlock-api.com/openapi.json>, <https://deadlock-api.com/data-dumps>, manifest <https://data.deadlock-api.com/v1/manifest.json>
- **Verified:** OpenAPI JSON downloaded and read; data-dumps page and manifest read (2026-12-19). Not endorsed by Valve (stated in the spec).
- **Methodology:** `GET /v1/matches/metadata` returns bulk matches with switches for `include_objectives`, `include_mid_boss`, `include_player_stats` (per-player `stats.*` time series), `include_player_death_details`, and filters for `match_mode` (includes `private_lobby` and `ranked`), time range, duration and badge. `POST /v1/matches/demo/query` runs SQL over a match's replay (about 13 s per job). `GET /v1/matches/active` lists the top 200 watch-tab matches; there are live broadcast URL and live demo query (SSE) endpoints. The public data lake (Parquet + DuckLake, refreshed hourly) has `match_player` with `winning_team`, `duration_s`, `match_mode`, `objectives_mask_team0/1` and average badges.
- **Applicability:** Training data, automatic labels for CV evaluation, and a non-CV live source for comparison.
- **Limitations:** Metadata is rate-limited by megabytes read (26,000 MB/min and 65,000 MB/h per IP, weight 2.7 on this endpoint). `/v1/sql` is deprecated in favour of the data lake. `average_badge_team*` is null for matches after 2026-07-30. No win-probability field exists.
- **Decision informed:** Build snapshots from metadata time series with narrow field selection; credit the Deadlock API; use the API as ground truth for CV tests.

### [DLAPIBlog] Four months of Valve balancing Deadlock, told in 2.9 million matches
- Manuel Raimann. 2026-04-18. <https://deadlock-api.com/blog/2026-patches-meta-shift>
- **Verified:** article read.
- **Methodology:** Descriptive statistics across 2026 patches. After the 2026-03-06 map and economy patch, mean match length rose from about 33:17 to 35:58, mean end-game net worth from 32,640 to 37,531 souls, and the mean first Mid Boss kill moved from about minute 27 to 29.
- **Applicability:** Quantifies how much a single patch shifts the feature distributions the model depends on.
- **Limitations:** Covers January–April 2026 only.
- **Decision informed:** Split and weight training data by patch era; test on the newest era.

### [DLWiki] Deadlock Wiki — objective, economy and update pages
- Community wiki. Pages read on 2026-12-19: [Objectives](https://deadlock.wiki/Objectives), [Lane Guardian](https://deadlock.wiki/Lane_Guardian), [Walker](https://deadlock.wiki/Walker), [Mid Boss](https://deadlock.wiki/Mid_Boss), [Patron](https://deadlock.wiki/Patron), [Soul Urn](https://deadlock.wiki/Soul_Urn), [Unstable Rift](https://deadlock.wiki/Unstable_Rift), [Souls](https://deadlock.wiki/Souls), [Extra Slots](https://deadlock.wiki/Extra_Slots), [Update: February 25, 2025](https://deadlock.wiki/Update:February_25,_2025), [Update: September 29, 2026](https://deadlock.wiki/Update:September_29,_2026), [Patches](https://deadlock.wiki/Patches).
- **Verified:** each page read; facts are tabulated in `recommendations.md` §d.
- **Applicability:** Source for objective counts, timers, bounties and comeback rules used in state reconstruction and feature design.
- **Limitations:** Community-maintained and not always internally consistent (for example the Mid Boss page gives two different crystal descent times). Values change with almost every patch. Official Valve patch notes were not read.
- **Decision informed:** Keep every game constant in a versioned config keyed by patch date; never hard-code.

## 7. Integration: OBS, capture, decoding

### [OBSWS] obs-websocket 5.x protocol and README
- OBS Project. <https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md>, <https://github.com/obsproject/obs-websocket>
- **Verified:** raw protocol file and README read.
- **Methodology:** Bundled with OBS Studio 28+. WebSocket server on port 4455 by default, RPC version 1, password on by default (authentication = base64(SHA256(base64(SHA256(password + salt)) + challenge))). Relevant requests: `GetSourceScreenshot` (base64 image, width/height 8–4096), `SetInputSettings`, `PressInputPropertiesButton` with `refreshnocache` to reload a browser source, `CallVendorRequest`, `BroadcastCustomEvent`, `StartVirtualCam`, `GetStats`.
- **Applicability:** Control channel and an optional frame source when OBS already has the game or stream as a source.
- **Limitations:** Screenshots are encoded images over a socket: fine at 1–2 fps, poor for high rates.
- **Decision informed:** Optional OBS adapter only; the overlay must not depend on it. Python clients: `obsws-python` (GPL-3.0) and `simpleobsws` (MIT) — repository metadata verified only; prefer the MIT one or a raw `websockets` client to keep licensing simple.

### [OBSBrowser] OBS Browser Source — knowledge base and obs-browser README
- OBS Project. <https://obsproject.com/kb/browser-source>, <https://github.com/obsproject/obs-browser>
- **Verified:** both pages read.
- **Methodology:** CEF-based. Default custom CSS makes the page background transparent, removes body margin and hides overflow. Options: local file, custom FPS (30 by default when enabled), "Shutdown source when not visible", "Refresh browser when scene becomes active". Pages can listen to `window.obsstudio` events (`obsSourceVisibleChanged`, `obsSourceActiveChanged`, `obsSceneChanged`, …). The `obs-browser` vendor exposes `emit_event` through obs-websocket to push a custom event into every browser source.
- **Applicability:** The overlay is an ordinary web page with a transparent background.
- **Limitations:** CEF version depends on the OBS build; the page should not need new web features.
- **Decision informed:** Overlay page served from localhost, state pushed over SSE/WebSocket with automatic reconnect; no dependency on OBS-specific APIs.

### [OBSVCam] OBS Virtual Camera guide
- OBS Project. <https://obsproject.com/kb/virtual-camera-guide>
- **Verified:** page read. It does not cover macOS specifics (system-extension approval, version requirements); those remain unverified.
- **Methodology:** Started from the Controls dock; output can be Program, Preview, a chosen scene or a chosen source.
- **Applicability:** A possible route to feed OBS's picture to OpenCV as a camera device.
- **Limitations:** Adds a rescale and a camera-permission step; macOS behaviour not verified here.
- **Decision informed:** Not the primary capture path.

### [Streamlink] Streamlink CLI and Twitch plugin documentation (v8.6.3)
- Streamlink project. BSD-2-Clause. <https://streamlink.github.io/cli.html>, <https://streamlink.github.io/cli/plugins/twitch.html>
- **Verified:** both pages read.
- **Methodology:** `--stdout`/`-O` writes the stream to stdout for piping. Quality by name with fallbacks (`"1080p60,720p60,best"`). `--twitch-low-latency` prefetches segments; `--hls-live-edge` controls distance from live (default 3). The Twitch plugin filters pre-roll and mid-roll ads, and during filtering the output pauses.
- **Applicability:** Simplest live capture: `streamlink -O <url> <quality> | ffmpeg -i pipe:0 …`.
- **Limitations:** Output stalls during ad breaks; low-latency only helps if the broadcaster enabled it. Authenticating requires a browser session token with full account access — do not use.
- **Decision informed:** Streamlink → ffmpeg pipe, unauthenticated; treat a stall as "no data", not as a game pause. (`yt-dlp`, Unlicense, repository metadata verified only, for recorded VODs.)

### [FFmpeg] ffmpeg documentation — `-hwaccel`
- FFmpeg project. <https://ffmpeg.org/ffmpeg.html>
- **Verified:** the `-hwaccel` section read.
- **Methodology:** `-hwaccel videotoolbox` selects Video Toolbox. The manual states: "most acceleration methods are intended for playback and will not be faster than software decoding on modern CPUs. Additionally, ffmpeg will usually need to copy the decoded frames from the GPU memory into the system memory, resulting in further performance loss."
- **Applicability:** For one 1080p stream sampled at a few frames per second, hardware decode is not needed.
- **Limitations:** A general statement, not an M1 measurement.
- **Decision informed:** Software decode by default; drop frames inside ffmpeg (`-vf fps=N`) and crop before handing pixels to Python; benchmark VideoToolbox before adopting it.

---

## Sources sought but not verified (not used as evidence)

- Twitch Terms of Service (<https://legal.twitch.com/en/legal/terms-of-service/>): the text is rendered client-side and could not be read. No clause is quoted anywhere in these documents.
- Apple `VNRecognizeTextRequest` documentation: page body not retrievable.
- OpenCV template-matching tutorial (HTTP 403) and the FFmpeg wiki hardware-acceleration page (bot wall).
- An Ateneo de Manila / DLSU PCSC paper on a Valorant broadcast data tool (<https://pcsc.dlsu.edu.ph/proceedings/main-conference/8.pdf>): host unreachable.
- Silva, Pappa, Chaimowicz, "Continuous Outcome Prediction of League of Legends Competitive Matches Using Recurrent Neural Networks" (SBGames 2018): could not be located, so it is omitted.
- PyTorch MPS and Core ML documentation: not reviewed.
- Official Valve patch notes (forums / Steam): not read; all patch facts come from [DLWiki] and [DLAPIBlog].
