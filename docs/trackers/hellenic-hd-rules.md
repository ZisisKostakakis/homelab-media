# HELLENIC HD: Tracker Rules (English translation)

English translation of the tracker's Greek rules page. Saved 2026-12-06.
If this copy and the site disagree, the site wins.

Using HELLENIC HD without learning the rules can get your account terminated.
The tracker has **ratio and seeding requirements**. The best way to protect your
account is to read the rules carefully and always act in good faith, with respect
for the community.

---

## Stack-relevant summary (TL;DR)

| Rule | Value |
|---|---|
| Minimum ratio to keep downloading | **0.4** |
| Minimum seed time per torrent | **3 days (72 h)**, whatever your ratio |
| Seed time starts counting | Only once the torrent is **100%** complete |
| HnR grace threshold | Downloaded **< 10%** of a torrent is not an HnR |
| Freeleech | Seeding rules **still apply** |
| Offline > 3 days with < 3 days seeded | Automated warning: resume within 2 days |
| Offline > 5 days with < 3 days seeded | **Hit and Run warning** |
| HnR warning lifetime | 30 days, or cleared by seeding that torrent 3 days. History is permanent |
| Active HnR warnings 1–9 | No penalty |
| Active HnR warnings ≥ 10 | Downloading **and** requests disabled automatically |
| Your own fulfilled requests | Must download and seed for **2 weeks** |
| Client tampering / faked stats | Strictly forbidden |
| Sharing .torrent files publicly | Forbidden |
| "NO GREEK SUBS" label | Some movies/series have English subs only, flagged with a red box |

Implications for the automation (qBittorrent / Cleanuparr / *arr):
- Torrents from this tracker must not be removed before 72 h of seeding *after completion*.
  Sonarr/Radarr seed-goal settings and Cleanuparr's removal rules must respect that.
- Partial downloads are discouraged, because seed time only starts at 100%.
- Stall, slow and failed-import cleanup that deletes a torrent past the 10% mark still counts as an HnR.
- Long outages matter. The box being offline for more than 5 days can produce HnR warnings
  (see the host-patching and away-for-weeks notes).

---

## General rules

1. Administrators enforce the rules. Do not ignore direct instructions from staff. Breaking
   this can lead to a warning and, in serious cases, a ban from the site.
2. Appeals against staff decisions go through a helpdesk ticket. Decisions on appeal are final.
3. Don't try to be an "unofficial moderator". Let staff do their job. If you see a user or file
   breaking the rules, report it privately to staff.
4. Defaming the site, or insulting or attacking staff, results in a warning or an immediate ban.
5. Trading or selling invites or accounts is forbidden. Any such action leads to a permanent ban.
6. One account per person, for life. If you create multiple accounts, all of them will be banned,
   and the person who invited you (or whom you invited) may also be punished.
7. Revealing, or threatening to reveal, other users' personal information is strictly forbidden,
   for any reason.
8. Selling, trading, giving away or sharing your account is forbidden. If you no longer want your
   account, just stop logging in and seeding, and it will be deleted automatically within 60 days.
9. All forms of cheating are forbidden. Altering the data sent to the tracker by modifying your
   torrent client is strictly forbidden.
10. Searching for, sharing, exploiting or discussing vulnerabilities or bugs in the site is
    strictly forbidden.
11. Critical security vulnerabilities must be reported privately and directly to staff through
    the helpdesk. You won't be punished for responsible disclosure. You will be rewarded according
    to how serious the problem is.

## Torrent categories

- The categories the tracker hosts are listed next to the search bar on the torrents page.
- **NOTE:** The tracker also hosts movies and series that do **not** have Greek subtitles but
  must have English ones. Every torrent uploaded to those two categories carries a
  **"NO GREEK SUBS"** label in bold red text inside a red box.

## Seeding requirements

- This is a shared space. When you download files, you are required to seed them.
- You must keep your ratio at **0.4 or higher** to keep downloading.
- Check whether there are other seeders before removing a torrent from your client.
- Every torrent requires a minimum seeding time of **3 days**, whatever your ratio.
- Seeding time only starts once you have **100%** of the torrent. For this reason, partial
  downloads are not recommended.
- There is a **10% grace margin** before the seeding requirements apply: if you have downloaded
  less than 10% of a torrent, it is not counted as a Hit and Run (HnR).
- The seeding rules also apply to **freeleech** torrents.

## Hit and Run warnings

- If you haven't completed the 3-day minimum seed and have been offline for more than 3 days,
  you'll receive an automated warning message. It tells you that if you don't resume seeding
  within 2 days, it will count as a Hit and Run.
- If you stay offline for more than 5 days without completing the 3 days of seeding, you'll
  receive a Hit and Run warning.
- A Hit and Run warning stays active for 30 days, but the warning history is permanent.
- After 30 days the warning expires automatically. It also expires if the torrent it concerns
  is seeded for 3 days.
- Expired warnings remain as permanent records on your account.
- With up to **9** active HnR warnings, no penalty is applied.
- With **10 or more** active HnR warnings, downloading and making requests are disabled
  automatically.
- Any help with Hit and Runs is at the discretion of staff.

## Reseed requests

- Only request a reseed for torrents that are "dead", meaning no seeding activity for at least
  3 days.
- Exception: you may request a reseed on a torrent with only 1 seeder, but only if you can't
  connect to that seeder or the seeder is extremely slow.
- To establish this, you must have been leeching the torrent for at least 3 days.
- Abusing reseed requests leads to a warning or, in serious cases, permanent sanctions on your
  account.

## Upload requests

- Before making a request, search the site carefully to make sure the torrent you want doesn't
  already exist.
- Learn the upload rules well before making a request. If what you request isn't allowed on the
  tracker, your request will be deleted and you'll lose the points you put up.
- One title per request.
- For a series, you must request a full season or complete pack. You may request a single
  episode only if the series is currently airing.
- You may request a specific release, as long as you explain why. Valid reasons include quality,
  size, source and extra audio tracks. Invalid reasons include, among others, requesting a
  release from another tracker so you don't spend buffer there, or requesting a release you
  uploaded to another tracker so you can earn buffer here.
- Filling requests takes effort, so you must download and seed the torrent from your request for
  at least **2 weeks**. If you don't, you'll lose the right to make requests.
- If your request is filled, you must approve or reject it within 14 days. If you don't, staff
  may approve it automatically.
- Don't post links to other pages, and don't name a tracker you want the release to come from.
- Be specific in your description: version, source and file type. If your description is vague
  and someone uploads something that technically matches it, you'll lose your points even if it
  isn't what you actually wanted.
- If you "claim" a request, you have 7 days to upload it. If you don't, the request goes back to
  "unfilled".
- Abusing the claim system will be punished.

## Invites

- Trading, selling or buying invites is strictly forbidden.
- Don't give invites on invite-trading sites or in other public places. Only staff and certain
  authorised members may offer invites in bulk on other sites.
- Don't invite yourself with another account. It will be detected and all your accounts banned.
- Remember: you are solely responsible for the people you invite. If an invitee breaks serious
  rules (trading or selling accounts, ratio cheating, exploiting holes or bugs in the system),
  you'll be banned along with them.
- The same applies in reverse: if the person who invited you breaks serious rules, you'll be
  banned along with them.
- If you're reading this and have already broken the invite rules, contact staff immediately
  through a helpdesk ticket, before they find you.
- Only invite people you know or trust.
- Invites are a privilege, and access to them can be withdrawn at any time by staff decision.

## Code of conduct

- Don't ask for points or invites for any tracker, this one included.
- Vulgar language is forbidden.
- Spam is forbidden.
- Don't post links to other trackers.
- Don't post links to content that isn't on the site.
- Referral links are allowed only in private messages. Mass-sending them to users is strictly
  forbidden.
- Don't share the site's .torrent files publicly or on other sites.
- Racist, sexist, homophobic and similar comments are not tolerated.
- All members must be treated with dignity and respect.
- For your own safety, don't share personal details such as email, PID, location, social media
  or accounts.
- Selling content obtained from the tracker is forbidden. If you download from the site and
  resell it for profit, your account will be banned.

**Note:** Some of these rules are enforced more strictly than others, and some work as
guidelines. What matters most is to use common sense and always act in good faith. Don't try to
"test" which rules are enforced strictly and which aren't. Staff have the final say on applying
the rules and may act at their discretion, whether or not there is a precedent.

## Forums, comments on uploads and requests

- Uploaders and releasers are encouraged when users show appreciation for the effort, time or
  money they spent.
- A quick comment or a simple "thank you" is enough.
- Don't abuse your ability to comment.
- Keep comments to the specific upload, request or topic.
- Criticism must be respectful and polite. Arguments and feuds won't be tolerated.
- If you have nothing useful to say, or struggle to say it nicely, don't comment at all.
