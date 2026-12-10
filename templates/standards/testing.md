# Testing Standards

Replace these starter standards with your repository's real expectations.

- Where tests live and the exact command that runs them.
- What kinds of validation a story must add (unit, integration, end to end).
- Rules that keep verification trustworthy: tests must not be weakened,
  skipped, or removed to get a run through. What that forbids and what it
  does not is the account of weakening below, which is the one statement of
  it.
- A test reads a value from where it is declared rather than holding it to a
  copy typed into the test. A declared value is a number, name, key or
  command, or a list of them, that this repository's configuration, schemas,
  workflow definitions, prompts, standards or code under test declare; a copy
  is that value written again in a test and compared with the declaration or
  with what the declaration governs. A copy turns a deliberate change to the
  value into a failing test with nothing broken. Read the value where it is
  declared, or supply your own in a fixture, and assert the behaviour it
  governs. Input a test supplies itself, a result worked out by hand for that
  input, and a test whose subject is a text checking what that text states
  are not copies. That last is about what a text says in words: a number,
  name, key or command a declaration holds stays a declared value even where
  the file declaring it is the test's subject, and a test holding it to a
  typed copy holds a copy. The word the code under test writes to report what
  happened, such as a status or the kind of an event, is a result worked out
  by hand when the test names the one its own input produces, even where a
  declaration lists the words that field may hold; a test holding that list
  itself to a typed copy holds a copy. A copy a change breaks is rewritten to
  accept any value, never retyped to the new one.
- The account of weakening, which reconciles the two rules above. Removing,
  skipping or loosening a test of behaviour the change keeps, to get a run
  through, is weakening, whoever does it and however small the test. Removing
  a test that meets one of the criteria below for a test that is not needed
  is not weakening in either of two cases: where a story the developer
  planned and approved to remove it calls for that removal; and where the
  story's own change is what made the test not needed, the stages of the
  workflow the run is under may carry a removal, and a verification of the
  run that passed asks for it, because a run whose verification has passed
  has nothing left to get through. Removal under those criteria never happens
  on a stage's own initiative, so a test the suite held before the run that
  is removed with neither of those asking for it, or that meets no criterion,
  is weakening. A test the run itself wrote is not one of those: where the
  criteria below say it is not needed it should not have been written, so the
  run takes it out, which needs no call from its story, is not weakening, and
  is not recorded as a removal. An existing test that an edit of the run's
  own made not needed has that edit undone rather than being removed. Neither
  is done where a verification first notices the test after a correction or
  repair pass returned to it, because a story that has come back from a fix
  is not sent back again for one first noticed then: that test, whether the
  run wrote it or the run's edit made it not needed, stays where it is and
  goes in the one brief described next. Any other existing test that meets a
  criterion, one that already met it before the run among them, stays where
  it is, and the run files one brief naming all it found, so that a story can
  be planned to remove them. Rewriting a copy that a change broke so that it
  accepts any value is not weakening either.
  What tells it apart from loosening an assertion is what the test still
  checks afterwards: the rewritten test still asserts the behaviour the value
  governs and still fails where that behaviour breaks, while a loosened
  assertion stops checking a behaviour the change keeps — it accepts an
  output that behaviour would never produce, or no longer fails where it
  breaks.
- A test is not needed when it only guards wording a past story already
  removed, unless that wording is a rule an agent tends to drift back toward;
  when another test asserts the same behaviour at the same point and fails in
  every case this one does; when it can no longer fail; when it tests the
  behaviour of a test helper; when it tests another test, reading its
  source, running it, or checking what it asserts, names or holds; or when it
  checks the wording of documentation prose. Documentation prose is prose
  that describes the system to whoever reads it: a readme and the other
  documents the repository keeps for people to read, a comment or other
  documentation written in the code, the usage text a command prints, and a
  reason or note a definition or configuration file carries for its reader.
  It is not what an agent is handed to act on — a prompt, a standard, a skill
  or a schema — nor what the code under test composes from what happened,
  such as a message, a log line or a commit. To check its wording is to hold
  which words or sentences it carries or leaves out; whether what it says is
  true is for the stage that judges the work to establish, and that such a
  check is not a copy, under the rule on copies, does not make it needed.
  Checking that it carries no secret, such as a token, a personal path or an
  account, that a reference in it resolves, such as a heading a message
  names, an anchor a link uses or a path a document names, or that a piece of
  it is present where a convention puts one, is not checking its wording; nor
  is a scan that holds source, code and prose alike, to a rule about what
  that source may name, such as that nothing names an internal hostname. A
  test that could pass by checking nothing asserts for itself that it has
  something to check, in its own body or in the helper or fixture it rests
  on, rather than leaving that to a test of its own. A test that is not
  needed is not written, and one the suite held before the run is removed
  only where the account of weakening above says it may be, by a run that
  records each test it removes with the criterion it meets, in these words,
  and why. So a story that removes wording gets no standing test that the
  wording is gone, unless the wording is a rule an agent tends to drift back
  toward: the stage that judges the work establishes the removal from the
  diff.
- Whatever the criteria above would say of them, these stay however they
  look. A test that is the only thing that would fail if a behaviour broke
  stays, however old it is. What documentation prose says is not a behaviour
  in that sense: a test is not kept for being the only one that would fail if
  what that prose says changed. A scan that enforces a written rule about how
  tests are written, across the whole suite, stays with its planted
  controls, wherever that rule is written. A scan that runs the same check
  over the same modules as another scan is the exception: the copy goes, and
  so does any control of it that repeats one the remaining scan already has.
  A planted control stays where its check reads something the repository
  ships rather than only input the test built for itself.
