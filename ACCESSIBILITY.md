# Accessibility

We want the reports and docs to be usable by everyone, including people using screen readers,
keyboard navigation, high zoom or high-contrast settings.

## What we do

- **Reports are text first.** `REPORT.md` is plain Markdown; every finding is a sentence with its
  evidence, not a chart or colour alone. Severity is always written out (Critical, High, Medium, Low),
  never shown only by colour or emoji.
- **HTML report** (`REPORT.html`): semantic headings, real tables with header cells, native
  `<details>` for expandable sections, no scripts, follows the system light or dark theme, and uses
  colours chosen for readable contrast in both.
- **Docs** use headings, lists and tables rather than images of text; diagrams in code blocks also
  have a prose description nearby.
- **The skill** can review voice agents for elderly callers, hard-of-hearing callers and callers
  speaking a second language, through its personas and design review.

## Known limitations

- Emoji are used as severity markers in Markdown reports and PR comments; screen readers announce
  them, and the severity word is also present.
- ASCII diagrams in the README and docs are read character by character by screen readers.
- The HTML report has not yet been audited with assistive technology.

## Report a barrier

Open an issue with the "Accessibility barrier" label, or use the bug report template and say what
you were trying to do, what assistive technology you use, and what got in the way.
