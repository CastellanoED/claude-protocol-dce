---
paths:
  - "**/Biostatistics-UAB/**"
  - "/media/dce/extradrive1/Teaching/Biostatistics-UAB/**"
---
# Biostatistics UAB lessons (Catalan)
Applies to files under /media/dce/extradrive1/Teaching/Biostatistics-UAB/.

## L1. Language
* Theory, practicals, reading notes and exams are in Catalan.
* Seminar in-class hour and its deck are in English.
* Technical terms stay in English everywhere.
* Catalan text uses standard orthography (l·l, apostrophes, accents).

## L2. Session structure
* Every session follows four beats: a genetics problem with real numbers;
  the tool students already have; why it fails here; the new tool as repair.
* No "beyond this course" slides. Cut hard asides; name a needed term in the
  speaker notes.
* Verify every number in R before it goes on a slide.

## L3. Files and build
* Theory sessions ship deck, deck with notes, exam questions, and student exam
  questions. Seminars ship pre-read deck, in-class deck, reading notes and
  instructor guide.
* Build with `./build_session.sh "path/to/<code>"` in the `teaching-render`
  env. Check the rendered PDF, not the exit code.

## L4. Exam questions
* Spread correct answers across A to D. The correct option is not the longest.
* After any reorder, rewrite the answer-key references to option letters.
* No MCQ needs chained arithmetic; move that to the written question.

## L5. Revisions
* Show current text, the comment, and the proposal before editing.
* Grammar fixes only on the lecturer's own prose.
