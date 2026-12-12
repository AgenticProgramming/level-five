---
name: file-a-brief
description: File a story brief into the harness outbox. Use when the developer wants a harness improvement, a defect or any other piece of work written up and filed so it can later be planned into a story, or when they ask you to file the brief you have just written.
---

# Filing a story brief

A brief is a pre-planning artifact: one piece of work, the case for it, and
the evidence behind it. It is filed under one of the kinds its repository's
list declares — the repository's own where its configuration names one, the
harness's where it does not — and only some of those kinds are defects: work
nobody has built is a brief like any other.

Filing one puts it in the harness's durable local queue, from which it reaches
a tracker when that queue is next drained. **Nothing executes a brief and
nothing is authorized by one.** It becomes work only when the developer plans
it into a story through `l5-plan`'s interview, and the mandate is conferred
when the developer approves the plan that interview writes — at the end of the
interview, or later when running the story offers it. So a brief nobody wants
costs a human reading it and
deciding no — which is why filing one on the developer's word is safe, and why
filing one they did not ask for is not.

## What you are filing

`schemas/story-brief.schema.json` in the harness checkout is the shape. It
states every part a brief carries, which of them are required, and why each
part is where it is. The kinds a brief's category may name, with what each
means and which of them are defects, are stated in the target repository's own
list where its `.harness/config.yaml` names one under `brief_categories_file`,
and otherwise in the harness's own list,
`schemas/brief-categories.vocabulary.json` beside the shape. Read the shape and
the list in force rather than working from memory, and take a brief's parts and
its kinds from them rather than from this skill.

### The slug

The slug is part of what the brief is **filed under**, so two writings of one
piece of work must derive the same one or the second is filed as a duplicate.
Derive it by the rule the harness states:

- Name the work itself — the defect, the missing behaviour, the structure to
  be changed — and name neither the fix nor the file.
- Three to six words, lowercase, hyphen-separated, no digits unless the work
  is genuinely about a particular number.
- Describe it in the most general terms still true of this work and not of its
  neighbours.

### The title

The title is prose, and it is deliberately not part of what the brief is filed
under — which is what makes it safe to rewrite in the tracker later, where a
rewritten slug would file a duplicate. What it must say is the behaviour the
finished work produces, written in the present tense as though it already
held. That is the rule whatever kind of work the brief reports, a defect or
not: `l5-status shows what each queued brief is waiting on`, not `l5-status
says nothing about why a brief is stuck`.

Two things come with it. The behaviour has to pick this work out from the work
beside it — `The queue report is better` is an end state that fits anything, and
a title that vague is underspecified rather than badly framed, so make the
behaviour sharper instead of reaching back for the fault. And where the brief
reports a defect, open the body by saying what is wrong today in plain terms:
that is the case for the work, the file:line evidence follows in the paragraphs
after the opening, and `category` and `severity` are the fields a board sorts
on to know something is broken.

### The body

The body opens with one to three paragraphs of plain English: what is wrong
or wanted, what the work does about it, and what it deliberately leaves
alone. Write them for a developer who does not know the harness intimately —
the brief is read in a terminal when it is approved, then again on a board
and again by whoever plans it, and each reading pays for an opening that
needs the harness's vocabulary to follow. Keep the paths, the stage names,
the check names and the field names for the paragraphs after the opening,
where the file:line evidence also belongs; a reader who wants them finds
them there, and a reader who does not is not stopped by them.

What the body says the work leaves alone must be something that is right as
it stands. A defect you know of that this brief does not take on is not
listed among the things to leave alone; it is written up as a brief of its
own, shown to the developer and filed on their word like this one.

### The area

A brief may name the `area` of the system the work concerns. The vocabulary of
areas is the **target's own document**, in its standards directory — read it
and propose one name from it, spelled exactly as that document spells it. The
harness holds no vocabulary of its own and resolves no name against one, so
there is nothing to look the name up in but that document.

- Propose exactly one, and where the work touches two, the one it would land
  in.
- **Never invent a name that is not in the document.** The list grows by the
  developer editing it, so that one part of the system does not end up under
  three spellings.
- **Proposing none is a correct answer.** Where no declared name fits, and
  where the target declares no areas at all, leave it out and say so — a wrong
  area is worse than a missing one, because a missing one is reported and a
  wrong one is silent and misfiles the work for everyone who filters later.
- Do not derive it from the paths. Many areas share a file, and the file a
  brief names is often the module everything passes through.

Show the area you propose to the developer with the rest of the brief, below,
and take a correction or a "none" for an answer: the name goes on the brief
only because they approved it.

### What it waits on

Where the work cannot start until something else is done, the brief names
that under `blocked_by`, a list in which each entry names exactly one of two
things:

- `{"key": "<key>"}` — an item already filed, by its key exactly as the
  tracker gave it (for GitHub, the issue's address; for GitLab, the issue's
  address, or its number, or `#` and its number, for an issue in the same
  project). The key is not checked when the brief is filed, so copy it rather
  than retype it.
- `{"slug": "<slug>"}` — another brief this harness holds, queued, being sent
  or already filed, by its slug. Use this for a brief you are filing in the
  same session, before it has a key.

It is optional and changes nothing about what the brief is filed under, so
adding or editing it never files a duplicate. **Filing refuses** an entry
naming both or neither, and a slug that names no brief this harness holds,
more than one, this brief itself, or a brief that already waits on this one;
the refusal says which and why. A brief waiting on a slug is held back until
that brief reaches the tracker, and is then filed with each dependency
recorded on the tracker. If a sweep reports that a dependency was recorded
only weakly, pass that line on as it is: the brief was filed, and the
dependency is not what it seems. Show what you propose under `blocked_by`
to the developer with the rest of the brief.

### The paths, and where the evidence goes

**The paths a brief carries are bare repository-relative paths**, with no line
number, column or selector appended. That is mechanical rather than stylistic:
a path carrying a line number is filed under a marker no later query asks
about, which defeats the already-filed check for everyone who comes after you.

Line-level evidence is the standard and it belongs in the **body**, cited as
`file:line`, where a person reads it rather than a script searching for it.
Work that does not exist yet has no line to cite and needs none; make its case
from what the system does instead.

## Filing it

1. **Write the brief** as a JSON document satisfying the schema.

2. **Show it to the developer** and ask whether to file it. Show the whole
   brief — the title, the slug, the category, the severity, the confidence,
   the effort, the workflow, the area you propose, what it waits on and the
   body — not a
   summary of it, because what is filed is what they are agreeing to. Put
   the body's plain-English opening first, above the fields, so the
   developer reads it before anything else: what they approve is what they
   read first, and they are reading it in a terminal, not in the code. Say
   outright where you propose no area and why, so that answer is one they can
   confirm rather than something they have to notice is absent. Do not file it
   until they say so.

3. **Write the document to a file** the session can write to, and pass its
   path to the entry point:

   ```
   "$L5_INTERPRETER" "$L5_HARNESS_ROOT/orchestration/brief_filing.py" <path-to-the-document>
   ```

   `L5_INTERPRETER` and `L5_HARNESS_ROOT` are set for you by the command that
   started this session: the interpreter running the harness, which starts
   the entry point on every system, and the harness's own directory. If
   `L5_HARNESS_ROOT` is not set, the entry point sits beside this skill's own
   plugin directory, at `${CLAUDE_PLUGIN_ROOT}/../orchestration/brief_filing.py`.

   The entry point holds no judgement of its own: it validates the brief,
   refuses a workflow the harness does not define, derives the identity the
   brief is filed under, asks what is already filed, and enqueues once for a
   brief that survives all of that. **Exit status zero means a brief was
   enqueued and non-zero means nothing was.**

4. **Remove the document** once the entry point has answered. It is an input
   to the filing, not a record of it; the queue holds the record.

5. **Report what it said, and report a drop as a drop.** Read the status
   rather than the prose to decide whether anything was filed, and then say
   which of these happened:

   - filed, with the key it was filed under, which is the local queue's: the
     tracker gives the brief a key of its own when it is sent;
   - already filed — a tracker reported it, and the report names that item by
     the tracker's key and title;
   - already filed by this harness — this harness's own record holds it
     landed, so this harness filed it and a provider named what it holds,
     which the report names by the tracker's key;
   - already queued — this harness holds it written down, waiting or being
     sent by a sweep, under the queue's key the report names, and the report
     also names the item an earlier attempt already made on the tracker, where
     one did;
   - malformed, naming the field that failed;
   - the brief shape, or the list of kinds it is held to, could not be read,
     naming the file — the brief itself was not judged;
   - naming a workflow the harness does not define;
   - names a kind the list records as replaced — say which kind replaced it,
     and that the brief should name that kind instead;
   - the local queue's entries could not be judged — the harness's own entry
     shape could not be read, naming the file, and nothing was filed over the
     entry that is there;
   - names what it waits on in a way that cannot be filed — pass on which
     `blocked_by` entry and why, and correct it with the developer;
   - dropped by the queue, which is an item that was lost and never a key.

   Every one of these reports names the brief. Pass that name on, and use it
   wherever the brief is named afterwards, such as in a plan's entry for the
   gap the brief carries: its title and the key the report gives for it, the
   tracker's own where there is one, and otherwise the queue's, said to be the
   queue's. A brief that was refused or lost is held nowhere, so it has its
   title alone and no key.

   If the entry point says dedupe did not run, say so: the brief was filed
   anyway, and it may duplicate something already filed elsewhere. If it says
   dedupe ran in part, say which of the brief's paths it names as not checked
   and why: the paths it did check are settled, and a brief like this one may
   already be filed against one it did not.

   If the entry point says the tracker reports items filed under a kind the
   list of kinds neither declares nor records as replaced, pass that line on
   as it is: it names the kind, the items and the file to record it in, and
   nothing was held back on its account.

   If the entry point says, beneath the key, that the brief was filed over a
   terminal failure, pass that line on as it is: the local queue held that key
   failed, and filing it again overwrote the failed entry's attempts and last
   error, which were the only record of why filing it kept failing.

Nothing you file here reaches a tracker by itself, and nothing about a brief
already filed is changed by filing another. Say that plainly rather than
implying the work has been picked up.
