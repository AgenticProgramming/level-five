# Testing Standards

Replace these starter standards with your repository's real expectations.

- Where tests live and the exact command that runs them.
- What kinds of validation a story must add (unit, integration, end to end).
- Rules that keep verification trustworthy: tests must not be weakened,
  skipped, or deleted to make a story pass.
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
  typed copy holds a copy. A copy a change breaks is rewritten to accept any
  value, never retyped to the new one.
