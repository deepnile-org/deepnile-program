# DeepNile: the program's design system: specification (draft 1, 24 Nov 2026; plan 10's round 10.1)

Written 24 Nov 2026 (02:43 by the PC's clock) after the founder saw the first look
(downloads\program\design-system-v1.html, shown to him as a private page) and said «أيوه، كمّل». It writes down what
that page shows, so that whoever builds the kit (plan 10.1's tools\app\ui\kit) builds exactly this. Read first:
downloads\sites\DESIGN-METHOD.md (the sites' method, which this system takes whole), brand\README.md,
docs\program-design-study.md (the principles DS-1 to DS-20), docs\plans\10a-program-parts.md part K (the founder's
bar). How the work is split is the method's: the planning model designs and writes every word; the building model
builds exactly that; the founder reviews. A gap is reported, never filled.

## ملخص بالعربي
- ده نظام تصميم البرنامج مكتوب: الألوان، والخطوط، والأشكال، والحركة، والمكوّنات، بعد ما شفت أول شكل ووافقت على
  الاتجاه.
- هو نفس طريقة المواقع بالظبط (Cairo وOpen Sans، والحلقة والتمريرة، وقواعد الكتابة)، ومعاها حاجة واحدة زيادة: وضع
  ليلي كامل متصمم لوحده مش مقلوب من النهاري.
- القاعدة: كل شكل في البرنامج حلقة، وكل حركة تمريرة. الزرار حلقة، وخانة الكتابة حلقة، والمقياس حلقة، والسلسلة اللي
  بترد عليك مرسومة بنفس نِسب العلامة.
- لسه مش فيه: الأيقونات، وكل الشاشات، والمثبّت. دول الخطوات الجاية (10.2 و10.3).

## 1. What it takes from the sites, and the one thing it adds
- **Taken whole:** the idea (the link and the pass), the brand's rules, the colour tokens, the type, the two radii,
  the eight named moves and their rules, the writing rules, the right-to-left rules, "every figure says how fresh it
  is" (the method's sections 1 to 9).
- **Added: a night theme.** The sites commit to one light look. A program a person sits in for hours gets a night
  theme designed as an equal: its own grounds and its own brand colour (light lapis: "plain lapis sinks into
  black", brand\README.md), never the day theme inverted. The choice is three-way: day, night, as the system.
- **Different on purpose: density.** A program is used, not read once. Its running text is 15 px (the sites: 17),
  a conversation's 16 px, and its bands are panes.

## 2. Colour
One brand colour, in large fields. State colours mark state only, and a state always has words and a shape too.
Green means a computer is answering or online, everywhere (the founder, 23 Nov, for the sites).

| Token | Day | Night | Use |
|---|---|---|---|
| `--ground` | `#FFFFFF` | `#0E1116` | the conversation, a panel on a second ground |
| `--ground-2` | `#F4F6FB` | `#181D28` | the side list, a band, a card on the ground |
| `--ground-3` | `#E9EDFA` | `#222938` | fields, tracks, a chosen row, a chip |
| `--text` | `#15181D` | `#FFFFFF` | text |
| `--text-2` | `#4B5367` | `#A9B1C4` | second text |
| `--text-3` | `#7B8498` | `#7C869C` | hints only, never text that carries meaning |
| `--brand` | `#2340B0` | `#7F96FF` | links (the shape), main buttons, the chosen thing |
| `--on-brand` | `#FFFFFF` | `#0E1116` | text on the brand colour |
| `--pass` | `#9DB0FF` | `#FFFFFF` | the bright stretch of a pass |
| `--rule` | `#DFE3EE` | `#262D3B` | the few rules we draw |
| `--ok` | `#1E8E5A` | `#4DBF8D` | answering, online |
| `--warn` | `#B26A10` | `#E3A94B` | slow, at risk |
| `--bad` | `#C7372F` | `#EF6C62` | not answering, a removal |
| `--off` | `#B4BBCB` | `#5A6478` | in the network and not online; an empty switch |

- New here, beside the sites' tokens: `--ground-3` at night (`#222938`), `--text-3` at night (`#7C869C`), `--rule`
  at night (`#262D3B`), `--off` at night (`#5A6478`), `--pass` (both). Each leans toward the lapis, none is a pure
  grey.
- Contrast (computed 24 Nov; the first look's page works the same figures out by itself): text on ground 17.8 (day)
  and 18.9 (night); second text on ground 7.7 and 8.8, on the second ground 7.1 and 7.8; white on lapis 8.6; night
  on light lapis 6.9; hints 3.8 (day) and 5.2 (night), which is why hints never carry meaning; green on ground 4.1
  (day) and 8.2 (night), which is why a state is a dot or a shape beside words in the text's own colour, never green
  words by day. Plan 10.1's test KT1 checks every pair at AA.
- Depth comes from the three grounds, never from lines. One soft shadow, under a thing that floats (a menu, the
  conversation's card on a band).

## 3. Type
| Role | Latin (Open Sans) | Arabic (Cairo) |
|---|---|---|
| a headline figure | 800, width 78%, 48 to 84 px, line 0.95, tracking -0.03em | the same figure, in Open Sans |
| a screen's title | 700, width 86%, 32 to 56 px, line 1.06 | 800, line 1.3, tracking 0 |
| a pane's title | 700, width 88%, 26 to 38 px, line 1.12 | 800, line 1.35 |
| a panel's title | 700, 17 px | 700 |
| a conversation's text | 400, 16 px, line 1.6 | 400, 16 px, line 1.85 |
| running text | 400, 15 px, line 1.6 | 400, 15 px, line 1.85 |
| a control, a row | 600, 14 to 15 px | 600 |
| a label, a hint | 600 or 400, 13 px | the same |
| code and hashes only | JetBrains Mono 400, 13.5 px | the same |
- Figures are always Open Sans, in both languages, with tabular lining numerals; a big figure narrows to 78 to 82%
  of its width. Figures are never monospace.
- Nothing under 13 px. No upper-case labels. No letter-spacing on Arabic.
- The name DeepNile is never typed: it is the drawn logo from brand\, embedded unedited.

## 4. Shape and space
- **Everything that can be pressed, filled or chosen is a link:** a full radius (999 px). Buttons, chips, fields,
  tracks, a row of a list when chosen, a switch, the marker of a choice.
- **A true panel has a radius of 24 px:** a card, a menu, the input box when it holds several lines, a message of
  the user's. Nothing else has a radius of its own (a shape close inside a panel takes the panel's, less the gap:
  below); a pane has none.
- A 4-px grid; the steps 4, 8, 12, 16, 24, 32, 48, 64.
- A control is 40 px high (36 inside a card, 32 for a round icon button); a row of a list 36 px.
- **Focus** is a link's outline: 2 px of the brand colour, 2 px away.
- A press shrinks a button to 98% for 120 ms; nothing else moves on hover but its ground.
- **A shape close inside a panel has the panel's radius less the gap between them,** so the two curves run
  parallel, and the gap is the same at the side and above (the founder, 24 Nov: «المفروض الpadding الداخلي والخارجي
  يكونو مظبوطين», on the column choice and the menu). The column choice: its rows are links 40 px high (corners
  of 20) with 8 px of room round them (the founder, 24 Nov: 4 px was too close), so the track's corners are 28. A menu: a gap of 8 px, its rows' corners 16 (24 less 8), and its title on the same line
  as its rows' words. A full link inside a panel (a row of several lines drawn as a pill) is tried and refused: its
  ends grow with its height and leave the panel's curve. The radius is derived, never a third free value.

## 5. The chain, drawn by code
The one drawing the program makes beside the brand's files. It follows `mark()` in brand\make-logos.py.
- A link is a stadium on its centre line: two half circles of radius r whose centres are L = 2r apart. Its stroke
  is 9/14 of r. Links lie in a row, their centres L + r apart, so that neighbours cross at two points, 60 degrees
  above and below the axis.
- At the upper crossing the earlier link is on top; at the lower crossing the later one. The link underneath is cut
  as the mark cuts it: inside a circle of 1.7 strokes around the crossing, a stroke of the top link's outline as
  wide as the stroke plus twice the gap (the gap is 3.5/9 of the stroke) is taken out of it.
- In a right-to-left screen the whole row is mirrored, so that the chain and its pass run from the right.
- Sizes in use: r = 30 for a chain that is the subject of a screen; r = 18 beside a conversation; r = 6 in a line
  of status. The mark itself is never drawn this way: it comes from brand\ only.
- The first look's function `chain` (downloads\program\src\design-system-v1.src.html) is the reference.

## 6. Motion: the pass
The method's eight moves and no others (draw, pass, close and open, count, fill, glide, drift, slide), with its two
curves. In the program:
| Where | Move | What it means |
|---|---|---|
| the chain while an answer is written | pass: a bright stretch, 16% of a link's outline, runs round each link and hands over to the next | one token went from one computer to the next; its pace is the measured one, slowed by a stated number |
| the mark beside the name, and the mark of the first run | pass: the light runs round the mark's four links, one after the next (top, right, bottom, left), 420 ms a link, then a rest of 900 ms | work is passing through this computer now: it works for others, or an answer is being written, or the first run is copying, measuring, downloading or testing |
| a button, when pressed | pass, once round its outline, 340 ms; the light lies on the outline itself, as wide as it (2 px), corners included (the founder, 24 Nov: it must run on the edge) | the press was taken |
| a button that waits for something | pass, round and round, 1.1 s a turn | work is going on behind it |
| the marker of a choice (the reach, the theme) | the outline slides to the choice, 220 ms | the choice moved |
| a chain coming up | draw: its links draw one by one | computers joining |
| a number that changed | count: only the digits that changed move | the value is new |
| a bar or a link filling | fill | progress of real work |
- Nothing loops for looks. Text never animates. Only transform, opacity and a stroke's offset are animated.
- **The pass does not stop under the pointer** (the founder, 24 Nov: «مش لازم انميشن النور يقف»). The sites' rule
  that what moves by itself stops on hover is for their drifting strips; in the program a pass is a token really
  moving, and it stops only when the work stops.
- **The light must show on every link** (the founder, the same message: on a faint link it vanished). On a link in
  the full brand colour the light is `--pass`; on a faint link (a neighbour, drawn at about a third of the colour)
  the light is the full brand colour. A link and its light never share a tone.
- **The light on the mark** (the founder, 24 Nov 03:40: the logo moves with the approved light). The mark is never
  redrawn for it: the light is a second layer laid exactly over the approved logo, made at build time by
  brand\make-logos.py's own `mark()`, placed by the viewBox and the transform read out of brand\deepnile-logo.svg;
  each link's path gains a class and `pathLength="100"` and nothing else, and the build stops unless the drawing,
  those two additions removed, equals brand\deepnile-mark.svg byte for byte. The light's colour is `--pass` in both
  themes. It rests when no work passes (sharing paused and no answer being written), which keeps "nothing loops for
  looks" true. Decided by the founder, 24 Nov («وقت الشغل بس»): only while work passes, never all the time.
- With "reduce motion" on: no pass, no draw, no count; values change, the marker jumps.

## 7. The components of the first look
Each exists in both themes and both directions. States: rest, hover, focus, pressed, off, waiting.
| Component | What it is | Notes |
|---|---|---|
| button, main | the brand colour filled | one a view at most |
| button, second | a link's outline in the brand colour | |
| button, quiet | words alone; a ground on hover | options beside a main action |
| button, removes | the outline and words in `--bad` | asks twice before it acts (the spec's 10.6) |
| choice of a few | a track on `--ground-3`; the chosen one is a link's outline that slides to it | the reach, the theme, the language |
| switch | a link 46 by 26 px; on: filled with the brand colour | |
| state chip | a dot and words: filled green for answering, an empty ring for not | never colour alone |
| field | a filled link, no outline until focus | |
| menu | a floating panel; each row ends with its keys | DS-10 |
| notice | one card, said once, at the place of action: a title, two lines, "Don't show again", a cross | DS-18 |
| message of the user | a panel on `--ground-3` at the end side | |
| answer | plain text on the ground, no box | |
| line of status | under the latest answer: a small chain, the count of computers by kind, the speed | DS-8; counts only, never a name (the spec's P-I28) |
| the input | a box of 24 px; its grey words teach the one thing possible now; under it the reach, the model, the price; send becomes stop in place | DS-2, DS-17, DS-20 |
| row of a list | words; a dot of the brand colour when it waits for the user; chosen: `--ground-3` | DS-5 |
| figure | a big number, its unit small beside or under it, and what it was measured from and when | DS-15; the spec's 7.5 |
| the gauge | a link that fills; a tick and words at the least useful setting; under it what the setting holds and two figures, "when busy" (an estimate) and "lately" (measured) | the founder's idea of 24 Nov; the spec's 7.6 |
| tag | a small chip: "example", "estimate", "measured, last 7 days" | every figure in a design is tagged "example" |

## 8. Right to left
The method's section 8, whole. The frame mirrors too: the list, the bars, the chain, a switch's knob, the gauge's
fill. What does not mirror: a figure with its unit (one unit, kept left to right), code, hashes, the logo, keys of
the keyboard. Arabic is written fresh for each string, never translated sentence by sentence.

## 9. Words
The method's section 7 binds every string. The program's words for the same things are the sites': a device is a
"computer" («جهاز»), a block a "part" («جزء»), credits are "credits" («رصيد»).
- **Open, the founder's:** how credits read after a figure in Arabic. The first look shows the figure large and
  the word small beside it ("54" then «رصيد»), so that no sentence has to say «54 رصيد».

## 9b. The main window (plan 10.2; the third prototype, downloads\program\window-v3.html; the founder, 24 Nov: «ك
اتجاه تصميم ممتاز»)
- **Three panes.** The list of conversations at the start side, on the second ground (`--ground-2`), with the
  brand's logo for light or for night; the conversation in the middle; a column at the end side that says where the
  conversation stands. **Tried and refused:** the second and third prototypes put the list on one large field of the
  brand colour; the founder (24 Nov 03:17): «مش حلو حوار الخلفية بالازرق ده، الاول كانت احلي». The list stays light.
  The brand colour in the program is in its shapes (links, the chain, the main button), not in a ground. Each side pane has "Hide" and comes back from the conversation's head (the
  founder: the user can fold these away).
- **Under the input, three menus, never switches** (the founder): where the question goes (the three reaches, each
  with its one line and its cost); the model (one that is not available says why and cannot be chosen); the speed.
- **The speed** (the founder: "you nearly forgot it"): the four tiers of docs\tiers-fairness-spec.md, in people's
  words: Fastest (at least 40 tokens a second, one computer that holds the whole model), Fast (at least 20, one or
  two computers), Normal (at least 8, up to four), Slow (at least 2, any number). Each line shows its price. The
  menu is off while only the user's own computers answer: no speed bar binds them (decision 168 (3)). The names are
  drafts; the prices are the economy's and are examples in the prototype.
- **The chain under an answer is information.** The number inside each link is the layers that computer holds;
  under it the count of computers by kind and the speed. It follows the reach and the speed.
- **The sharing card** at the foot of the list (where other programs put the account and the paid plan): the state,
  one press to pause, and "See it working".
- **This computer, working for others** (the founder: he opens it larger and sees the operations, as movement and
  moving figures, never the data): tokens a second passing through, conversations served, the card's memory, the
  line, tokens since sharing was turned on; each conversation served drawn as this computer between its two
  neighbours with the pass running at that conversation's pace. A member knows only the one before it and the one
  after, so that is all the drawing claims. Never whose work it is, never a word of it, and nothing that tells one
  session from another (the spec's P-I28, P-I31).
- **A menu of places:** my computers, friends, models, sharing, settings, help.
- **The place called Sharing** (the fourth prototype, downloads\program\window-v4.html; the founder chose it as
  the next screen). Two parts, chosen at its head: "What this computer gives" and "Now" (the live view above). A
  place that is not a conversation has no input under it.
  - **The gauge** (the spec's 7.6, the founder's idea): a dial of the disk given to model parts, in whole parts
    (a part is 4 layers: decision 140's unit), with a tick at the least useful setting (one part); under it the
    model drawn as its ten parts, the ones this computer would hold lit; one line saying what that is ("3 of the 10
    parts: 12 of its 40 layers, 6.5 GB of disk") and what it takes of the card's memory; then "what an hour of work
    gives": two figures, when busy (an estimate) and lately (measured), each with the questions it buys on each
    model, and the sentence that work is paid, not time.
  - **When it shares:** a line that says the default (whenever the computer is on; the owner's programs come
    first), then switches: only when I'm not using it; only on mains power; stop when the battery is low (on);
    pause while a full-screen program runs; stop when it gets hot (shown as not usable on a device that gives no
    temperature, with the reason).
  - **Limits:** graphics memory, memory, upload, data a month; each a menu ("what is free" or "no limit" first).
  - **What it does:** hold parts of models; carry traffic between two computers that cannot reach each other;
    check other computers' answers.
  - **Settings to think twice about:** use the disk as memory (turning it on shows decision 181's warning first,
    with "Turn it on" and "Not now"); let other members download parts from this computer; ask the router to open a
    port (off; nothing is asked of a router unless the owner turns it on: decision 89).

## 9b2. My computers, and Friends (the fourth prototype, 24 Nov 03:37; approved, his «موافق عليهم اتعامل», 25 Nov 22:40)
- **My computers.** At its head the owner's own chain: one link for each computer that is on, the layers it holds
  inside it; under it the model's ten parts, lit where a computer that is on holds them; and one sentence that says
  what that means ("They can run it by themselves", or how many parts are held and that friends or the network
  fill the rest). Then each computer as a row: its name, its state as a dot and words (this computer; on; off since
  when), a tag on the one that approves new computers, its system, and which parts it holds. "Remove" on every
  computer but this one asks first, in a card that says what removal means (it keeps its files; it is no longer one
  of the owner's).
- **Adding a computer** (the spec's 10.4): "Add a computer" shows the six digits large, how to use them on the
  other computer, and the time left of its five minutes; when the other computer has typed them, its name and
  system are shown with "Approve" and "Refuse" ("Approve it only if it is yours"); then it joins the list and the
  chain. *Since 3 Dec (decision 267): nine digits in three groups, and "Add" and "Not this one", as plan 10c and its
  approved prototype draw them; 10c's words replace these.*
- **Friends.** One sentence that says what a friendship is (free both ways; neither pays, neither earns). Each
  friend as a row: the owner's own name for him, the state (friends since when and how many of his computers are
  on, as a count; or waiting for him to accept), "End" (asks first: the computers stop answering for each other at
  once). One line: neither sees the other's address or key. "Invite a friend" asks the owner's name for the friend,
  then shows the invite to send, with "Copy" and its life (once, 24 hours); "I have a code" takes a friend's code
  and a name.
- A place that is not a conversation has no input under it.

## 9c. Icons (the founder, 24 Nov 03:20: «استخدم ايقونات بدل النصوص، الايقونات بتكون اشيك»)
- **One line set,** drawn on a grid of 20 by 20, a stroke of 1.9, round ends and round joins, in the colour of the
  text beside it. Its shapes are the link's: pills, rings and rounded corners; nothing filled.
- **Alone where the meaning is known everywhere,** each with its words on hover and for a screen reader: the menu,
  hiding a pane, search, close, send and stop. **With its word where it is not:** every row of a menu, the three
  choices under the input (each ends with a small chevron that says it opens), pause, a new conversation.
- **The first seventeen** (the fourth prototype's source holds their paths): menu, pane at the start side, pane at
  the end side, plus, search, computer, friends, layers (a model), two links (sharing, the network), sliders
  (settings), help, pause, play, chevron down, chevron to the side, close, speed. And the window's own four (24 Nov,
  the founder: the frame must be ours, not the system's): minimize, maximize, restore, close, on the same grid with
  the same stroke (docs\program-spec.md 27).
- The reach's icon follows the reach: a computer, friends, two links.
- An icon that points to a side (a pane, a chevron to the side) mirrors in a right-to-left screen.
- Not yet: the icons of the screens that are not designed; a pass over all of them at 16 and 24 px; the program's
  own icon states beside the clock.

## 9d. The installer and the first run: the storyboard (plan 10.3; the first prototype,
downloads\program\firstrun-v1.html; waiting for the founder's review, which he wants to the smallest detail)
One small window (760 by 540) on the desktop, and it stays one window: the installer becomes the first run without
closing. No page of choices and no "Next" in the installer itself. At the window's end corner a chain of five links
is the five steps; a link is drawn when its step is done. The times are the prototype's; the real ones are the
work's own, and nothing is slowed for show.

| # | What the user sees | What moves | What the program does (the spec's 15) |
|---|---|---|---|
| 0 | The mark alone in the middle. Under it a link filling, and one line: "Installing DeepNile for you only. Nothing needs an administrator." | From 0.3 s the mark's four links draw in chain order (top, right, bottom, left), 420 ms each, 140 ms apart; at 1.3 s one pass runs round the four, 180 ms a link; it rests exactly as approved. The link under it fills as the files are copied. Then the mark moves to the start corner (560 ms). | copies its files into the user's own folder; registers the start at sign-in; makes the device key |
| 1 | "Share this computer with the network?", three plain lines of what that means, two choices ("Share this computer", chosen; "Don't share", with what that leaves), the line of agreement to the three documents, one button: "Agree and start" | a pass round the button when pressed | waits for the agreement and the choice (`legal.agree`, `offer.set`) |
| 2 | "Is this your first computer with DeepNile?" Yes (chosen): "We make your identity here. No account, no email, no phone." No: six boxes for the code shown on the first computer, then "Waiting for your other computer to approve." (Since 3 Dec, decision 267: one field for the nine digits, as plan 10c's B2.) | | makes the owner, or pairs by the code |
| 3 | "Getting to know this computer": one large link drawn a quarter at a time as each of four measures ends (graphics card, memory, disk, internet line), each row saying "measuring" then its result. "Nothing leaves it." | draw, a quarter a measure | measures; no network |
| 4 | "This computer can hold 3 of the 10 parts of 35B": the model's ten parts with three lit, what that is in layers and disk, how long the download takes on this line; "Start the download" and "Change" (a dial of parts). A user who does not share sees instead the one small part a computer needs only to ask. | the parts light as the dial moves | the planner's proposal |
| 5 | "Downloading from the model's publisher": a link filling with the amount; and, meanwhile, the recovery words: 24 numbered words, "I wrote them down", then two of them asked back; or "Skip" behind two warnings | fill | downloads, checks every piece; makes the recovery key and forgets it once confirmed |
| 6 | "Checking this computer's own answers", a link filling. A user who does not share skips it. | fill | the device's own test |
| 7 | The user's own link with its layers inside it, "This computer is ready", what it holds, and three ways on: "Open DeepNile", "Add another computer", "Invite a friend" | | sharing starts (when chosen); the main window opens |

- **The opening's mark is the brand's own drawing.** The build makes it by brand\make-logos.py's `mark()`, adds only a
  class and `pathLength` to each link's path, and stops unless the drawing with those two additions removed equals
  brand\deepnile-mark.svg byte for byte (checked at every build; plan 10.3's MO3 and MO4).
- **With "reduce motion":** the mark is simply there, links fill at once, nothing draws.
- **Said plainly on the last screen:** a computer that holds three parts cannot run the whole model alone. It needs
  the owner's other computers, a friend's, or the network. See the open point below.
- **Not designed yet:** what comes before the window (the download page, the system's own warning for an unsigned
  file); the forms on macOS and Linux; a step that fails (no disk, a download cut, a measure that cannot be read);
  the first computer's side of the code; removing the program.
- **Open, the founder's:**
  - A person with one ordinary computer gets no answers in stage A (no public network): his one computer cannot
    hold the model. Stage A then serves people with two or more computers, friends, or one strong computer. Whether
    that is enough for stage A to be shown to people, or the network must come with it, is his (plan 10a, Q1's
    second half).
  - The recovery words' list has no Arabic form in the lists in common use; which list, and whether Arabic speakers
    write English words, is owed.

## 9e. Settings, Models, and the icon beside the clock (the fifth prototype, downloads\program\window-v5.html, 24 Nov 23:27; approved, his «موافق», 25 Nov 01:10)
The founder, 24 Nov: «خش في الى بعده كله». Built on the fourth prototype; the pictures are downloads\program\proto5-*.png.
- **Settings.** "Everything here is kept on this computer." Cards: Language and look (the language as two chips, the
  look as System, Day, Night); Your identity ("It lives on this computer. No account, no email, no phone.") with the
  recovery words' state as a dot and words (written down and checked on a date; or skipped, in red: "If this computer
  is lost, your identity is lost with it") and one action: "Make new words", or "Make them now" when skipped; Start
  and background (start at sign-in, on; sharing before sign-in shown unavailable with its reason, Q3's later option);
  Updates (the version, up to date and when checked, "Check now"; updates by themselves, each checked against
  DeepNile's own key, the restart the owner's choice); Privacy and help (the diagnostics file, shown whole before it
  is saved; what was agreed to, with its date, "Read"); and last, removing DeepNile, which asks in place: the program
  goes, the identity and the conversations stay unless the owner chooses (two switches, the identity's with "Without
  your recovery words it is gone for good"), P-I34.
- **New recovery words** (the founder's choice of 24 Nov, (أ), plan 10a): with the current words: type the 24 (one
  field, a count of 24), then the new words are made at once and shown as the first run shows them (with Copy and the
  sheet), two asked back, "New words made. The old ones no longer work." Without them ("I don't have them"): the two
  days, in a warning card that says why (another computer of his, or the current words, can stop it; so a taken
  computer cannot lock him out); while they run, the state says when and that his other computers were told, with
  "Stop it". Skipped words: made at once (nobody holds words, so nobody can be locked out).
- **Models.** "What this computer holds of each model, and where the rest comes from." A card a model: its name, "In
  use", the ten parts with this computer's lit, what that is in parts, layers and disk, where the other parts come
  from, the check against what the publisher signed (with its date), and "Change how many" (to Sharing's dial),
  "Check again", "Remove" (asks: the other computers keep theirs; conversations that need these parts wait for one of
  them). A model not held: its parts and size, how many this computer could hold, a download filling its first part
  with the amount, "Stop". Under them: models come from their publisher and are checked piece by piece first.
  The models named (35B, 122B) are examples only: which models the network offers is decided after the network is
  finished (the founder, 24 Nov 23:30: «احنا لسه هنحدد الموديلز المتاحة بعد ما الشبكه تخلص»).
- **The icon beside the clock.** Our mark in the notification area, dimmed with a small grey dot while sharing is
  paused. A click or a right-click opens our own flyout above it (no system menu): the logo and Settings; the state
  with the small chain (working for others, with what it serves; ready; or paused until an hour, with "your own
  conversations still work"); "Pause", which offers For an hour, Until tomorrow, Until I share again; "Open DeepNile";
  and at its foot "Quit DeepNile" and the version. It follows the program's language; it sits where Windows' clock
  is, whatever the program's direction.

## 9f. The installer's other states and the removal (installer prototype 2, downloads\program\installer-v2.html, 25 Nov 00:30; approved, his «(أ) تمام، ابنيها», 25 Nov)
The same small window as 9d, our own frame, no Windows dialog (program-spec 36). Pictures: downloads\program\inst2-*.png.
- **Update:** 9d's opening with "Updating DeepNile 0.1.0 to 0.1.1. Your identity, your conversations and your settings
  stay as they are." and the link filling.
- **A newer one already here:** "A newer DeepNile is already on this computer"; "This file installs 0.1.0, and this
  computer has 0.1.1. Nothing was changed."; "Open DeepNile" and "Close".
- **A problem:** "DeepNile couldn't be installed", the reason in one line (the disk: how much more it needs; a file
  held by another program), "Nothing was changed on this computer", and "Try again" and "Close".
- **The removal:** "Remove DeepNile from this computer?"; What goes (the program, its shortcuts, its start at sign-in;
  sharing stops now) beside What stays (the identity and the conversations, in the owner's folder; a new install finds
  them); two switches, off and red when on: the identity (with "Without your recovery words it is gone for good"), the
  conversations ("Those on your other computers stay there"); "Remove DeepNile" (red) and "Keep it". Then the opening's
  mark and link with "Removing DeepNile from this computer"; then "DeepNile was removed" with what was removed, item by
  item, and where what stays is, and "Close".

## 9g. The command menu and the list of shortcuts (the sixth prototype, downloads\program\window-v6.html, 25 Nov; approved, his «موافق، ابنيه», 25 Nov)
One place to find anything and do anything without the mouse; the list of shortcuts says every key there is. Pictures:
downloads\program\v6-*.png.
- **The command menu:** Ctrl K anywhere, or a click on the list's search field (which now reads "Find anything" with
  its Ctrl K caps; there is no second search). A box over the window, its field on top ("Type a conversation, a place
  or something to do"). Empty, it shows Do (New conversation, Pause sharing for an hour or Share again, Show or hide
  the conversations, Keyboard shortcuts), Go to (the places of the menu; one not designed yet shows so and the arrows
  pass over it; the place open now says "now") and Conversations (the dot on the one that waits). Typed, one list by
  how well each name matches: its start, then a word's start, then anywhere; the look (Day, Night, the system's) and
  the other language join only when typed. Each row's shortcut stands at its end.
- **What the search forgives:** case, Arabic's marks, the alef's forms (أ إ آ ٱ), ة and ه, ى and ي, ؤ, ئ, and Arabic
  digits. A name in the other language finds too ("friends" finds الأصدقاء, its English name shown under it).
- **Nothing found:** "Nothing by that name." and one row: "Start a conversation: “what was typed”" (Enter).
- **Keys:** ↑ ↓ move (round from the end to the start), Enter chooses, Esc closes; a click outside closes. Its foot
  says so, with "All shortcuts" (Ctrl /).
- **The list of shortcuts (Ctrl /):** Anywhere: the command menu Ctrl K, New conversation Ctrl N, Settings Ctrl ,,
  Show or hide the conversations Ctrl B, this list Ctrl /. While writing: Send Enter, a new line Shift Enter, stop the
  answer Esc. In menus and lists: move ↑ ↓, choose Enter, close Esc. Under them: on a Mac ⌘ takes Ctrl's place; the
  shortcuts follow the keys' places, so an Arabic keyboard gives the same (the code reads the key's place, not its
  letter).
- **Built so:** the frame turns off the web view's own browser keys, so Ctrl N, Ctrl B and the others are the
  program's alone; the box is a dialog over the window that keeps the focus in its field and returns it on close (a
  screen reader hears each row as the arrows move); it opens without motion when the system asks for less.

## 9h. Windows' contrast themes (round P25; written 25 Nov 20:36, before its code)
The founder's «كمّل» on the small items. Windows' contrast themes (Settings, Accessibility, Contrast themes: Aquatic,
Desert, Dusk, Night sky, or the owner's own) replace every page's colours with the owner's few system colours: Chromium,
under WebView2, then draws text, edges and focus rings in them and drops backgrounds and shadows. Looked at on 25 Nov
through the test port's forced-colours emulation, every screen read well except where a state or an edge was only a
background or a shadow: the switch vanished whole; the first run's two choices had no edge and no sign of the chosen
one; the Sharing page's tabs, the command menu's box and chosen row, the search field, the keys' caps, the dots of a
state, the fill, the dial and a model's parts lost their edge or their state.

**The rule.** Under `@media (forced-colors: active)` the program keeps the system's colours (nothing of ours is forced
back) and adds only edges and marks that are not a background:
- every control has an edge in `ButtonText` (a field in `FieldText`); every overlay (the menu, the command menu, a
  dialog, the flyout) an edge in `CanvasText`;
- a chosen or pressed state (a choice, a tab, a menu's chosen row, a chosen option of the first run, the conversation
  that is open) is drawn with `Highlight`: its edge, or its fill where the part is a fill (the switch's track on, the
  fill, the dial's part up to its value, a model's part that is on);
- a part that is off or not available is `GrayText`;
- the switch, the dots, the fill, the dial and the parts keep their own drawing (`forced-color-adjust: none`) in system
  colours only, so they look like Windows' own in the owner's theme;
- the brand's mark and logo stay as drawn (an image; decision of 17 Nov: never redrawn).
Nothing changes outside a contrast theme (KT1 to KT5 hold as they are).

Tests: KT13 (`tools/app/test/test_kit.py`): the gallery under forced colours: every control has a visible edge, every
chosen state differs from its unchosen one by more than a background, and every colour the kit sets in that mode is a
system colour. Pictures of every screen in a dark and a light contrast theme for the founder's look.

**As built (25 Nov, round P25):** the rules in `kit.css` (the kit's parts) and in each page's own stylesheet (the
main window's list, find field and command menu; the first run's options; the flyout's state and its choices; the
installer's bar and its switch; the window's buttons, which answer the mouse in `Highlight` as Windows' own do); the
frame is told the bar's colour again when a contrast theme is turned on or off. KT13 passed on its first run; KT1 to
KT12 unchanged. Not seen through emulation: Windows' own themes on a real screen (the emulation draws Chromium's two
palettes); the founder's look at the pictures is the check that remains.

## 9i. Help (the seventh prototype, downloads\program\help-v1.html; written 25 Nov 20:50, before it was drawn; approved, his «Approved, build it», 25 Nov 20:56)
The founder's «Yes, draw it» (25 Nov). Help is the last place of 9b's menu still undrawn. Its job: a member who is
stuck finds the answer here, offline, before he has to ask anyone; and when he must ask, the way to ask is one click
away. It never sends anything by itself.

**Where it is.** The menu of places gains "Help" ("Answers, and a check-up"; the longer line wrapped beside F1); F1 opens it, as in every
Windows program; the command menu (9g) lists it, finds its questions by their words, and has "Check this computer".

**What it holds, top to bottom** (the main window's place, as Sharing and Settings: a head, then cards):
1. **The head:** "Help" and the line "Answers that work without the internet. Nothing you type here leaves this
   computer."; a field "Search the answers" that narrows the questions as you type; nothing found says so and points
   to the last card.
2. **Is everything working?** One line that sums it up ("Everything is working", or "One thing needs you"), then one
   row for each part, each a dot, its name and one plain line: DeepNile in the background, the internet, the network,
   this computer's clock, the graphics card, room on the disk, updates, problem reports. A row that needs the owner
   opens by itself with the failure case's own words (18) and at most one button (Start it, Try again, Open date and
   time settings, Update the driver: Windows' own page). "Check again" and when it last checked. Everything is read
   on this computer: what the engine already knows (`state.get`, `offer.why`, `update.get`, `reports.get`) and one new
   op for the rest (`help.check`: the clock's offset as the network already measures it, the card and its driver as
   the diagnostics file reads them, the free disk, Windows' own word on the internet); nothing new leaves the computer.
3. **Questions**, grouped as the user guide's chapters (docs.deepnile.org/guide): Sharing; Privacy; When something
   goes wrong (and later Your computers and friends, Credits, the agent, each when its part of the program exists).
   Each opens in place; its answer is two or three sentences in the program's own words (both languages, written
   fresh), with "Read more in the user guide" opening that chapter in the owner's browser. Only questions about what
   this version does.
4. **Still stuck?** Make a diagnostics file (moved here from Settings; shown whole before it is saved, 26); Ask the
   community; Write to us (support@deepnile.com, a Copy button, "a person reads it"); Known problems (deepnile.net's
   status page: every problem we know of and where it stands). A link that leaves the program says so with its mark
   and opens the owner's browser.
5. **About DeepNile:** the version and "What's new in this version"; the keyboard shortcuts (Ctrl /); the terms and
   the privacy notice; the parts we build on, with their licences.

**Settings changes with it:** its card "Privacy and help" becomes "Privacy" (problem reports, what you agreed to); the
diagnostics file lives in Help only.

**The prototype's states** (its own small panel, outside the window): English or Arabic; day or night; everything
working, one thing needing the owner (the clock 12 minutes off), or the check running; a search typed.

**As built (25 Nov, round P26):** program-spec 44. About has no "What's new" until the first release has notes.

## 10. Not designed yet
The agent's panes (stage C); sound (the founder's open question).
- **Screens:** the local API in the settings (stage C). (Designed since this list was first written: sharing with
  the gauge, my computers and adding one by a code, friends, the installer and the first run; and in 9e, approved: settings, models
  and their parts, the icon beside the clock; in 9g, approved: the command menu and the list of shortcuts.)
- **In the main window:** the actions on a message (copy, edit and resend, another answer, branches, stop and
  continue); attachments; pins and projects; export; "show what was sent"; the list of what waits for the user; no internet, a relay, an update that is ready; the warning near
  the conversation's limit; and in stage B the balance, the queue and being held.

## 11. Tests (plan 10.1's KT1 to KT5, when the kit is built)
KT1 every pair of text and ground passes AA, hints excepted and named; KT2 every component renders in both
directions with nothing overlapping; KT3 tokens.css equals tokens.json; KT4 no colour value outside the tokens; KT5
"reduce motion" stops every pass. Added here: KT6 the chain's generator gives, for one link pair, the same cut as
`mark()` gives two neighbours of the mark (same ratios, to the pixel at r = 14).
