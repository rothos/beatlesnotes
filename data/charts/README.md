# Chart transcriptions

One file per figure, named by its number: `121.1.chart` is Figure 121.1. When a file exists, the page
draws and plays the chart from it; "Show as typed" still shows Pollack's original. Figures without a
file fall back to the automatic reader in `site/static/js/charts.js`.

These are readings of Pollack's typed charts, made once by reading each chart together with the essay
text around it. They spell out what the typed charts leave to the eye: which lines are separate parts,
which notes sound together, the octaves, and where in the bar each note falls.

## Format

```
# I Am the Walrus, intro
#? anything uncertain, for a person to check (lines starting "#?" are reported, never shown)
meter 4/4
key A

system
caption (4 beats in the US, and 6 beats in the UK!)
chords             | B{V-of-V}*4 | -*2 |

system
voice "Topline"    | D#5 C#5 F#5   | B4 A4 D5 |
chords "Bassline"  | B A           | G F{V-of-V} |
```

**Lines**

- `# ...` a comment. `#? ...` a doubt worth a listen. A `#` inside a note name (`C#5`) is not a comment.
- `meter 3/4` the meter, if it differs from the note's (or the note has none). Optional.
- `key A`, `key f#` the key shown above the chart (lower case for minor). Optional.
- `skip <reason>` (alone in the file) this figure is not music to draw: a form diagram, a table, prose.
  The page shows only the typed version.
- `system [label]` starts a new system: rows that sound together, drawn one above another. The label,
  if any, is shown above it ("Verse", "m. 9").
- `caption <text>` a remark shown under the current system.
- a row: `<role> ["Label"] [contour]  pickup | bar | bar | ...`

**Roles**

- `chords` chord symbols, spelled as Pollack spells them: `E`, `e` (lower case = minor), `E7`, `f#`,
  `b-flat`, `G#dim7`, `D/F#`, `Esus4`, `Aaug`, `Cmaj7`, `e-half-dim7`.
- `bass` a bass line: notes with octaves (below).
- `voice` a melody or inner line: notes with octaves.
- `words` beat counts, accents or cues lined up with the bars: drawn, never played. Join words that
  belong to one event with `_` (`resume_hook`). Don't copy song lyrics into a file: leave a lyric line
  out (the typed version on the page still shows it) and note `# lyrics as typed by Pollack are
  omitted here`.

The label in quotes is what the row is called on the page ("Topline", "Bassline", "Paul"). Leave it
out when Pollack doesn't name the row. `contour` draws a line of notes at heights that follow the
tune (use it where Pollack drew the tune as a graph, notes placed higher and lower on the page).

**Events** inside a bar are separated by spaces:

- a note: letter, optional accidental, octave. `C4` is middle C; `B3` is just below it. Accidentals:
  `#`, `b`, `n` (natural, drawn ♮: use it where Pollack writes "-nat"), `##`, `bb`. `F#5`, `Bb3`, `Fn4`.
- notes sounding together: join with `+`, e.g. `A3+A4`.
- a chord symbol (in `chords` rows).
- `-` holds what came before (a tied note, a held chord). It rings on, except that a chord held into a new bar is struck
  again, softly.
- `r` silence.
- `~` before a chord symbol, for a suspension resolving (`F#sus4*2 ~F#*2`): the notes it shares with the chord before
  ring on, and only the others move. Without it the whole chord is struck again, which is right in many charts, so use
  it one chart at a time, by ear.
- a word (in `words` rows).

**Departures from Pollack.** `differs <text>` puts a line under the chart, "Differs from Pollack: ...". Use it
whenever the chart changes a note, chord or numeral he typed, or adds one. Octaves, rhythm, held blanks and
respelled chord names don't need it (the About page covers those).

**Notes.** `note <text>` puts a line under the chart, "Note: ...", for something of ours to say about a chart that is
left as he typed it (Something's bridge, 178.4). His essays refer to his bars by number, so don't regroup them.

**Timing.** By default the events in a bar share it equally. Two things override that, with `*n`
(n beats): a rhythm that is actually marked (holds like `C - - -`, a beat-count or accent row, the
essay text saying so), and typed columns that clearly line up with the beat. In "|B A G#  |", eight
columns to a 4/4 bar, the notes are on beats 1, 2 and 3; they are not a triplet. Three, five or six
events in a bar should almost never be equal shares: look at the columns, and at the record if they are
unclear. Keep equal shares where the columns are loose (long chord names push things along) or where a
chart's comments say so. Michelle's intro (82.1) is in equal notes on purpose: leave it.
`C5*2 Bb4 Ab4` in 4/4 is a half note then
two quarters; events without `*n` share whatever is left equally. Events before the first `|` are a pickup, one beat each unless marked. Every row of a system
must have the same number of bars; use `-` for a bar where a part holds, or `r` for one where it is
silent. Line rows up by meaning, not by spacing.

**Bar marks.** `[5]` at the start of a bar prints a small mark above it: use it for measure numbers,
iteration counts ("1", "2", ... over repeats) and rehearsal letters, which never get a row of their
own. Put marks in the first row of a system. `| [5] D A | E |`.

**Bar lengths.** `<3>` at the start of a bar makes that bar 3 beats long, for a 3/4 bar in a 4/4
song (or `<2>`, `<5>`...). Use it where Pollack counts the bars out (4 3 4 3) or says the bar is
short or long. It can go with a mark: `| [3] <3> D A |`.

**Annotations.** `{...}` after an event (before or after `*n`) is a roman numeral or analysis
label drawn under it: `f{i}`, `b-flat{iv 6/5}`, `E{V7}`, `D{IV7}`.

## Transcribing

Read the typed chart with the paragraphs before and after it: Pollack usually says what the lines
are ("the bassline", "parallel tenths", "the topline"). Keep everything he wrote that can be shown,
and add only what the chart plainly implies (say so in a `#` comment when you add a note he didn't
type). Choose octaves that make musical sense for the part: melodies usually C4-G5, bass lines
E2-D3, inner voices between. Rhythm: equal shares unless marked or clear from the columns (see Timing).

Spell chords so the reader understands them; if Pollack's wording isn't understood by the checker
("E added 6th"), use the nearest standard symbol (`E6`) and keep his wording in a comment. Charts
that are tables, form diagrams, lists of sections or prose get `skip`. A chart of only chord
symbols needs no comments beyond its first line.
