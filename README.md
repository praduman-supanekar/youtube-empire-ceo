# Master Empire CEO

**A zero-cost, rule-governed AI supervisor for an 8-channel YouTube network. It watches, reports and heals what is safe to heal, and asks you before anything risky.**

![Python](https://img.shields.io/badge/python-3.11-blue)
![Cost](https://img.shields.io/badge/running%20cost-%E2%82%B90-brightgreen)
![Tests](https://img.shields.io/badge/unit%20tests-43%20passing-brightgreen)
![Visibility](https://img.shields.io/badge/repo-private-lightgrey)

---

## 🎯 Why this exists

Running eight channels by hand means checking eight dashboards every night, noticing a failed upload hours late, and guessing what works.

Master Empire CEO does that check for you at 10:00 PM IST. It verifies every channel published, measures growth, retries safe failures once, remembers lessons per channel, and sends **one consolidated Telegram report**. Anything with real risk is gated behind explicit owner approval levels.

It supervises the channels. It does not make videos itself and it does not promise views, subscribers or revenue.

## ✨ Key features

### Monitoring
- Nightly check of all channels via YouTube Data API v3: subscribers, total views, latest video, privacy status, 24 h deltas.
- Publishing verifier: flags a channel whose latest video is missing, not public, or older than its allowed window.
- **Analytics v2** (read-only): 28-day View %, average watch time, subscribers gained and Shorts-feed share per channel.
- Mobile-first dashboard generated to `docs/index.html`.

### Decisions
- Decision engine with confidence scores and a decision journal.
- AI Board consensus (5 seats), goal manager and niche momentum ranking.
- Decision simulator and controlled experiments (one change at a time, with minimum-sample checks).
- Per-channel memory plus a shared knowledge file of proven patterns.

### Safety
- Four permission levels, an emergency stop and a fail-closed governor.
- Tamper-evident, hash-chained audit trail.
- Secret redaction in reports, logs and prompts; prompt-injection sanitizer for untrusted text.
- Automated secret scanner and credential-rotation checker.

### Reliability
- One safe retry of failed channel runs through the GitHub API (idempotent, policy-gated).
- Automatic rollback to safe mode on serious incidents.
- Canary rollout controller, durable task queue with dead-letter queue.
- Backups with SHA-256 restore verification, composite health score.

### Intelligence
- Opportunity radar and outlier scan across the 8 niches.
- Content genome, audience psychology, fatigue predictor, video autopsy.
- Revenue / YPP readiness forecast (an estimate, not a guarantee).
- Provider router that keeps LLM calls on free providers.

## 🏗 Architecture

```mermaid
flowchart LR
  subgraph CF["Cloudflare Worker (external)"]
    CRON["Cron dispatcher"]
    WD["15-min failure watchdog"]
  end
  subgraph CH["8 channel bot repos"]
    BOT["Upload bots"]
  end
  subgraph CEO["CEO repo - nightly 10 PM IST"]
    MET["Collect metrics"]
    ANA["Analytics v2"]
    DEC["Decision engine"]
    REP["Telegram report"]
    DIR["ceo_directives.json"]
  end
  CRON --> BOT
  WD --> BOT
  BOT --> YT["YouTube"]
  YT --> MET
  MET --> DEC
  MET --> ANA
  DEC --> REP
  ANA --> REP
  DEC --> DIR
  DIR --> BOT
  REP --> OWNER["Owner on Telegram"]
```

- The Cloudflare dispatcher and watchdog live **outside this repository**.
- Analytics v2 currently **reports**; the decision engine still works from the Data API metrics. Wiring analytics into decisions is planned (see Roadmap).

## 📺 The 8 channels

| Channel | Niche | Cadence | Time (IST) |
|---|---|---|---|
| PanchamDocs | 3D stylized documentary Shorts | Daily | 6:15 PM |
| DoggoLogic | Comedy banter Shorts | Daily | 6:45 PM |
| MidnightPOV | Music-only POV Shorts | Daily | 7:15 PM |
| ThePancham | Psychological horror Shorts | Daily | 8:00 PM |
| Inside & Beyond | 3D science Shorts | Daily | 8:30 PM |
| FlickMind | Thriller recap Shorts | Daily | 9:00 PM |
| Roughly Smart | Long-form countdown (16:9) | Twice weekly | Wed/Sun 11:00 AM |
| BloxTwist | 3D blocky stories | On demand | n/a |

BloxTwist is optional in the nightly run: it is skipped when its token secret is empty.

## 🛡 Autonomy and safety model

Defined in `config/policy.json`. The governor **fails closed** (read-only) if the policy is unreadable or `emergency_stop` is on.

| Level | Who decides | Examples |
|---|---|---|
| 1 Autonomous | CEO | read analytics, generate reports, health check, one safe retry, decision journal |
| 2 Controlled | CEO, logged | update `ceo_directives`, open fix branch/PR, update channel memory |
| 3 Owner approval | You | merge code PR, multi-channel strategy change, add OAuth scope, enable new service |
| 4 Owner only | You | rotate/share secrets, delete repo/channel, paid plan, disable emergency stop |

- **Budget policy:** target cost is ₹0; paid services are never allowed without owner approval.
- **Approvals** (`approval_manager`): each approval is bound to the owner chat, the SHA-256 of the exact payload, a one-time nonce, and an expiry (24 h by default).
- **Emergency stop:** one flag in `config/feature_flags.json` halts autonomous actions.
- **Audit trail:** every action is appended to `data/audit_trail.jsonl` as a hash chain; integrity is verified every night.
- **Secret scanner:** scans the repo for leaked credentials and checks rotation age (90-day default, names only in `config/token_audit.json`).
- **Auto rollback:** on a SEV-1 incident, 3 or more failed channels, or a failed canary, it switches `auto_directives_enabled` and `self_coding_pr_enabled` off and records the event.
- **Monetization safety policy:** the "All-5-NO" standard (no identical structure, layout, visuals, mood or voice across recent videos) is defined in the policy and used as the rule for channel content.

## 💸 ₹0 stack

| Service | Used for | Free-tier note |
|---|---|---|
| GitHub Actions | Nightly run, tests | Unlimited minutes on public repos; limited monthly minutes on private |
| Cloudflare Workers | Cron dispatcher, watchdog | Daily free request allowance |
| Telegram Bot API | Reports to the owner | Free |
| Gemini | CEO analysis (primary) | Free tier with rate limits |
| Groq | LLM fallback | Free tier; limits can change |
| Edge-TTS | Channel voiceovers (channel repos) | Free |
| YouTube Data API v3 | Metrics | 10,000 units/day per Cloud project |
| YouTube Analytics API | Retention, growth | Free |

Free tiers change. Check each provider before depending on a limit.

## 🗺 Roadmap

| Phase | What | Status |
|---|---|---|
| 1 to 3 | Security, reliability, intelligence packs | Done |
| A | Analytics v2: View %, watch time, subs gained, traffic sources | Implemented, 14 tests (mocked API); live validation pending |
| B | Comment manager: rule-based spam hold, drafted replies, human approval | Draft: code present, no tests, approval workflow not in this repo |
| C | Learning loop: use analytics to update winning patterns and directives | Planned |
| Later | Auto A/B titles for long-form, scheduled weekly review | Planned |

Analytics rule of thumb: a channel needs at least 5 videos with 30+ views each before any "winner" or "weak" verdict is shown.

## 🚀 Setup

### 1. Google Cloud
1. Enable **YouTube Data API v3** and **YouTube Analytics API**.
2. Create an OAuth client and keep the app **In production** (a Testing app expires refresh tokens after 7 days).
3. For Analytics tokens use least privilege: `yt-analytics.readonly` plus `youtube.force-ssl` (needed for names and comment features). Avoid `youtube.upload` on these tokens.

### 2. Secrets (names only)
Add in **Settings → Secrets and variables → Actions** of the **private CEO repo**:

| Group | Secret names |
|---|---|
| AI and chat | `GEMINI_API_KEY`, `GROQ_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |
| YouTube app | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YT_API_KEY` |
| Data tokens | `YT_TOKEN_DOCS`, `YT_TOKEN_DOGGO`, `YT_TOKEN_POV`, `YT_TOKEN_HORROR`, `YT_TOKEN_SCIENCE`, `YT_TOKEN_FLICKMIND`, `YT_TOKEN_ROUGHLY`, `YT_TOKEN_BLOXTWIST` |
| Analytics tokens | `YTA_CLIENT_ID`, `YTA_CLIENT_SECRET`, `YTA_TOKEN_DOCS`, `YTA_TOKEN_DOGGO`, `YTA_TOKEN_POV`, `YTA_TOKEN_HORROR`, `YTA_TOKEN_SCIENCE`, `YTA_TOKEN_FLICKMIND`, `YTA_TOKEN_ROUGHLY`, `YTA_TOKEN_BLOXTWIST` |
| GitHub | `GH_PAT_PANCHAM2008` (single PAT with `repo`, `workflow`) |

Only channels whose `YTA_TOKEN_*` is set are included in Analytics v2. If `YTA_CLIENT_*` is unset, the `YOUTUBE_CLIENT_*` pair is tried.

### 3. Dry run
1. **Actions → Daily Empire CEO Report → Run workflow**, set `dry_run = true`.
2. Check the log: all channels `OK`, and `Analytics v2: status=ok` if configured.
3. Run again with `dry_run = false` to test Telegram delivery.

Schedule: `30 16 * * *` UTC, which is 10:00 PM IST.

## ⚙️ Configuration reference

`config/feature_flags.json`:

| Flag | Meaning |
|---|---|
| `emergency_stop` | Halts autonomous actions (fail-closed) |
| `auto_retry_enabled` | Allows one safe retry of a failed channel run |
| `auto_directives_enabled` | Lets the CEO push `ceo_directives.json` to channel repos |
| `decision_journal_enabled` | Records decisions with reasons |
| `secret_redaction_enabled` | Redacts secrets in logs and reports |
| `voice_commands_enabled` | Owner voice commands |
| `self_coding_pr_enabled` | Safe self-coding pull requests (off by default) |
| `competitor_tracker_enabled` | Public-data competitor scan (off by default) |
| `canary_rollout_enabled` | Staged rollout starting with one canary channel |
| `auto_rollback_enabled` | Automatic safe-mode rollback on incidents |
| `backup_verify_enabled` | Verify backups by checksum |
| `strict_zero_cost_cfo` | Enforce the ₹0 resource policy |
| `ai_board_enabled` | AI Board consensus |
| `opportunity_radar_enabled` | Niche opportunity and outlier radar |
| `controlled_experiments_enabled` | Controlled experiments |
| `analytics_v2_enabled` | Optional; defaults to on when absent |

Comment-manager flags (`comment_manager_enabled`, `comment_auto_hold_spam`, `comment_reply_drafts_enabled`) exist in the draft code only.

## 🧪 Testing

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The nightly workflow runs the full suite **before** the bot, so a failing test stops that night's report.

## 🔒 Security notes

- **Private CEO repo** holds all data, backups, audit trail and Analytics tokens.
- **Public channel repos** use encrypted Actions secrets only. Never commit tokens, `token.json`, `client_secret*.json` or `.env`.
- Keep only the tokens each repo needs. Analytics tokens belong in the CEO repo, not in channel repos.
- Never print tokens in logs. Redaction catches common key formats, but not every encoding.
- Public repos expose their full git history. Run a history scan (for example gitleaks) before and after making a repo public, and rotate anything found. Deleting a file is not enough.
- Review workflow triggers: avoid `pull_request_target` and `issue_comment` on public repos.

## 🧯 Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `[WARN] Telegram secrets missing` | Bot token or chat ID not set | Add both secrets |
| Channel shows "secret empty" | `YT_TOKEN_*` missing | Add the refresh token |
| `OAuth Error (400/401)` | Revoked or wrong refresh token or client | Reissue the token with the matching client |
| `forbidden: accessNotConfigured` | Analytics API not enabled | Enable it in Google Cloud |
| `forbidden: insufficientPermissions` | Token lacks scope | Reissue with the required scopes |
| `oauth_failed ... invalid_grant` | Bad or expired Analytics token | Reissue; keep the app in production |
| "🧪 डेटा कमी" | Fewer than 5 qualifying videos | Wait; normal for new channels |
| Run stops before the report | A unit test failed | Read the test step log and fix |
| Push step fails | Missing write permission | Keep `contents: write` in the workflow |

## 📄 License

MIT (add a `LICENSE` file if the repository does not have one).

## 🇮🇳 मराठी सारांश

**Master Empire CEO** हा तुमच्या 8 YouTube चॅनेलवर रोज रात्री 10 वाजता लक्ष ठेवणारा, पूर्णपणे ₹0 मध्ये चालणारा सुपरवायझर आहे.

तो प्रत्येक चॅनेलचा अपलोड, व्ह्यूज आणि subs तपासतो, सुरक्षित अपयश एकदा आपोआप पुन्हा चालवतो, आणि एकच Telegram रिपोर्ट पाठवतो.

धोकादायक बदल फक्त तुमच्या परवानगीनेच होतात (लेव्हल 3 आणि 4), आणि `emergency_stop` ने सगळं एकदम थांबवता येतं.

Analytics v2 मुळे View%, watch time आणि Shorts फीडचा वाटा दिसतो. कमेंट मॅनेजर अजून मसुदा आहे आणि लर्निंग लूप नियोजित आहे.

हा सिस्टीम चॅनेल सांभाळतो, पण व्ह्यूज, subs किंवा कमाईची कोणतीही हमी देत नाही.
