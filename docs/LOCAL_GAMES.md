# Local games

Open **Play on Oche** in the sidebar (`/local`) and choose a game mode. The modes
share one grid; each card's tag names its category (Match, Practice or Party)
in that category's colour, and the category pills above the grid show
one category or **All** (remembered in this browser). The first mode is one-leg X01: 301 or 501,
single in, straight or double out, and one to eight players sharing the board.
Bull is 25; double bull is 50 and counts as a double for checkout. A bust restores
the score from the beginning of the visit. Cricket, Around the Clock, Count Up,
Bob's 27, 121, Halve-It, Bull Training, Shanghai, Football and the arcade games (Mini
Golf, Crack the Safe, Battleships, Maze and Minesweeper) are playable too (see [Target games](#target-games),
[Arcade games](#arcade-games) and [Football](#football)).

Opening a game collapses the sidebar to its icon rail to give the game more room;
leaving the game expands it again, unless it was already collapsed.

The setup screen is one centered column, up to 680 px wide, with one panel: the
players and, below them, labelled settings (starting score, finish, player names, dartboard and input) with
full-width choices. A new X01 setup starts with one player, and Football with two; **Rematch** keeps the previous players. **Player names** chooses
how new rows are named: **Random** gives a playful name such as
"Lucky Otter", with a `[Bot]` prefix for bots; **Numbered** (default) follows the list as
"Player 1", "Bot 2" and so on, renumbering when rows are removed. Switching it
renames generated names but keeps typed ones; a cleared name becomes a numbered
player. **Start game**
stays at the bottom of the window in a slim card-coloured footer that spans the
content area; the note about pausing cloud game events sits under **Input**. The game screen starts with an **End game** exit button
on the left, above rounded details: the game
(X01), the input (or, with the board hidden, the detection status), the starting
score, the finish and the round. It shows each player's remaining score (centered and sized to fill the card),
three-dart average and last visit. Who is throwing sits in the header row,
level with **End game** and centered over the board (below the badges on narrow
screens). The current visit is a plain line of three fixed-size dart tiles (the
newest one underlined), the visit total, **Undo dart** and **Next turn**. With Local Autodarts input, the
hint about advancing detected visits is the tooltip of **Next turn**.
Averages use the up to 100 recent visits the service keeps.

**Add bot** opens **Bot settings**: choose a play speed (Slow, Normal or Fast,
shared by every bot in the game). In games other than X01, which have no
three-dart average to match, choose **Easy**, **Medium** or **Hard**: the bot
plays by the game's rules (see each game below) with the accuracy of X01 levels 3,
6 or 9. Switching the setup between X01 and another game keeps bots close to their
level. In X01, choose **Auto** or a level from 1 to 11. A level's
label is its approximate three-dart scoring average, from 20+ to 120+. **Auto**
opens **Auto difficulty** under the play speed: **Easy**, **Medium** or **Hard**.
An auto bot aims for about 85%, 100% or 115% of the human players' three-dart
average in the game (busts count as zero). A proportional gap feels alike for
beginners and strong players, unlike a fixed number of points. Before anyone has
thrown it assumes 45, weighted as three visits, so one visit does not swing it;
the result maps to an accuracy between the fixed levels, limited to levels 1 to 11
(about 25 to 125). The bot's visits vary naturally because it keeps aiming and
scattering like the fixed levels, without extra randomness. Select a bot's level
in the player list to change it. Bots throw simulated darts in the service: each
dart is aimed at T20, at the first dart of a checkout route, or at a dart that
sets one up, then scattered on a standard board geometry by an amount calibrated
per level. A bot visit advances on its own after a short pause. During a bot's
visit, manual darts, **Undo dart**, **Next turn** and detected darts are ignored;
with Local Autodarts input, keep the board clear while a bot throws.

**Dartboard** (Show by default) puts the board in the middle of the game screen,
sized so the whole game screen fits the window without scrolling: after each
layout change the page measures any overflow and shrinks the board by that much.
Manual entry opens from the highlighted dashed outline of the next dart slot.
Phones, and windows too short for a 300 px board or eight players, still scroll. Players are seated clockwise around it: player 1 at the
top left, then down the right side and back up the left (with three players, 1 on
the left and 2 and 3 on the right; with four, 1 and 2 on top and 4 and 3 below),
with the current visit in a line below the board. The game
screen uses the full content width, and each side's cards are centered in the
space between the board and the sidebar or the window edge. Vertically, each side
spans the board and visit line with equal space above, between and below its
cards. On wide screens a single player’s card and current visit sit to the left of
the board, with the board slightly right of center. On narrow screens, and with the board hidden, the players form a row above the board
and visit. With Local Autodarts input, a halo around the board shows detection:
red when stopped or unavailable, yellow while waiting, and green when scoring;
its tooltip names the state, and details appear under the header. A dart
with a position gets a numbered dot; a dart without one, such as a manual dart,
lights up the segment it hit. The newest dart pulses or blinks; reduced-motion
settings stop the animation. The board clears when the next visit starts. Bot
darts always have a position. Detected darts keep the `coords` that the
Autodarts detector sends with each throw, read as `{x, y}` with 1.0 at the outer
edge of the double ring and y pointing up; positions outside ±10 or that are
not numbers are ignored without rejecting the dart. That orientation and scale
have not been confirmed against a live board.

Choose **Manual darts** to play without internet. Open the next dart slot,
choose a ring, then tap a number, Bull or Miss in the popup. **Undo dart** removes the most recent dart in the current
visit; select **Next turn** after removing the darts. **Recent visits**, a floating
button at the bottom right (icon only on phones), opens a dialog listing up to
100 visits, newest first. **End game** keeps the last result until another local game is
started. After a win, **Rematch** starts the same game again, with the next player
throwing first (the player who threw second starts, so the start moves along by
one player each game), and **New game**
returns to setup.

The win shows a bouncing trophy and who starts the rematch. With detection, that
player's first dart once the board is clear starts the rematch and counts as its
first dart (not in tournaments). When a bot starts the rematch, the dart
starts it and stays the thrower's: the bot throws its visit first, then that
person's turn begins with the dart already counted, and they go on with their
second and third darts without taking it out. Taking it out while the bot throws
lets them start their visit afresh.

With OcheCore, a game wakes its cameras when it starts and holds the first
dart with **Starting OcheCore's cameras.** until they run and see an empty
board, so no dart lands in the picture of the empty board. During a game Oche
tells OcheCore every few seconds that the board is in use, so a long pause
never sends the cameras into standby, and an OcheCore that stopped (such as
after a restart) is started again within seconds.

The active game is atomically saved to `data/core/local-game.json` after every
change and resumes after an application restart. Historical events are not
replayed. Starting local play pauses the cloud event task; ending local play
restarts it with a silent baseline. Cloud matches are not changed or ended.
Integration settings and browser sound controls live under **Integrations**;
the local play screen contains only game controls.

The sidebar's **Local** indicator reports whether local Autodarts is running and
detecting, independently of whether a game is active. It is green for active throw
or takeout detection, amber while starting, calibrating or waiting, and red
when stopped or unavailable. A manual game does not change detector readiness.
Detector readiness alone does not confirm support for offline scored throws.

## Local Autodarts event input

**Local Autodarts** reads the vision engine Play uses, already managed by Oche:
Autodarts at `http://127.0.0.1:3180` or OcheCore at `http://127.0.0.1:5180`. Both
serve the same board API. Each new feed session and readiness check reads the
current choice. It does not install a detector, downgrade it,
change its configuration, or start a second server. There is no cloud fallback.

`app/core/board/local.py` connects to `/api/events?type=state` over WebSocket
and reads the `data` object from each `{"type":"state","data":...}` message.
It also reconciles `/api/state` after two seconds without an event. If WebSocket
connection setup fails, it falls back to HTTP polling every 200 ms. A lost stream
clears scoring readiness; reconnection must establish a safe clear-board baseline.
Events buffered during connection setup are part of that silent baseline.

The feed starts when a local game selects Autodarts input, the Events screen is
visible, debug recording is enabled, or a raw event WebSocket client subscribes.
It closes when no consumer needs it; the Events screen's monitoring lease expires
ten seconds after its last request. Monitoring does not start a game or generate
normalized game events. Raw local frames are tagged `source: autodarts-local`,
`channel: local`, `topic: board.state` and appear under **Raw events** on `/events`.
Both event views offer **All sources**, **Cloud** and **Local** filters. Pausing
the display leaves monitoring and recording running while that screen is visible.
The feed shares Oche's lifecycle, HTTP client, event bus and application port.
It only reads the detector; it never issues stop, reset or calibration commands.
Transport, endpoint, message counts and last-message time appear in `/api/local`
under `detector`.

The one command Oche sends is OcheCore's start. OcheCore closes its cameras after
its detection standby time (`standby_seconds`, 900 by default), and its
Autodarts-compatible `/api/state` then reports a board that is not running. Play
reads OcheCore's `/api/v1/status` to tell standby from a stopped engine: it shows
"Standby" in a neutral colour instead of a red "Stopped", with a Wake detection
button. When OcheCore is the vision engine Play uses, Oche sends
`{"command": "start"}` to `/api/v1/command` when the state is `stopped` or
`standby`: as soon as a game is chosen in Play (so the cameras are ready when it
starts), from the Wake detection button (`POST /api/local/wake`), when a game with
vision input starts, and every 30 seconds while it runs. Looking at Play alone does
not wake it, so a TV left on Play lets the cameras sleep. Manual games, games with
another engine, and a detector set with `OCHE_CORE_LOCAL_AUTODARTS_URL` are never
woken. A failed wake leaves detection as it is. Engines register this through the
`wake` and `asleep` fields of their `Engine`.

For a detector on another LAN computer, set the following in this project's `.env`
and restart Oche (recreate the container when using Compose):

```dotenv
OCHE_CORE_LOCAL_AUTODARTS_URL=http://192.168.1.99:3180
```

This URL also controls the Local readiness indicator, and it is used whichever
engine Play chooses. The default URL means "follow the chosen engine". The Autodarts process
indicator continues to describe Oche's bundled detector. Camera controls continue
to operate on the bundled detector; the event-source override does not redirect
camera management. No account credentials are needed to read the local feed.

Automatic scoring requires a local API that supplies scored segments. The adapter
accepts cumulative states in the format that Autodarts 2.1.1 and OcheCore send:

```json
{
  "connected": true,
  "event": "throwDetected",
  "running": true,
  "status": "throw",
  "throws": [{"bed": "Triple", "bouncer": false, "coordsX": -0.0098, "coordsY": 0.5761,
              "failed": false, "method": "UnanimousCam", "multiplier": 3,
              "segmentName": "T20", "segmentNumber": 20}]
}
```

There is no `numThrows`; the dart count is the length of `throws`. Coordinates are
fractions of 170 mm, +x toward 6 and +y toward 20. Statuses and events are camelCase
(`throw`, `takeout`, `takeoutInProgress`; `throwDetected`, `takeoutStarted`,
`takeoutFinished`, `manualReset`, `calibrationFinished`), and Oche reads them as the
cloud's words (`Takeout in progress`). Darts are scored from `segmentNumber` and
`multiplier`. A miss has multiplier 0 and bed `Outside`, named after the segment
beside it (`M15`). Autodarts sends a single bull as bed `Single`, name `25`, and a
double bull as bed `Double`, name `Bull`; OcheCore names them `S25` and `D25`. A
dart sometimes arrives while `event` still reads the previous `manualReset` or
`takeoutFinished`; that state counts as a throw.

Autodarts resets the board about two seconds after each takeout. A reset on an
empty board changes nothing and is not forwarded as a `manual_reset` event. A reset
that clears darts during a visit, such as that automatic reset after a quick first
dart or one after a hand came into view, removes those darts from the visit, as
Autodarts does, and scoring continues with the darts detected next. Lighting and
the caller receive `manual_reset` and `throw_removed`. A completed tournament
result is not changed.

The older form, with `numThrows` and nested `segment` (`number`, `multiplier`) and
`coords` (`x`, `y`), is still accepted:

```json
{
  "status": "Throw",
  "event": "Throw detected",
  "numThrows": 1,
  "throws": [{"segment": {"number": 20, "multiplier": 3}}]
}
```

The initial baseline must have no darts (an empty `throws` array, or `numThrows: 0`
with `throws` omitted) and explicit readiness (`Throw`, `Ready`, or `Ready for throw`). Darts already on the
board when connecting are ignored. Repeated snapshots do not score twice. Corrections
to existing segments retain dart IDs and produce normalized correction events.
Takeout snapshots do not delete scored darts; a confirmed takeout advances the
visit, including a short visit. A detector reset removes the visit's darts, as
described above. Any other loss of darts outside a takeout stops scoring until the
user clears the board and selects **Next turn**.

Detected darts can be put right during the visit: tap a dart in the visit line,
then choose its ring and number in the popup. Later reports of the visit keep the
correction, and with OcheCore it is also sent to the engine (`correct_throw`), so
OcheCore's own visit and accuracy follow. OcheCore reports a dart it cannot place
as a miss; this is how to give it its score. The **+** in the next slot adds a dart
the cameras missed; darts detected afterwards follow it. **Next turn** passes the
visit on even with darts still in the board: the next visit then waits until the
board is clear, so those darts are not counted again. Manual darts can be put
right the same way; the last one is still taken back by tapping it.

**Place it on the board**, in that popup, puts the dart where it really is: with
a mouse and OcheCore, a loupe beside the pointer shows that spot of the board in
each camera's own picture (not flattened), with a pink cross where the dart's tip goes, and the
mouse wheel zooms it (the tip
touches the board, so it sits under the cross in every camera at once); a click
places it. On a touch screen the first tap zooms the board in and the second
places the dart. The position goes to OcheCore with the correction, which keeps
it with its pictures when it saves corrections (`debug.save_corrections`), for
replaying the dart later.

With OcheCore, the corner of the board offers **Board** or **Camera 1, 2, 3**, as
OcheCore's live board does: a camera's picture flattened onto the board, face-on
with the 20 up, under the dart marks. It is taken again whenever the visit
changes (a dart lands, a turn begins), not streamed. Where the camera sees the
board at a slant its pixels are averaged rather than picked, so the picture
neither shimmers nor looks jagged, and the contrast is raised (at most 2.5 times,
so noise is not raised with it). The choice is kept in the browser.

After a connection loss or application restart, detection waits for a clear
board. If the current visit contains scored darts, **Next turn** explicitly
accepts that visit after clearing the board; throws missed during the outage
are not inferred. An in-flight response from the previous turn cannot score
for the next player.

These notes were recorded with Autodarts v2.0.2. A live v2.0.2 LAN board was reachable
at port 3180 and accepted both HTTP state reads and a local WebSocket subscription.
After detection was started with the user's authorization, its WebSocket supplied
a scored T20; a later HTTP takeout snapshot contained T20 and S19. Empty snapshots
omitted `throws`. Reduced captured states are covered by replay tests, producing
two normalized local throws and a 79-point visit. If a poll first sees a final dart
in the takeout snapshot, the adapter accepts a strict extension of the known darts;
partial removal snapshots never undo or replace the scored visit.

A stopped detector preserves the interrupted visit and reports `Stopped`, rather
than asking to clear the board. Detection must run again before accepting the
interrupted visit and advancing to another player.

In an earlier isolated, network-disabled
container with no credentials or cameras, its `/api/state` returned
`{"connected":false,"event":"Starting","numThrows":0,"running":true,"status":"Starting"}`,
without `throws`. Startup also reported that calibration needs the cloud.
This proves API reachability, not offline camera scoring. The official
[headless installation guide](https://docs.autodarts.com/getting-started/detection/headless-installation/)
states that the old Board Manager is unsupported from version 2 onward.

**Automatic offline scoring with the bundled v2 detector remains unverified.**
The live throw test ran while the board remained connected to its cloud service;
it confirms a local scored-throw feed, not operation with the internet disconnected.
When `numThrows` is positive but scored throws are absent, Oche reports an
unsupported local feed and emits no scoring events. A calibrated board tested
with internet disconnected is required before declaring automatic offline play
supported. Complete live local-game scoring and physical integration output also
remain separate acceptance items.

## Integrations and API

Local games produce the same `MatchFrame` structure as cloud play and pass it
through `EventNormalizer`. Throws, corrections, removals, busts, visit totals,
player changes, takeout, checkouts and wins reach the existing event bus. WLED (both List and Visual views)
and Caller use the selected local game snapshot through
`Runtime.game_state()` and `/api/game`. Source switching is exclusive.

Each event integration has **Game sources** switches for **Autodarts Play** and
**Local play** on its card and settings page, with explicit **On/Off** labels.
Both are on by default for compatibility
with existing settings. The choices persist with the integration configuration;
Caller choices follow the active profile. Source selection is independent of
whether a cloud game's player uses the local physical board.

WLED matrix panels set to **My score** and **Opponent's score** pick one local
player in cloud play. In a local game every player shares the board, so My score
shows the player throwing now and Opponent's score the player who throws next.

Disabled sources do not generate caller calls or lighting game effects. Lighting retains its waiting state when the selected source
is excluded. Queued events from the previous source are ignored after switching.
Manual integration tests remain available regardless of source selection.

Enable integrations in their existing settings. Caller voices must be installed
before disconnecting the internet. With **Play sound on** set to **TV screen and
this page** (or **Host and TV screen**), the TV and kiosk pages play the calls,
as do Play with **Caller sound here** switched on (remembered in that browser)
and the Caller settings page after **Enable sound here**. Browsers start sound
only after someone taps the page: until then the TV shows **Turn on the
Caller's sound** in a corner, and any tap or key turns it on. A kiosk browser
can skip that with Chromium's `--autoplay-policy=no-user-gesture-required`.
**Oche host speakers** plays on the host's default sound device, which on a
Raspberry Pi is often the headphone jack.

A player's name is called from the pack as written, then without accents, then
by the first name alone; packs hold a few hundred first names, mostly German.
With **Say names the voice lacks**, Oche downloads Piper (offline speech
synthesis, about 25 MB) and a voice in the pack's language (about 60-75 MB)
once, says a missing name the first time it is called, and keeps the clip in
its data directory (`caller-names`), so later games reuse it. Until Piper is
ready, or if it fails, the caller says the player's number. The name has
Piper's voice, not the pack's.

**Sound effects** (on by default) play an upbeat jingle with drums and applause
for a won leg or match, a buzzer for a bust and a sad trombone ("ta na naaa") for a dart that misses the board, before
the call. They are synthesised by `scripts/make_sound_effects.py` and served
from `app/static/sounds`. Home stays attached when navigating to local play so
its browser player can continue. LAN WLED controllers and
the Oche host must remain reachable even when internet access is disconnected.

Game controls share the main application lifecycle, port and origin guards:

| Method | Path | Action |
| --- | --- | --- |
| GET | `/api/local` | Saved game, display snapshot and detector status |
| POST | `/api/local/start` | Start with `mode`, `players`, `starting_score`, `double_out`, `cricket_scoring`, `atc_ring`, `atc_bull`, the football options, `input`, `bot_speed`, `show_board`, `random_names` |
| POST | `/api/local/stop` | End local play and resume cloud processing |
| POST | `/api/local/throw` | Manual dart: `number` and `multiplier` |
| POST | `/api/local/undo` | Undo a manual dart in the current visit |
| POST | `/api/local/next` | Accept the current visit and advance |

Each entry in `players` is a name, `{"name": ..., "bot": 1-11}`,
`{"name": ..., "auto": "easy" | "medium" | "hard"}` or
`{"name": ..., "difficulty": "easy" | "medium" | "hard"}` (one of them); a plain
name is a human player. `mode` is `x01` (default), `cricket`, `atc`, `countup`,
`bobs27`, `shanghai`, `football`, `golf`, `vault`, `fleet` or `maze`. `/api/local` also returns `finished` (a win
or a game that ended without one), `targets` for the target games and `readiness`:
the chosen vision engine's detection state. The setup screen's **Local detection**
badge shows `readiness` before a game (Ready, Starting, Calibrating, Waiting,
Stopped or Unavailable, with the reason as its tooltip), because the game's own
board feed only runs during a game. `bot_speed` is `slow`, `normal` (default) or `fast`.
`show_board` and `random_names` default to `true`; `random_names` only restores
the setup choice. Darts in `/api/local` frames include `coords`
when a position is known.
Input is `autodarts` (default) or `manual`. Manual throw and undo controls are
disabled for detector input to prevent diverging detection and scoring state.

## X01 legs and sets

X01 in Play is 301, 501 or 701, straight or double in, and straight or double out.
A match is first to 1–11 legs; with sets, a set goes to the first to that many legs
and the match to the first to 1–7 sets. A won leg sets `gameWinner` (the
`leg_win` event); the match-deciding leg also sets `winner` (`match_win`). After a
won leg, removing the darts or **Next turn** starts the next leg: scores reset,
the first thrower moves round, and `set`/`leg` advance. Frames report the counts in
`state` (`legs`, `sets`, `legsToWin`, `setsToWin`). With double in, darts score
once a double opens the leg; bots aim at double 20 until then.

A bull-off can decide who starts the first leg: each player throws one dart at the
bull (tap the drawn board with manual scoring). **Closest** (WDF) wins by distance
from the centre; **Bull beats 25** (PDC) ranks the bullseye over the outer bull and
anything else throws again. Ties throw again. Bull-off darts score nothing and are
dropped from the leg's visits once it is decided. `/api/local` reports football's
bull-up and the X01 bull-off alike as `bullup`.

## Local tournaments

Open **Tournament** beside **Choose a game** in Play. When no tournament is running,
new tournament setup opens directly, with **Past tournaments** listed below a divider.
If one is running, its card appears above the history instead. Enter a tournament name and
2–32 distinct player names using the numbered player rows (or **Paste player names**), then choose the format and X01 rules. Every match is
301, 501 or 701, straight or double in and out, first to 1–11 legs and optionally
first to 1–7 sets, with an optional bull-off, and manual scoring or the vision engine
selected in Play. Only one match runs at a time on this board. A tournament can also
play Cricket, Around the Clock, Count Up, Bob's 27, 121, Halve-It, Bull Training, Shanghai, Football
or an arcade game with their
own settings; each match is one game, and a game that ends level plays again
(football tournaments settle a draw on penalties or golden goal).

- **League:** up to 16 players, everyone plays everyone, once or twice with a
  return round. A win earns 2 points; two players level on points are split by the
  match between them, then by registration order.
- **Groups + elimination:** players snake into groups of 3–8 by registration
  order, each group plays a league, and the top 1–4 of each group go into a
  knockout bracket with the group winners seeded apart.
- **Third place:** single elimination, and the knockout after Swiss rounds, can add
  a match between the semi-final losers (also after groups). It is listed before the final, and the
  tournament ends once both are played.
- **Withdraw a player:** their remaining matches go to their opponents by walkover;
  played results stay, and Swiss rounds stop pairing them. A player whose match is
  running in Play must finish or end it first.

- **Single elimination:** one loss eliminates a player. Registration order is the
  initial seeding; higher seeds receive byes where needed.
- **Double elimination:** the first loss sends a player to the lower bracket;
  the second eliminates them. If the lower-bracket champion wins the grand final,
  a reset final decides the tournament, so the upper-bracket champion also gets
  two chances.
- **Swiss rounds:** choose the number of rounds. Players are paired by similar
  points, avoiding rematches where possible. An odd field gives a bye to the
  lowest-ranked player among those with the fewest previous byes. A win or bye is
  worth one point. Rankings use points, then opponents' total points (Buchholz),
  then registration order; a bye adds no opponent points.
- **Swiss + elimination:** after the Swiss rounds, the top 2, 4, 8, 16 or 32
  qualifiers are seeded into a single-elimination final bracket.

Use **Tournament** from a match to leave it in progress, then **Resume match** to
return. A winning dart saves the tournament result automatically. Completed
results are final, including for detected games. Ending an unfinished match lets
you replay it from the start; it does not award a win. **End tournament** cancels
the remaining matches and retains the played results. The tournament list keeps
completed and ended events alongside the active tournament; select an event to
review its standings and bracket. Creating another tournament preserves this history.

Tournament history is saved in `tournament.json` beside `local-game.json`. Existing
single-tournament saves are carried over automatically. The local game
also saves its tournament and match identifiers, so a result can be recovered
after a restart even if the bracket write was interrupted. These files contain
player names and use the same private, atomic storage as other local game data.

## Target games

Cricket, Around the Clock, Count Up, Bob's 27, 121, Halve-It, Bull Training and Shanghai use the X01 game
screen: the board, the player cards seated around it, the visit line beside
**End game**, the footer badges and **Recent visits**. Each takes one to eight
players. A visit is replayed from the state at its start, as in football, so undo
and detector corrections are exact. A visit of fewer than three darts ends with
**Next turn** (or a detected takeout) and is scored as finished. Remaining dart
slots show the next **Target**, and the board outlines the beds the player aims
for. A game that ends without a winner, such as a tie, shows **Draw**; a solo
game shows the result instead of a winner.

- **Cricket** (Match): 15–20 and the bull. A single is one mark, a double two and
  a treble three; the outer bull is one and the bullseye two. Three marks close a
  number. **Standard**: further marks on a closed number score its value for you
  while any opponent has it open. **Cut-throat**: they score against each opponent
  who has it open, and the lowest score wins. Closing every number with the best
  score (or, in cut-throat, the lowest) wins at once. Cards show each number's
  marks as /, X and a closed circle; the average is marks per round (MPR).
- **Around the Clock** (Practice): 1 to 20 in order, each hit moving to the next.
  **Target ring** is Any, Doubles or Trebles; **Finish on the bull** adds the bull
  after 20, where either bull counts. The card's big number is the next target.
  The first player to finish wins.
- **Count Up** (Practice): every dart scores its points; the highest total after
  eight rounds wins.
- **Bob's 27** (Practice): start on 27 and play D1 to D20, then the bullseye. Each
  hit on the round's double adds its value; a visit without one loses it. Below
  zero, a player is out and skipped. After the bull round, the highest score still
  in wins; if everyone is out, no one does.
- **121** (Practice, `c121`): checkout practice with double out. Start on 121 with
  three visits to finish it; a checkout raises the target by one, and three visits
  without one lower it by one (never below 121). A bust restores the score from the
  start of the visit. Cards show the target and the visit; the remaining dart slots
  suggest the checkout route. After fifteen rounds the highest target checked out wins.
- **Halve-It** (Practice, `halve`): start on 40 and play 15, 16, any double, 17, 18,
  any treble, 19, 20 and the bull. Hits on the round's target add their points; a
  visit without one halves the score. The highest score after nine rounds wins.
- **Bull Training** (Practice, `bulls`): ten rounds at the bull, 25 for the outer bull
  and 50 for the bullseye; the highest total wins.
- **Shanghai** (Party): seven rounds, scoring only the round's number. A single,
  double and treble of it in one visit is a Shanghai and wins at once; otherwise
  the highest total after seven rounds wins.

Bots aim by these rules: Cricket bots close their highest open number and score on
a number they closed when behind; Around the Clock and Bob's 27 bots aim at the
target in the chosen ring; Shanghai bots collect the treble, double and single;
Count Up bots aim at T20; 121 bots follow the checkout route, Halve-It bots the
round's target and Bull Training bots the bull. The frame's `variant` (`Cricket`, `ATC`, `Count Up`,
`Bob's 27`, `Shanghai`) is the one the caller already understands: segment calls
for Cricket, Around the Clock and Bob's 27, the next target in Around the Clock,
and visit points (Cricket's turn total) at the end of a visit.

## Arcade games

Mini Golf, Crack the Safe, Battleships, Maze and Minesweeper (`app/core/arcade.py`) are
Oche's own games in the Party category, beside Shanghai and Football. They use the target-game screen
and its replayed visits; random set-ups (the combination, the fleets, the guard's
start) are drawn when the game starts and kept in the saved game. `targets` and the
frame's state hide what players must not see: the safe shows only opened locks, and
fleets only the parts hit or found by radar, and the minefield only the mines that went
off or were flagged.

- **Mini Golf** (`golf`): nine holes, hole *n* being the number *n*. A visit's best
  dart on the hole's number counts: a treble is a hole in one, a double two strokes,
  a single three; missing the number costs five. The fewest strokes win.
- **Crack the Safe** (`vault`): a hidden combination of three numbers. Hitting one opens
  its lock for a point; any other number is hot within two segments of a closed
  lock's number, cold otherwise, and the game line shows the last dart's hint. It
  ends when every lock is open or after ten rounds; the most locks win.
- **Battleships** (`fleet`): two to eight players, a bot counting. Each has a hidden
  fleet of ships four, three and two neighbouring numbers long. Darts hit rivals'
  ships, a double twice and a treble three times; a ship sinks after as many hits as
  its length. The bull shows one unseen part of a rival's ship, the bullseye two. A
  sunk fleet is out; the last fleet afloat wins, or after fifteen rounds the one with
  the most left. Cards show each player's fleet still afloat.
- **Maze** (`maze`): every number holds a gem for a point. A guard walks two segments
  around the board after every visit and is marked on the board; hitting its number
  costs one of three lives. After a bull in the same visit, hitting the guard catches
  it for three points and sends it to the far side. All twenty gems win at once;
  otherwise the most points after twelve rounds win.
- **Minesweeper** (`mines`): five mines hide among the twenty numbers. A safe number
  clears for a point (a double two, a treble three) and shows how many mines lie
  within two segments of it. A mine explodes and costs one of three lives; the bull
  flags a hidden mine, the bullseye two. The game ends when every safe number is
  cleared, when only one player is left, or after ten rounds; the most points win.

Each draws its own board (`arcade-board.mjs`, `arcade.css`), on Play and the TV: a
fairway with sand and water, rough beyond hole 9 and the flag on the hole; a steel and
brass safe with a dial, frosted and glowing hints and open locks; the sea with waves,
the rivals' ships found and a radar; a stone maze with gems and the guard; a sandy
minefield with cleared tiles, their counts, craters and flags. The beds, wires and darts
work as on the plain board. A mine that goes off shakes the board and bursts from its
bed; losing the last life to a mine or the guard blows the whole board up, with a flash,
**BOOM!** and smoke.

Bots aim at T*n* in Mini Golf, near hot numbers in Crack the Safe, at the ship parts
found in Battleships, at gems away from the guard in Maze, and next to numbers with no
mine around in Minesweeper.

Checkout suggestions appear in the remaining dart slots as muted **Suggested**
labels. They update after each throw or undo and disappear when the visit ends.
Actual darts retain their scored appearance; selecting the next manual slot still
opens score entry without automatically applying the suggestion.

## Football

Choose **Party → Football**. Two players share a ball across all 82 dartboard
cells: bulls, inner singles, trebles, outer singles and doubles. Fixed and adaptive
bots can also play. D6 is the right goal and D11 the left; the goal doubles form coloured goal mouths in the outer band.

### Setup and bull-up

- **Goals:** first to 3 or 5.
- **Rounds:** 10 (default), 16, or a custom 2–200 rounds. Choose penalties, golden goal, or a
  draw as the tiebreaker. Optional stoppage time randomly adds 0–2 complete rounds
  per half; the allowances are saved with the game.
- **Kick-off:** outer bull only, either bull, or either bull plus any inner single (default).
- **Movement:** strict shared edges or beginner diagonals as well (default).
- **Own goals:** on by default.

The bull-up has its own screen before the pitch: the X01 board with the two
players beside it, each card showing that player's distance from the bull. Each
player throws one dart; with manual input, tap the board where it landed, and
vision uses the hit coordinates. The footer asks who throws, then names who is
closer and starts; **Next turn** then opens the pitch. Equal distances (within
0.01 mm) repeat the bull-up. The ball starts at the centre regardless of where the
winning bull-up dart lands. The API still accepts a measured `distance_mm`, or a
tapped position as `x_mm` and `y_mm` (both, in millimetres with y up).

### Play and goals

Each visit allows three darts. A missed opening dart consumes a dart but the next
dart can still attempt kick-off. Once opened, the bull is an ordinary cell. Only
neighbouring cells move the ball; misses, the same cell, and non-neighbours leave
it still. Sideways and backward movement is allowed. Numbered sectors wrap around
(20 neighbours 5). Strict inner S17 neighbours inner S3, inner S2, T17 and outer
bull; beginner mode also allows T3 and T2. Players share the ball and continue
from its position on their next turn.

Player 1 initially attacks D6 and Player 2 D11. A legal move onto the attacking
goal scores. With own goals off, hitting your own goal leaves the ball still.
With own goals on, a legal move onto it scores for the opponent. A goal forfeits
remaining darts, resets the ball to the centre, and gives the conceding player
the next kick-off. Own goals can give the same player an extra visit. A round
ends once both players have had at least one visit; an extra own-goal visit does
not by itself advance the clock.

### Half-time and full-time

In Goals mode, half-time is due when either player reaches 2 of 3, or 3 of 5 goals.
In Rounds mode it is due at the midpoint, after any first-half stoppage rounds.
Always finish the current round first, then reset the ball, swap goals and let
the player who did not start the game kick off the second half. Odd round counts
put the extra round in the second half. Reaching the winning goal ends Goals mode
immediately, even if half-time was pending.

Rounds map to 90 minutes with a saved, slightly varied duration per round (±20% weighting). The clock advances in minutes and seconds at round boundaries, with each half ending exactly at 45 or 90 minutes. Each half
maps separately to 45 minutes for odd counts. Added rounds show 45+1′, 90+2′, etc.
Half-time, full-time and final-minute notices appear on the pitch. After the final
round and stoppage time, the higher score wins; ties use the selected tiebreaker:

- **Penalties:** one dart each directly at the assigned goal double, without moving
  the ball through neighbouring cells. Both players shoot before a result is
  decided. Repeat tied pairs until one scores and the other misses. Penalty totals
  are shown separately from match goals.
- **Golden goal:** resume from a centre kick-off; the next goal wins.
- **Draw:** end the match with equal scores.

Transitions occur after removing darts or selecting **Next turn**, preserving
undo during the current visit. State, distances, half, clock and scores survive
restarts.

### Input and layout

Manual scoring distinguishes inner and outer singles. Vision maps coordinates
to cells and pauses for confirmation within 1.5 mm of a wire. Confirm the actual
cell in the manual scoring dialog; repeated detector snapshots retain the
confirmation. Without coordinates, singles and bull-up cannot be guessed.

The pitch displays all 82 cells as nested rectangular bands and numbered wedges.
Its corners align with the 18/4, 15/2, 7/16 and 9/12 boundaries, giving exactly five
segments per side. **Display shape: board to pitch** continuously morphs the cells from circular
to rectangular; the ball, labels and highlights use that same transformation. It
sits, with the pitch help, behind the **?** beside **Hide dartboard**, so the pitch
gets the height.
Narrow scoring bands are widened visually for legibility, without changing the
cell boundaries used for scoring or their adjacency.

Click a pitch cell to inspect its neighbours under the selected movement mode;
this never records a dart. The **?** lists them. Arrow keys navigate cells,
Enter/Space selects, and Escape, clicking the cell again or **Follow ball** (floating
over the pitch while exploring) returns to the live ball. The current player's blocked
own goal is excluded when own goals are off. Inspection uses the backend's neighbour
graph, while live highlights use its current legal targets, including kick-off.

The manual-entry and wire-confirmation popup has a clickable round board, including
distinct inner/outer singles, plus a Miss button. **Use keypad** retains the existing
number buttons as an alternative. Vision coordinates remain in the original round
board coordinate system.

Goal nets sit immediately beyond the D6/D11 scoring cells and follow the morph. A compact match scoreboard beside **End game**, dark in both themes like the dartboard, shows both scores and the round-based clock (Goals mode shows the round count). The ball is a shaded black-and-white football. The reference dartboard starts shown in the right panel. **Hide dartboard**, at the right end of the End game row, hides the whole right panel: the current visit and **Next turn** join the scoreboard, and the guidance becomes one line beside who is throwing, so the pitch keeps its size. A one-dart visit, such as a bull-up or penalty, keeps the tile size and sits in the middle. Manual entry always keeps its round-board input.

The pitch and reference dartboard scale to available viewport height; small
screens place the compact board and input controls below the pitch.

## TV view and remote

The **TV view** integration (on by default; switch it off under Integrations)
shows Play without the sidebar on two pages, both linked from
**Integrations → TV view**:

- **`/tv`**, for the TV's browser: whatever local game is on, read-only, with no
  buttons. Between games it shows a practice board with the darts on the board, as
  detected by the vision engine Play uses, like OcheCore's live view: the darts
  and their total in the top row, as on the game screens, and the engine's
  readiness on the right. Nothing on the practice board is scored or sent to the
  integrations. While it is open, it keeps the read-only board feed open, as the
  Events screen does.
- **`/tv/remote`**, for a phone or tablet: Play itself (game list, setup, and the
  game) shaped for touch. The board stays on the TV, except for tapping the
  football bull-up dart. With manual input, dart entry stays open below the visit
  with large keys, followed by compact player cards. **Start game** floats over a
  fade instead of Play's full-width footer band.

Both pages follow the same game, so a game started on the remote or in Play shows
on the TV at once. Switched off, the integration's pages return 404.
`GET /api/local/live` returns the board's darts outside a game and the engine's
readiness, for the practice board.

This is Oche's custom soccer rule set, using the left/right D11–D6 field idea from
[GLD's football darts description](https://gldproducts.com/blogs/all/how-to-play-football-darts).
It does not use that article's American-football downs, touchdowns or extra points.
