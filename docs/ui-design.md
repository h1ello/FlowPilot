# Workbench design and verification

The workbench is an operational UI: open into support tickets instead of a
marketing splash. The revised design draws on the public
[Google Gemini frontend design skill](https://github.com/google-gemini/demolab/tree/main/skills/gemini-frontend-design):
establish a purpose-specific visual direction, make typography and spacing
consistent, reserve color for meaning, remove decorative UI and inspect both
wide and narrow rendered layouts.

## Direction

- Retain the FlowPilot mark geometry; use a white navigation surface,
  cool blue-gray background, white data surfaces and a cobalt primary action.
- Use compact individual metric tiles with lightweight icon treatments. Native progress elements
  visualize the four ticket lifecycle groups from the current ticket list.
  Counts and proportions use real API data, including zero and empty states.
- Keep the approval queue visible and organize the draft and execution evidence
  through plain headings, a trace timeline and recognizable status labels.
- Use a responsive navigation row, readable touch targets, focus indicators,
  reduced-motion support and a stacked evaluation result list on small screens.
- Reuse the existing FastAPI static HTML, CSS and JavaScript. No new runtime
  dependency, font service, analytics, or external image request is needed.

## Verification

Run the existing backend and asset tests with the project's Conda environment:

```sh
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
node --check src/flowpilot/ui/app.js
```

Visual and interaction acceptance on a disposable, offline workspace used
Chromium with desktop 1440×900 and mobile 390×844 profiles. Additional 320,
768 and 1024 CSS-pixel widths were checked for document overflow. The browser
created a fictional invoice ticket, ran the offline Agent, approved its reply,
confirmed the approval control disappeared, searched and filtered tickets, and
ran the offline evaluation through all 34 result rows. The status progress
values matched the API-derived counts. The final browser pass had no JavaScript
errors or Content Security Policy violations. Captured screenshots use only
fictional records.

This is simulated touch-size browser coverage, not testing on a physical
phone. Real provider and external delivery confirmation logic is unchanged;
no live requests were sent during the visual verification.
