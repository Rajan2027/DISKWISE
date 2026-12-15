# DISKWISE — Design System

## 1. Implementation Status

<badge color="warning">Stage 3 in progress</badge>

The design system is being implemented in three stages.

| Stage | Scope | Status |
|---|---|---|
| Stage 1 | Design tokens, typography, layout, application shell and navigation | Implemented |
| Stage 2 | Shared components and page redesigns | Implemented |
| Stage 3 | Remaining pages and final improvements | In progress |

The following pages have been redesigned:

- Models & Pipeline
- Cluster Explorer
- Dashboard
- Datasets
- Dataset Detail
- New-data Inference
- Validation
- Reports
- Analysis History
- Sign-in and Sign-up
- Settings

Profile and Preprocessing still need their complete layout redesign.

**Important:** The redesign has not yet been visually tested in a browser. The development environment had no network access, so the application was not run and no screenshots were captured.

### Source of Truth

The main design files are:

| File | Purpose |
|---|---|
| `frontend/src/styles/tokens.css` | Design tokens and colours |
| `frontend/src/styles/shell.css` | Application layout and base styles |
| `frontend/tailwind.config.js` | Connects Tailwind colours to design tokens |

New frontend styles must follow these files.

---

## 2. Product Identity

DISKWISE is a scientific research workbench designed for astronomers.

Researchers use it to:

1. Upload FITS images of protoplanetary disks.
2. Preprocess astronomical images.
3. Train an autoencoder.
4. Extract latent embeddings.
5. Perform clustering.
6. Validate clustering results.
7. Generate research reports.

### Scientific Accuracy Rule

DISKWISE identifies **candidate morphological features, not confirmed planet detections**.

The interface must never suggest that clustering results prove the presence of planets.

All labels, descriptions, charts, and reports must maintain this scientific limitation.

---

## 3. Creative Direction

<text color="secondary" weight="medium" size="xs">DESIGN CONCEPT</text>

**Scientific Instrument / Observing Log**

The interface should feel like a carefully maintained scientific laboratory notebook.

Its appearance must be:

- Quiet and professional.
- Information-dense but easy to read.
- Precise and technical.
- Suitable for long research sessions.
- Focused on data and scientific evidence.

### Main Design Principles

- Use monospace typography for measurements and technical values.
- Display parameters and data provenance near their results.
- Avoid unnecessary decoration.
- Use restrained colours.
- Keep scientific claims accurate.
- Remove decorative imagery from the signed-in workspace.

The public Landing, Login, and Register pages can retain their existing visual artwork and styles.

---

## 4. Design Philosophy

Follow these five principles throughout the application.

1. **Data comes first:** Display dataset information, versions, random seeds, parameters, and provenance near the results.
2. **Show pipeline progress:** Navigation must follow the research workflow, using steps 1–5.
3. **Colour must communicate meaning:** Never use colour alone to communicate a status.
4. **Use the correct component:** Tables, forms, inspectors, and alerts must have different visual treatments.
5. **Never invent information:** Empty states must explain what is missing and what the researcher should do next.

### Brand Characteristics

- Precise.
- Restrained.
- Transparent.
- Scientific.

The writing style should be specific and technical. Avoid marketing language and exaggerated claims.

---

## 5. Colour System

DISKWISE uses CSS colour tokens.

The colours are stored as RGB channels so they work with both CSS transparency and Tailwind colour utilities.

Example:

```css
--bg: 14 17 21;
```

This allows:

```css
rgb(var(--bg) / .2)
```

Light theme overrides are defined on:

```css
.workspace-shell.theme-light
```

### 5.1 Colour Tokens

| Role | CSS Token | Dark Theme | Light Theme | Tailwind |
|---|---|---|---|---|
| Primary background | `--bg` | `#0E1115` | `#F6F4EF` | `ink` |
| Surface | `--surface` | `#15191F` | `#FFFFFF` | `panel` |
| Elevated surface | `--raised` | `#1C2128` | `#F0EDE6` | `raised` |
| Border | `--line` | `#2C333C` | `#D8D3C7` | `line` |
| Strong border | `--line-strong` | `#46505D` | `#AAA394` | — |
| Primary text | `--fg` | `#E6E9ED` | `#1C1F24` | `slate-100/200` |
| Secondary text | `--fg-2` | `#AFB7C1` | `#424952` | `slate-300` |
| Muted text | `--mute` | `#929CA8` | `#5C636D` | `mute` |
| Accent | `--accent` | `#D6A84F` | `#7D5106` | `accent` |
| Text on accent | `--accent-ink` | `#0E1115` | `#F6F4EF` | `text-ink` |
| Success | `--ok` | `#4CB782` | `#126A40` | `ok` |
| Warning | `--warn` | `#E08A3C` | `#8E4606` | `warm` |
| Error | `--bad` | `#F07670` | `#A52020` | `bad` |
| Information | `--info` | `#5AA0D6` | `#1E64A0` | `info` |
| Focus ring | `--focus` | Accent | Accent | — |

### 5.2 Colour Usage Rules

**Accent colour**

Use the accent colour only for:

- Primary actions.
- Active navigation items.
- Links.
- Keyboard focus indicators.

**Status colours**

Use status colours only for:

- Job statuses.
- Validation statuses.
- Success and error messages.
- Warning and information messages.

Never use status colours simply for decoration.

### 5.3 Accessibility and Contrast

The colour system was designed to meet WCAG contrast requirements.

The documented contrast calculations show:

- Body text: at least 4.5:1.
- Secondary text: at least 4.5:1.
- Muted text: at least 4.5:1.
- Accent and status colours: at least 4.5:1 against the documented backgrounds and 20% tints.
- Accent-button text: 8.6:1 in dark mode and 6.3:1 in light mode.

Warning and accent colours are similar in hue.

Therefore, warnings must always include an icon and descriptive text.

### 5.4 Chart Colours

Charts use colour palettes designed to support colour-vision accessibility.

- Main palette: Okabe–Ito.
- Additional colours: Two Tol palette colours.
- Noise and unassigned points: Neutral grey `#8B95A1`.

Charts use the same background, grid, and text tokens as the application.

The chart implementation is located in:

`components/Plot.tsx`

Charts must update when the user changes the application theme.

Lists must display the series name alongside its colour indicator.

---

## 6. Typography

DISKWISE uses two main font families.

| Font | Usage |
|---|---|
| IBM Plex Sans | Interface text, labels and descriptions |
| IBM Plex Mono | Numbers, IDs, random seeds, parameters and code |

The fonts are loaded through Google Fonts in `index.css`.

System fonts are used as fallbacks.

**Recommended future improvement:** Self-host the fonts so the application can work more reliably in offline research environments.

### 6.1 Typography Scale

| Element | Size | Weight |
|---|---:|---:|
| Page heading (H1) | 22px | 600 |
| Section heading (H2) | 18px | 600 |
| Body text | 16px | 400 |
| Secondary text | 14px | 400/500 |
| Navigation and tables | 14px | 400/500 |
| Labels and table headers | 12px | 500 |
| Large figures | 28px | 600, monospace |

Body text uses a line height of 1.55.

### Additional Rules

- Limit long-form text to approximately 70 characters per line (70ch).
- Use tabular figures in tables.
- Do not use all-capital letters for normal body text or navigation.

---

## 7. Spacing System

DISKWISE uses a spacing scale based on 4px.

| Token | Value |
|---|---:|
| `--space-1` | 4px |
| `--space-2` | 8px |
| `--space-3` | 12px |
| `--space-4` | 16px |
| `--space-5` | 24px |
| `--space-6` | 32px |
| `--space-7` | 48px |

Additional layout values:

- Page gutter: `clamp(16px, 2.5vw, 32px)`.
- Section spacing: 32px.

Use spacing tokens instead of introducing random values.

---

## 8. Grid and Container Layout

### Main Application Shell

The application uses:

- Fixed sidebar: 240px.
- Collapsed sidebar: 68px.
- Remaining space: Flexible main content.

### Content Width

- Maximum width: 90rem (1440px).
- Content is centred.
- Gutters are maintained on both sides.
- Data views can use the full available width.
- Long-form text remains limited to 70ch.

### Inspector Layout

Pages such as Cluster Explorer use:

- Main area for charts and data.
- Side panel for selected-item details.
- Side panel width: 20–24rem.

---

## 9. Border Radius

Different components use different corner radii.

| Component | Radius |
|---|---:|
| Buttons, inputs and badges | 3px |
| Panels and tables | 4px |
| Menus and dialogs | 6px |

Tailwind `rounded` and `rounded-lg` are mapped to these values through `shell.css`.

Do not introduce pill-shaped controls or large 12px+ card radii.

---

## 10. Shadows

DISKWISE uses only two shadow levels.

1. **Default:** No shadow. Separate elements using borders and surface colours.
2. **Overlay:** Use `--shadow-overlay` for drawers, menus and dialogs.

Do not use glowing shadows or decorative glow effects.

---

## 11. Iconography

The application uses:

`lucide-react`

Icon sizes:

- Navigation: 18px.
- Inline icons: 16px.
- Default stroke width.

Rules:

- Icons should support text labels.
- Icon-only buttons must include an `aria-label`.
- Do not use emojis.
- Avoid decorative icons without a functional purpose.

---

## 12. Image Guidelines

The signed-in research workspace must not contain decorative images.

Images should represent actual research data, such as:

- FITS previews.
- Mean cluster images.
- Medoid cluster images.

All research images must have meaningful alternative text.

Where appropriate, include:

- Image ID.
- Image scaling information.

The public Landing, Login, and Register pages retain their existing artwork and styles in `index.css`.

---

# 13. Navigation and Application Shell

The following components were implemented in Stage 1.

## 13.1 Sidebar Navigation

Navigation is divided into five groups:

1. Workspace.
2. Pipeline.
3. Records.
4. Reference.
5. Account.

The research pipeline uses numbered steps from 1–5.

### Sidebar Design

- Navigation row height: 44px.
- Active row uses an elevated background.
- Active row has a 2px accent bar.
- Active icon uses the accent colour.
- Collapsed sidebar width: 68px.

Below 896px, the sidebar becomes an off-canvas drawer.

The drawer must:

- Display an overlay.
- Support keyboard navigation.
- Close when the user presses Escape.

## 13.2 Top Bar

The top bar includes:

- Breadcrumb navigation.
- Theme toggle.
- User information.

Specifications:

- Sticky positioning.
- Height: 56px.
- Minimum touch target: 44px.

## 13.3 Form Controls

Base form controls use:

- Minimum height: 36px.
- `--line-strong` border.
- Accent focus border.
- 2px focus ring.
- Disabled opacity: 55%.

Base styles use `:where(.page-content)` to keep selector specificity low, allowing page styles and utility classes to override them.

## 13.4 Tables

Base table styling includes:

- 12px muted headers.
- Thin divider lines.
- Tabular numbers.

## 13.5 Keyboard Focus

Every interactive workspace element must display:

- 2px focus outline.
- `--focus` colour.
- 2px outline offset.

Keyboard focus must remain clearly visible.

---

# 14. Shared Components

Shared components were implemented in Stage 2.

Main implementation files:

- `components/ui.tsx`
- `components/confirm.tsx`
- `styles/components.css`

Usage instructions are documented in:

`COMPONENT_GUIDELINES.md`

## 14.1 Buttons

Supported variants:

| Variant | Purpose |
|---|---|
| Primary | Main action |
| Secondary | Secondary action |
| Ghost | Low-emphasis action |
| Danger | Destructive action |

Rules:

- Use one primary button per view.
- Minimum height: 36px.
- Support loading states.
- Show a spinner when loading.
- Set `aria-busy` while loading.
- Disable the button during loading.
- Dialog buttons use a 44px minimum height.

## 14.2 Card / Panel

The shared `Card` component provides:

- Border.
- Surface background.
- No shadow.
- 4px radius.
- Optional title.
- Optional action area.

Do not use a Card around every individual element.

## 14.3 Callout, ErrorNote and Warn

These components display messages.

They use:

- A 3px status-colour edge.
- Tinted background.
- Icon.
- Descriptive text in normal text colour.

Errors use:

`role="alert"`

`ErrorNote` supports an optional retry action through `onRetry`.

## 14.4 Badge

The `Badge` component displays statuses using:

- Icon.
- Status text.
- Background tint.

A running badge can animate its icon, but animation must respect reduced-motion settings.

## 14.5 Empty State

The Empty component supports:

- Title.
- Optional description.
- Optional icon.
- Optional action.

It must explain why no data is available and what the user can do next.

## 14.6 Confirmation Dialog

The `useConfirm` component uses the browser's native `<dialog>` element.

It provides:

- Focus trapping.
- Escape-key handling.
- Background interaction blocking.
- Cancel button first.
- Cancel button focused by default.
- Action-specific confirmation text.
- Danger styling for destructive operations.

It replaces `window.confirm` in:

- Dataset Detail.
- Analysis History.
- Models & Pipeline.

Outside the confirmation provider, it falls back to `window.confirm`.

## 14.7 Other Shared Components

| Component | Purpose |
|---|---|
| `TableWrap` | Accessible table container |
| `PageHeader` | Page title, description and actions |
| `StageRail` | Workflow progress |
| `Stat` | Display important numerical values |

These are used in Models & Pipeline, Cluster Explorer and Dashboard.

---

# 15. Page-Level Implementations

## 15.1 Datasets and Dataset Detail

The layout contains:

- Dataset list.
- New Dataset form.

On smaller screens, the layout changes from side-by-side to stacked below 1280px.

Shared components:

- `FileDropzone`
- `ProgressBar`
- `Badge`

File upload results display a status badge beside each filename.

The static Latest Model Training panel and duplicate activity list were removed from the Datasets page.

## 15.2 New-data Inference

The page uses a three-step workflow:

1. Run.
2. Files.
3. Review.

The StageRail is driven by actual application state.

The page contains:

- One form panel.
- Results displayed in a table.
- One panel for each observation.
- Cluster colour swatch and cluster name.
- Null morphology values displayed as `—`.

Cluster colours must match the Cluster Explorer.

## 15.3 Validation, Reports and Analysis History

These pages use:

- `PageHeader`.
- `TableWrap`.
- Right-aligned monospace numbers.
- Grouped form panels.

At widths of 1280px and above, robustness and sensitivity forms can appear side by side.

Additional requirements:

- Robustness readings use an icon and text.
- Explain whether results are uninformative or above baseline.
- Checklist progress is calculated from API evidence.
- Report downloads use `LinkButton`.
- The Open link also uses `LinkButton`.

The validation checklist displays the number of completed items with stored evidence.

## 15.4 Sign-in and Sign-up

On wide screens, the page uses two columns.

The information column explains:

- What DISKWISE does.
- The six pipeline stages.
- The scientific limitation that results are not planet detections.

The second column contains the authentication form.

Below 896px, only the form layout remains.

Additional requirements:

- No photography.
- Every input has a visible label.
- Password fields have a Show/Hide button.
- Sign-up requirements show whether they are met.
- Errors appear as inline alerts.
- The page follows the saved theme.

## 15.5 Settings

Settings are divided into four tabs.

| Tab | Function |
|---|---|
| Appearance | System, dark or light theme |
| Defaults | Research workflow defaults |
| Password | Change account password |
| Sessions & Activity | Review sessions and activity |

### Appearance

Theme selection supports:

- System.
- Dark.
- Light.

The selected theme is remembered on the device.

### Defaults

Research defaults are stored on the server for each researcher.

Supported settings include:

- Image viewer.
- Preprocessing.
- Training.
- Clustering.

Forms start with these defaults, but individual runs can use different settings.

### Password

Changing the password signs out every other session.

### Sessions and Activity

Provides access to session and account activity information.

## 15.6 Validation Checklist

Every unfinished checklist item must show:

- A Next Step link.
- The exact missing requirement.

The link takes the researcher to the relevant action on the same page or another page.

An item is marked complete only when the API contains stored evidence.

## 15.7 Image Inspector

The inspector uses two main columns.

**Left side:**
- Image viewer.

**Right side:**
- Overview.
- Pixel.
- Statistics.
- Quality.
- FITS Header.

Clicking the image reads the selected pixel.

Pixel coordinates use:

- Zero-based indexing.
- Lower-left origin.

Users can also enter coordinates using the keyboard.

All inspector views are read-only and load their data only when the corresponding tab opens.

## 15.8 Dashboard

The Dashboard includes:

1. Summary statistics.
2. Per-dataset table.
3. Latest clustering map.
4. Activity information.
5. Cluster sizes.
6. Model information.

The dataset table displays counts of:

- Preprocessing runs.
- Feature extractions.
- Analyses.

It also provides a derived next-step link.

All displayed figures must come from the API.

Do not use decorative thumbnails, invented statistics or sample data.

## 15.9 Cluster Profiles

The Cluster Explorer displays the mean radial profile for each cluster.

Features:

- Line chart.
- Optional ±1 standard deviation band.
- Cluster selection.
- Selected cluster line highlighted.
- Other cluster lines dimmed.

The colours must match the cluster map and cluster list.

## 15.10 Cluster Inspector Layout

The Cluster Explorer uses:

- Main column for the plot and cluster list.
- Sticky 24rem inspector on the right.

The inspector displays:

- Selected image.
- Cluster information.

Below 1024px, the inspector moves underneath the main content.

---

# 16. Remaining Stage 3 Work

The following items are still targets and must be completed.

| Task | Status |
|---|---|
| Apply `TableWrap` to remaining lists | Target |
| Add non-blocking confirmation notifications (toasts) | Target |

Profile and Preprocessing also require complete layout redesigns.

---

# 17. Motion and Animation

DISKWISE uses minimal animation.

| Interaction | Duration |
|---|---:|
| Hover | 120ms |
| Layout changes | 180ms |

The application uses one easing token:

`--ease`

Page transitions use a short fade.

### Reduced Motion

The application must respect:

`prefers-reduced-motion`

When enabled:

- Transitions are reduced to approximately zero duration.
- Animations are reduced or disabled.
- Framer Motion uses `reducedMotion="user"`.

Do not add decorative or continuously looping animations.

---

# 18. Responsive Design

The main structural breakpoint is:

`56rem (896px)`

Below this breakpoint:

- Sidebar becomes a drawer.
- Breadcrumb navigation becomes shorter.
- User name is hidden.

Page-level grids use Tailwind breakpoints:

- `sm`
- `md`
- `lg`
- `xl`

Do not simply shrink desktop layouts to fit mobile screens.

Layouts must adapt structurally.

---

# 19. Accessibility Requirements

<badge color="info">WCAG 2.2 AA target</badge>

The application aims to meet WCAG 2.2 AA accessibility requirements.

Required features:

- Skip link.
- Main landmark.
- `nav aria-label="Main"`.
- Visible keyboard focus.
- 44px touch targets in the application shell.
- Accessible text contrast.
- Status information that does not rely on colour alone.
- Reduced-motion support.
- Properly labelled controls.

**Verification limitation:** These requirements have not yet been verified through a complete automated or manual accessibility audit.

---

# 20. Shared Component Usage Rules

Reuse existing components instead of creating duplicate implementations.

Main shared components are located in:

`frontend/src/components/ui.tsx`

Available components include:

- `Card`
- `Badge`
- `Button`
- `Empty`
- `ErrorNote`
- `Warn`
- `Spinner`

New shared components should be added to `components/ui.tsx` or another appropriate file inside `components/`.

Do not implement shared interface components as page-specific CSS.

---

# 21. Prohibited Design Patterns

The following patterns are not allowed in the DISKWISE workspace.

| Prohibited pattern | Reason |
|---|---|
| Purple or blue gradients | Not part of the chosen scientific identity |
| Glow effects | Unnecessary decoration |
| Neon outlines | Distract from research data |
| Glass blur | Reduces visual clarity |
| Floating decorative blobs | No research purpose |
| Decorative icons | Add unnecessary visual noise |
| Emojis | Not suitable for the scientific interface |
| Identical rounded cards for everything | Makes different content types look the same |
| Pill-shaped components | Conflicts with the design system |
| Gradient text | Unnecessary decoration |
| Fabricated statistics | Damages research integrity |
| Sample data presented as real | Misleads researchers |
| Decorative animations | Distracts from research |
| Planet detection claims | Scientifically unsupported |
| Raw hex colours in new code | Breaks the shared token system |

---

# 22. Known Inconsistencies and Remaining Limitations

The following issues are documented and must be addressed or reviewed.

## 22.1 Profile and Preprocessing

These pages already use Tailwind design tokens and shared components.

However, their complete layouts have not been redesigned.

## 22.2 3D Disk Explorer and Public Pages

The following areas intentionally retain their own styles in `index.css`:

- 3D Disk Explorer (`.xp-*`).
- Landing page (`.lx-*`).
- Login (`.alma-*`).
- Register (`.gx-*`).
- Immersive public-page styles (`.immersive-*`).

These styles use the legacy `--dw-*` variables rather than the new design tokens.

## 22.3 Google Fonts

IBM Plex fonts currently load from Google Fonts.

Self-hosting them is recommended for offline research environments.

## 22.4 Testing

The redesigned application has not yet been run in a browser or test runner.

Therefore, visual correctness, responsive behavior, component interactions and accessibility remain unverified.

---

# 23. Final Design System Rules

Before implementing or modifying any DISKWISE frontend page, follow these rules:

1. Use the existing design tokens.
2. Maintain the scientific instrument / observing log identity.
3. Prioritize research data and provenance.
4. Use the shared components.
5. Follow the 4px spacing scale.
6. Use IBM Plex Sans and IBM Plex Mono appropriately.
7. Keep colours meaningful and restrained.
8. Support dark and light themes.
9. Follow responsive layouts.
10. Maintain keyboard accessibility.
11. Respect reduced-motion preferences.
12. Never fabricate research values.
13. Never imply confirmed planet detection.
14. Do not introduce prohibited visual patterns.
15. Test changes in a browser before marking them complete.

**Final objective:** Create a consistent, accessible and scientifically trustworthy research interface in which every visual element supports the researcher's workflow rather than distracting from it.