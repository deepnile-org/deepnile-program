# DeepNile: problems that reach us by themselves: specification (draft 1, 25 Nov 2026)

Written 25 Nov 2026 (about 01:55 by the PC's clock), before any code, on the founder's words of 25 Nov 01:40 to 01:50:
«صفحة خاصة بينا ... ونربطها بردو بالبرنامج لو حصل اي مشاكل او اعطال توصل عليها علي طول ... بحيث نحل المشاكل اول بأول قبل
حتى ما حد يبلغنا», then «في موقع من ال3 فيه قسم خاص بالمشاكل المفتوحة والمحلوله بردو نقدر نغير حالته من اللوحة دي», then
«صفحة بتعرض المشاكل كلها مش الى في الاخر بس وحالة كل مشكلة», and, asked how a fallen program reports: «(أ) لوحده ومعاه
زرار» (it sends by itself; the owner is told at the first run and has a switch). The site map already holds the public
half's place: deepnile.net/status, with the history of problems (sites\site-map.md, the .net table and section 9).

Two halves, one message between them. **Part A, the program** (the program's session builds it: the engine, the
frame, the first run and Settings). **Part B, the server** (the sites' session builds it: the address that takes
reports, the register, the founder's dashboard, the public page on deepnile.net). This file is the contract for both;
a change to the message (section 3) is made here first.

## ملخص بالعربي
- **الهدف:** أي مشكلة تحصل في البرنامج عند أي حد، أو في السيرفرات، أو في المواقع، أو في البناء على GitHub، توصلنا لوحدها
  على طول، فنصلحها قبل ما حد يبلّغ.
- **من البرنامج:** لما جزء منه يقع أو يقف أو يعلّق، البرنامج يكتب تقرير صغير ويبعته لوحده: النسخة، ونوع ويندوز، والجزء،
  ورقم الغلطة، واليوم. مفيش فيه أبدًا كلام المستخدم، ولا ملفاته، ولا هويته، ولا مسار على جهازه، ولا عنوانه. بيتقاله ده في
  أول تشغيل، وعنده زرار يقفله في الإعدادات، ويقدر يشوف كل تقرير اتبعت بالحرف.
- **التقرير الواحد:** نفس المشكلة من نفس الجهاز بتتبعت مرة واحدة في اليوم مع عددها، فعدد التقارير في اليوم هو عدد الأجهزة
  اللي شافتها، من غير ما يبقى للجهاز رقم يتعرف بيه.
- **عندنا:** سجل واحد للمشاكل. كل مشكلة ليها حالة: جديدة، اتأكدت، بنصلحها، اتصلحت (في نسخة كذا)، اتقفلت. ولوحة خاصة بيك
  بتوصلها المشاكل الجديدة الأول، ومنها تغيّر الحالة وتقرر تتنشر ولا لأ.
- **للناس:** صفحة على deepnile.net/status فيها كل المشاكل المنشورة، المفتوحة والمحلولة، وحالة كل واحدة، وصفحة لكل مشكلة.
- **قواعد مبتتكسرش:** مفيش حاجة بتخرج من الجهاز والزرار مقفول؛ ومفيش حاجة بتخرج قبل ما الشخص يتقاله؛ التقرير عمره ما
  يوقف أو يبطّأ الشغل؛ السيرفر مبيحفظش عنوان أي حد؛ وأي تقرير جاي من جهاز عمره ما بيتنشر لوحده، النشر بإيدك بس.

## 1. Words
- **A fault:** something on a device that went wrong without the owner asking for it (section 2's list).
- **A report:** one fault's note, as sent (section 3). **A signature:** what makes two reports the same fault: the
  kind, the part, the code and the engine's version, hashed.
- **A problem:** an entry of the register (Part B): one or more signatures, or one monitor's alert, with a state.

## 2. Part A: what the program reports (the faults)
Each fault has a kind and a part from a closed list, and a code that is a number or a word from a closed list. No
free text ever goes into a report: a fault whose only description is text (an error message, a path) is reported by
its code alone.

| kind | part | code | when |
|---|---|---|---|
| `engine.unclean` | `engine` | `start` | the engine starts and finds its last run did not stop cleanly (state.json's `clean_stop` false) |
| `child.crash_loop` | a child's name from the children's file (`member`, `head`, ...) | the last exit code, decimal | five starts in ten minutes, the child stopped for 30 minutes (R5) |
| `child.hung` | the child's name | `check` | three failed checks, stopped and started again (R2) |
| `engine.degraded` | `children` / `history` | `file` / `key_lost` (the pairs: the table below) | the children's file did not read; the history key is lost while conversations exist (never `g_what`'s text) |
| `history.damaged` | `history` | `set_aside` | a conversation's file is set aside as damaged (section 34) |
| `frame.webview` | `frame` | WebView2's process-failed kind, decimal | the window's web view lost a process (the frame tells the engine) |
| `frame.unclean` | `frame` | `start` | the frame starts and finds its last run did not end cleanly |
| `update.rolled_back` | `program` | `selftest` / `crashes` | an update the program installed and then took back by itself: its selftest failed, or three crashes within 10 minutes (program-spec 42.4b) |
| `page.unknown_why` | `pair` | `home` / `new` (the pairing's side) | a pairing's screen (program-spec 95) was given a `why` it has no words for and showed "something else went wrong". The word itself is never sent (PR-I3): only that it happened, and on which side (added 4 Dec, round P91, open item E.20 (e)) |
| `update.pkg_refused` | `index` / `install` | the refusal's word (`other` for any word outside the list) | a system package (program-spec 99) that DeepNile's archive offered or tried to install, which the release keys did not vouch for: the archive or a mirror served bytes the release keys never signed. Once for each record the package's check left; never for `cannot_ask` (the network's, not a fault) (added 6 Dec, round P129, program-spec 128.6) |

A child's name is reported only if it is one of the names the program's own children's file uses; any other name is
sent as `other`. **The exact table** (the engine's, `tools\engine\reports.inc`; the server checks the same pairs, the
sites' session's points 1 to 3 of 25 Nov): each kind with its parts and its code's form, nothing else accepted.

| kind | parts | code |
|---|---|---|
| `engine.unclean` | `engine` | `start` |
| `child.crash_loop` | `member`, `head`, `link`, `runner`, `other` | a decimal 0 to 4294967295, no leading zero |
| `child.hung` | `member`, `head`, `link`, `runner`, `other` | `check` |
| `engine.degraded` | `children` | `file` |
| `engine.degraded` | `history` | `key_lost` |
| `history.damaged` | `history` | `set_aside` |
| `frame.webview` | `frame` | a decimal 0 to 4294967295, no leading zero (WebView2's process-failed kind) |
| `frame.unclean` | `frame` | `start` |
| `update.rolled_back` | `program` | `selftest` / `crashes` (added 25 Nov, program-spec 42.4b: an update the program took back) |
| `page.unknown_why` | `pair` | `home` / `new` (added 4 Dec, round P91, program-spec 95.7: a pairing screen's unknown `why`) |
| `update.pkg_refused` | `index` / `install` | `no_target` / `length` / `hash` / `halted` / `log_missing` / `bad_version` / `not_found` / `other` (added 6 Dec, round P129, program-spec 128.6: a system package the release keys did not vouch for, where it was refused) |

A new kind, part or word is added here first, then to both sides. Until the server's table has it, its reports are
counted bad and not stored (section 3: each report is judged on its own), as Linux's `os` before open item E.11. Not reported (named gaps): the installer's own failures (it runs before the
owner has been told, PR-I2: those reach us through people, the community's Help); the network's programs' inner errors
(they are the network's; when the network gives the engine a code, it joins this table).

## 3. The message (A to B)
`POST https://deepnile.net/r/v1`, and when that gives no answer at all, the same body at once to
`POST https://deepnile.com/r/v1` (the same service on the other domain; both fixed in the build). Found by section 9.4's
test, 25 Nov 03:30: from the lab's home line deepnile.net does not answer at all (its provider has no route to the
Cloudflare addresses .net uses, while .com's answer), so every member on such a provider would lose every report. Only
no answer moves a try to the second address (a timeout, no route, TLS refused): any HTTP answer from the first is final
for that try. A timeout does not prove the body did not arrive: the first may have stored it and its answer been lost,
and then the second counts it again (the sites' session, 25 Nov): the same accepted overcount as a lost `204` on one
address (section 7). Since round P34 (program-spec 42.1's rules 1 and 2, 26 Nov: such lines drop .net's addresses
without a word, so the connect hangs): 5 seconds to find the name and 5 to connect, 15 for each send and read; and the
address that answered last is tried first at the next try (in memory; a restart starts with .net). Body JSON,
`Content-Type: application/json`, at most 8 KiB:

```
{"v":1,"reports":[{"sig":"<16 hex>","kind":"child.crash_loop","part":"member","code":"3221225477","n":3,
  "day":"2026-11-25","program":"0.1.10","engine":"0.1.8","os":"windows 10.0.26200","arch":"x64","lang":"ar"}]}
```
- `sig` = the first 16 hex of BLAKE2b-256 over `kind|part|code|engine` (the server computes it again and refuses a
  mismatch). `n` = how many times the fault happened that day on that device (1 to 1000, more is sent as 1000). `day` =
  the device's date (no time of day). `program` and `engine` are `x.y.z`, each part `0` or 1 to 4 digits with no leading
zero (the engine sends `0.0.0` for anything else, and on a build that was not installed; the server never uses `0.0.0`
for "came back"); `os` is `windows <a>.<b>.<c>`; on Linux `linux <a>.<b>.<c>` (the kernel's numbers; the program's
  M5a, 26 Nov; the status service takes it since 4 Dec, status 0.4.0, open item E.11); on macOS `macos <a>.<b>.<c>`
  (the system's product version, kern.osproductversion, a missing third part 0: "26.6" gives `macos 26.6.0`; the
  engine sends it since 1 Dec, os_mac.inc's os_report; named here 4 Dec, and the status service takes it since 4 Dec,
  status 0.4.1);
  `arch` is `x64` or `arm64`; `lang` is the program's language, `en` or `ar`. Nothing else: no device or owner id, no
  install id, no time, no path, no name, no address, no text.
- At most 20 reports in one body. **Each report is judged on its own** (the sites' session's point 2): a sound body
  (JSON, `v` 1, 1 to 20 reports, at most 8 KiB) is answered `204`, its good reports stored and its bad ones only
  counted; `400` only for a body that is not sound. Either way the device forgets what it sent (it could not mend a bad
  report). `429` or `5xx` or no answer: kept and tried later; a `429` may carry `Retry-After` in seconds, which the
  device honours, never waiting less than its own backoff.

## 4. Part A: on the device
- **The switch:** the preference `reports`, on unless the owner turns it off. The first run's last step ("This computer
  is ready", program-spec 29) shows it, and nothing is queued or sent before the first run is finished (the first step,
  with the share question and the agreement, had no room left in the one small window the installer and the first run
  share; found 25 Nov when its pictures were taken): "When something goes wrong, DeepNile sends us a short note:
  which part, the error's number, the version and your system. Never your words, your files or who you are." ("your
  system" since 6 Dec, round P130: "your Windows" was shown on Linux and the Mac too) with the
  switch and "See an example"; the switch writes `prefs.set {"reports"}` (`legal.agree` also takes `"reports"`, for a
  client that asks there). Settings has the same switch and "See what was sent".
- **The queue:** a fault becomes a line of `reports.jsonl` in the data folder (one JSON a line, written whole, a cut last
  line dropped). One line per signature per day: a second fault of the same signature that day raises its `n`. At most
  20 signatures a day; at most 100 lines; the oldest goes first; a line older than 7 days is dropped.
- **Sending:** WinHTTP (Windows' own; no library added), TLS with Windows' certificate check, the system's proxy, a
  15 s limit an address (section 3: the second only after no answer from the first). Tried a minute after the engine is READY, then once an hour with up to 10 minutes of chance added, and
  after a `429`, `5xx` or no answer every 2, 4, 8 hours to 24 at most. On `204` the lines are moved to
  `reports-sent.jsonl` (the last 20 kept, for "See what was sent"). A send runs on its own thread, never on the work's.
- **Ops:** `reports.get` -> `{"on":bool,"queued":[...],"sent":[...]}` (the exact reports, as they are or were sent);
  `prefs.set {"reports":bool}`: off empties the queue at once and cancels a send under way; `report.note
  {"kind":"frame.webview","code":n}` and `{"kind":"frame.unclean"}`: the frame's two faults; `{"kind":"page.unknown_why",
  "part":"pair","code":"home"|"new"}`: the page's one (round P91). Any other kind, part or code is refused,
  `bad_request`.
- **Test mode:** with `--test` the engine takes `--report-url http://127.0.0.1:<port>/...` and `--report-url2` for the
  second address (plain HTTP to the loopback only) and the time scale applies to the hour and the backoff; `reports.kick` (refused without `--test`) tries a
  send at once, so a suite need not wait the hour. With `--test` and no `--report-url` nothing is sent at all (a test
  never reaches the real address). Without `--test` the address is the build's and cannot be changed.

## 5. Part B: on the server
- **Taking reports:** the body checked field by field (section 3's forms; `day` within 8 days of the server's date; the
  signature computed again); a refused report is counted, never stored. **No sender's address is kept anywhere:** no
  access log line for this path (nginx `access_log off` there; Cloudflare's own analytics stay as they are, counts only),
  no store; a limit of 60 bodies an hour per address held in memory only and forgotten after the hour.
- **The register:** per signature, a count per day (reports a day = devices a day), the versions and systems seen, the
  first and last day. A problem is grouped by `kind|part|code` across versions (the signature holds the engine's version,
  so the same fault on a new engine has a new signature, which joins its problem; the sites' session's point 3). A
  `kind|part|code` seen for the first time makes a problem in the state `new`, private. **Problems:**
  `{id, area (program, network, site, community, build), title and text in English and Arabic, state, public, signatures,
  fixed_in, history (each change: time, from, to, a note)}`.
- **States:** `new` -> `confirmed` -> `fixing` -> `fixed` (with the version or "deployed") -> `closed`; from any of the
  first four: `not_a_problem` or `duplicate` (of another problem). `fixed_in` is the program's version (what people see),
  compared with a report's `program`. A `fixed` or `closed` problem whose `kind|part|code` comes back from a `program` at or
  after `fixed_in` goes back to `confirmed` by itself, marked "came back". Every other change is the
  founder's, from the dashboard.
- **Other sources:** the sites' monitor (mt-apps-server's `deepnile-sites`) and the community's health file raise or
  update a problem (area site or community; one per check); a failed GitHub build on `main` of a repository of
  deepnile-org raises a private problem (area build), read through GitHub's API with a read-only token.
- **The dashboard (private):** behind the founder's own sign-in (Cloudflare Access or what the sites' session finds
  right); new problems first, by devices a day; each problem's signatures, counts and versions; buttons for every state,
  the texts, publish and unpublish, merge. He is told at once (his phone and e-mail, as the community's urgent ones,
  site-map 9) when a signature passes 3 devices in a day, a monitor sees a public service down for 5 minutes, or a
  `fixed` problem comes back.
- **The public page:** deepnile.net/status (site-map's Status): the network's state and, under it, **every published
  problem, old and new**, newest first, with a filter (open / solved / all) and each one's state as a coloured word; each
  problem has its page (what happened, who was affected, its history of states, the version that fixed it, and after it
  is solved a link to its review in the Lab); a feed `status/problems.json` of the same. In English and Arabic.
- **Publishing:** a problem from devices' reports is published only by the founder's click. An outage a monitor sees on
  a public service (a site, the community) is published by itself after 5 minutes as `confirmed` ("we are looking into
  it"), since the public sees it anyway; when the monitor sees it answer again, the server sets it `fixed` with `fixed_in`
  `recovered` and a public line "answering again since HH:MM UTC" (the sites' session, 25 Nov), so the page does not say
  "we are looking into it" all night after the site came back. Everything that comes from devices stays the founder's
  click.

## 6. Invariants
- **PR-I1** nothing leaves a device while its switch is off; turning it off empties the queue at once.
- **PR-I2** nothing is queued or leaves a device before its owner has finished the first run, whose last step shows the
  switch.
- **PR-I3** every field of a report is a version, a number, a day, a hash, or a word of a closed list; no text, path,
  name, address, key or id of a device or an owner (checked by the engine before a line is queued and by the server
  again).
- **PR-I4** one report per signature per device per day at most, and 20 signatures a day at most.
- **PR-I5** a report never stops or slows the work: its own thread, its own limits, its failures only logged on the
  device (decision 96: integrity never blocks).
- **PR-I6** the server keeps no address of a sender.
- **PR-I7** nothing a device sends is published by itself.
- **PR-I8** the address reports go to is fixed in the build, HTTPS with Windows' certificate check; only `--test` changes
  it, and then only to the loopback.

## 7. Failure cases
No internet, the server down, a `429` or `5xx`: kept, tried later, dropped after 7 days. The first address
unreachable from the member's provider: the second one takes the body in the same try (section 3); both unreachable:
kept, as no internet. Overcounts accepted: a `204` lost on the way back (the body sent again later), and a first address that
stored the body but whose answer never came (the second counts it again); both rare, and a count of devices a day
stays an upper bound, never an undercount. A `400`: dropped. A TLS
failure: as no answer (a captive portal's page is never taken for an answer). A wrong clock on the device: its `day`
falls outside the server's 8 days and the report is refused (accepted loss). The disk full: the line is not written,
the fault only logged. `reports.jsonl` damaged: set aside as `reports.jsonl.bad`, a new one started. A fault in a loop
(a child dying each second): one line, `n` counting, never more. The switch turned off during a send: the send is
cancelled; a body already on the wire may still arrive (said in the switch's "See an example"). Two engines never run
on one data folder (the lock, EN17), so the queue has one writer.

## 8. Tests
**Part A** (`tools\engine\test\test_reports.py`, with a fake server on the loopback):
PR1 a fake child's crash loop gives one queued report with exactly section 3's fields, sent, `204`, the queue empty
and the report under "sent"; PR2 the switch off: the engine opens no connection to the fake server and its queue is
empty, then on again: a new fault is sent; PR3 before `legal.agree`, and after it until the first run is finished, a
fault queues nothing; PR4 the same fault fifty
times: one report, `n` 50; twenty-five faults: twenty reports; PR5 the server answers `500`, then `429`, then nothing:
kept and tried with backoff; `400`: dropped; seven days (scaled): dropped; PR6 a data folder whose path holds a user's
name and Arabic letters, an owner and a conversation: no byte of the path, the name, the owner key, the conversation's
words or the device key appears in any report or in the fake server's received bodies; PR7 the engine killed, then
started: `engine.unclean` queued; PR8 a fake server that never answers: the engine's ops answer in their normal time
while the send waits its 15 s; PR9 `report.note` with any other kind: `bad_request`; PR12 the first address unreachable: the second takes the body
in the same try; the first answering `500`: the second is not tried; PR13 (P34) the first address closing every
connection without a word: the first try asks it once and the second takes the body, the next try goes to the second
only; PR14 (P91) `report.note` with `page.unknown_why`, part `pair` and code `home`, then `new`: one report each of
exactly those words, sent as any other; a part other than `pair`, a code other than `home` or `new` (a `why`'s own word
among them) or no part: `bad_request`, nothing queued. Plus the first run's and Settings'
switch in their suites (FR, MW).
**Part B** (the sites' session's suite): every malformed field refused; a signature mismatch refused; no address in any
file or log after a hundred bodies; the limit per address; grouping by signature and counting by day; the state table
(every allowed change and every refused one); "came back"; nothing from devices published without the action; the
public page lists every published problem, old and new, in both languages.

## 9. Order of work
1. This file (both halves agree on section 3 first).
2. Part A, round P17 (the engine's queue, sender and ops; the frame's two notes; the switch in the first run and
   Settings), against the fake server. It sends nothing for real until Part B's address answers.
3. Part B, by the sites' session, against this file.
4. Together: one real report from a test install to the real address, seen in the dashboard, published by hand, seen on
   deepnile.net/status, then unpublished.

## 10. As built: part A (25 Nov, round P17)
`dn-engine-p17.exe` (0.1.9) with `tools\engine\reports.inc`; `dn-shell-p17.exe` (0.1.11); the first run's last step
("ready"; first drawn on the first step, where it pushed "Agree and start" below the small window's edge) and Settings in `tools\app\ui`; the installer writes `release.txt` (the `program` field) beside the engine. Tests:
`test_reports.py` PR1-PR10 (PR10: a test engine without `--report-url` sends nowhere), SH20 (`frame.unclean`), SH21 (the
page's process crashed through the test port: `frame.webview` code 1 noted and the page loaded again), FR20 (the
switch on the ready step, on by default, nothing on before Open DeepNile finishes the first run, off staying off, Open
in view in both languages), MW13 (Settings: the switch and
the exact reports waiting; off empties them). Found on the way, before any run: a fault already sent that day could be
queued again, and one counted again during its send was kept (both broke "reports a day = devices a day", PR-I4: now
sent once a day, the rest only counted on the device). Found by the runs: the ops had to be added to the engine's list
of known ops; WinHTTP's numeric read of `Retry-After` gave nothing (PR5's first run, as predicted at risk): read as text
now. Also added on the way: the frame loads the page again when its process exits or stops answering (it showed a
blank page before). Then round P18 (`dn-engine-p18.exe`, 0.1.10): a version sent only in the server's form (PR11), and the
second address (PR12). Section 9.4 done 25 Nov 03:36 with the founder's yes: a real install of "DeepNile Test" 0.1.0
on his PC queued one `frame.unclean`, found deepnile.net unreachable from his line, sent it to deepnile.com in the same
try, 78 s after its engine started; the install and its data then removed.
