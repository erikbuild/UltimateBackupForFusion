# writing style

applies to **prose**: markdown docs, readmes, code comments that explain what/why, commit messages, changelog entries, pr descriptions.

does **not** apply to config files (`.env.example`, `Makefile`, `Dockerfile`, compose yml) where a banner or `# ── section ──` separator genuinely helps scanning - the user's preferred `.env.example` style uses both and is the house standard (see the `config-and-env` skill).

## rules

- lowercase unless it's a proper noun or starts a sentence
- no emoji unless the user asks
- no decorative arrows (`-->`, `==>`), no ascii art in prose
- no em dashes anywhere (prose, ui copy, comments, commit messages). the house writes a
  plain hyphen, a comma, or a new sentence. this is how the owner writes, and mixed
  punctuation across a repo reads as two authors
- no `Every Word Capitalised` markdown headings. `quick start`, not `Quick Start`
- tables and lists beat paragraphs. paragraphs are the exception
- say what things are, not what they aren't
- if a concept needs more than three sentences, either the concept or the code is too complex

## doc structure

every doc surfaces these in this order:

1. one-paragraph purpose
2. links (repo, manifests, dashboards, vault, urls)
3. commands table
4. env vars table (`var | required | default | description`)
5. key files table (`path | purpose`)
6. everything else

## never write

- `// removed X` next to deleted code. the diff shows it
- dead code kept "in case we need it". git history has it
- commit messages like `update files`, `wip`, `final`, `cleanup`
- filler words: `please`, `kindly`, `as you can see`, `it should be noted that`
- sentences that only make sense inside today's conversation or the current task scope. if a line would read as odd or irrelevant to someone opening the doc a month from now (e.g. "that's the right amount of setup on day one", "come back in a few weeks", "we'll fix this later"), don't write it. docs are read out of context by default

## ending punctuation

no trailing periods on bullet items unless the bullet is a full sentence.
  example: `- run tests` not `- run tests.`
