# DiskWise — Component Guidelines

## 1. Purpose

This document explains how to use the shared UI components in the DiskWise frontend.

The main goal is to maintain a consistent, accessible, reusable, and professional user interface across the application.

### Related design documentation

- `DESIGN_SYSTEM.md` — Contains design rules, colors, typography, spacing, and design tokens.
- `frontend/src/components/ui.tsx` — Main location for shared UI components.

**Important:** These guidelines have not yet been verified in a browser or test runner. Refer to the relevant implementation stage notes for verification status.

---

## 2. Component Import Rules

Unless otherwise specified, import shared components from:

```tsx
import { ComponentName } from "./components/ui";
```

Use the correct relative path for the file importing the component.

### Where to add new components

- Add new reusable UI components to `frontend/src/components/ui.tsx`.
- Do not create duplicate shared components inside individual pages.
- Keep page-specific styling separate from reusable component styling.

### Design token rules

Always use the existing design-system tokens.

Examples:

```tsx
bg-panel
text-mute
border-line
bg-ok/15
```

You can also use CSS variables:

```css
var(--...)
```

**Do not use raw hexadecimal color values in component styling.**

This ensures that shared components follow the same design system.

---

## 3. Shared Component Reference

### 3.1 General UI Components

| Component | Purpose | Usage guidelines |
|---|---|---|
| `Card` | Group related content under a title. | Supports `title` and `action` slots. Do not wrap every content block in a card. |
| `Tabs` / `TabPanel` | Switch between related read-only views of an object. | Supports keyboard navigation and lazy panel rendering. |
| `LinkButton` | Navigate to another page while looking like a button. | Supports route `to` or anchor `href`. Do not use it for actions that change data. |
| `Button` | Perform an action. | Use the correct button variant and descriptive action labels. |
| `Badge` | Display job, run, and validation status. | Displays an icon, status text, and matching color. |
| `Callout` | Display information, success, warning, or error messages. | Supports different message tones. |
| `ErrorNote` | Display a failed request. | Supports an error message and optional retry action. |
| `Warn` | Display non-fatal warnings. | Renders nothing when the warning list is empty. |
| `Empty` | Display an empty state. | Explain what is missing and what the user should do next. |
| `Spinner` | Show a short loading state. | Uses `role="status"` and the label `Loading`. |
| `PageHeader` | Display the heading area of a page. | Includes a title, short description, and optional actions. |
| `Stat` | Display an important measured value. | Use inside a `<dl>`. Values use monospace formatting. |
| `TableWrap` | Provide an accessible wrapper for tables. | Supports keyboard scrolling and a descriptive label. |

### 3.2 Button Guidelines

The `Button` component supports these variants:

| Variant | Purpose |
|---|---|
| `primary` | Main action that advances a form or section. |
| `secondary` | Supporting action. |
| `ghost` | Low-emphasis action. |
| `danger` | Destructive action. |

Rules:

- Use only one primary button per form or section.
- Use secondary or ghost buttons for supporting actions.
- Use danger buttons for destructive actions.
- Use descriptive action names.

Good examples:

- `Start training`
- `Upload FITS files`
- `Delete dataset`
- `Save settings`

Avoid unclear labels such as:

- `Submit`
- `Click here`
- `OK`

When an action is running, use the `loading` property. It displays a spinner and disables the button.

### 3.3 Tabs and TabPanel

Use tabs when users need to switch between related read-only views of the same object.

Requirements:

- Use `role="tablist"`.
- Support left and right arrow keys.
- Support Home and End keys.
- Render only the active panel.
- Load inactive panels only when selected.

This allows panels to load lazily and avoids unnecessary rendering.

The Image Inspector already uses this component pattern.

### 3.4 Badge

Use `Badge` to display statuses such as:

- `completed`
- `running`
- `failed`
- `queued`
- `cancelled`

The component displays:

- An icon.
- A status label.
- A matching color.

Unknown status values should use a neutral appearance instead of displaying an incorrect status color.

### 3.5 Callout

Use `Callout` for messages that need to be visible within the page.

Supported tones:

| Tone | Purpose |
|---|---|
| `error` | Failed operation or serious problem. |
| `warn` | Something needs attention. |
| `info` | Helpful information. |
| `success` | Successful operation. |

Only error callouts are announced by default using `role="alert"`.

### 3.6 Empty States

Use `Empty` when there is nothing to display.

A good empty state should explain:

1. What information is missing.
2. Why the area is currently empty, when known.
3. What the user can do next.

Optional properties:

- `icon`
- `action`

Avoid displaying only a message such as `No data available`.

### 3.7 Statistics

Use `Stat` for measured values.

Examples:

- Total images.
- Number of clusters.
- Model latent size.
- Training loss.
- Noise percentage.

Requirements:

- Place statistics inside a `<dl>` element.
- Display the numerical value in monospace.
- Use `compact` for long text values.

The Dashboard and Cluster Explorer already use this component.

### 3.8 Tables

Use `TableWrap` around tables.

Example:

```tsx
<TableWrap label="Model information">
  <table>
    <thead>
      <tr>
        <th>Model</th>
        <th className="num">Images</th>
      </tr>
    </thead>
    <tbody>
      {/* Table rows */}
    </tbody>
  </table>
</TableWrap>
```

Requirements:

- Provide a meaningful table label.
- Make the table region keyboard-scrollable.
- Use `className="num"` on numerical table headers and cells.
- Numerical values should be right-aligned and displayed in monospace.

---

## 4. File Upload Components

These components are located in separate files.

### 4.1 FileDropzone

Location:

`frontend/src/components/FileDropzone.tsx`

Purpose:

Allows researchers to select FITS files by dragging and dropping them or opening the file picker.

Features:

- Drag-and-drop support.
- Click-to-select support.
- Keyboard support.
- Returns selected files through `onFiles`.
- Supports multiple files.

Keyboard requirements:

- Enter opens the file picker.
- Space opens the file picker.

**Important:** File validation and uploading must remain the responsibility of the page or component using the FileDropzone.

### 4.2 SelectedFiles

Location:

`frontend/src/components/SelectedFiles.tsx`

Purpose:

Displays selected files before they are uploaded.

Features:

- Number of selected files.
- Total file size.
- Remove an individual file.
- Clear all selected files.

Use it together with `FileDropzone`.

---

## 5. Workflow and Progress Components

### 5.1 ProgressBar

Purpose:

Display the progress of an operation.

The progress value must be between:

`0` and `1`

Always display:

- A text description of the current operation.
- The progress percentage.

Do not show a progress bar without explaining what it represents.

### 5.2 StageRail

Location:

`frontend/src/components/StageRail.tsx`

Purpose:

Display ordered workflow stages with their current values and counts.

Each stage should contain:

- `label` — Name of the stage.
- `value` — Current count or measured value.
- `note` — Additional explanation.

Additional behavior:

- `blocked` explains what is missing or preventing progress.
- `href` links to a section within the current page.
- `to` navigates to another application route.

**Important:** Stage counts must come from actual application data. Never use invented or hardcoded counts to represent real research progress.

---

## 6. Confirmation Before Important Actions

### useConfirm

Location:

`frontend/src/components/confirm.tsx`

Purpose:

Ask the user for confirmation before destructive or expensive operations.

Use it before actions such as:

- Deleting a dataset.
- Deleting a model.
- Removing feature extraction results.
- Starting an expensive operation when confirmation is appropriate.

Usage:

```tsx
const confirmed = await confirm({
  title: "Delete dataset?",
  message: "Delete this dataset and its associated derived jobs?",
  confirmLabel: "Delete dataset",
  tone: "danger",
});

if (!confirmed) return;

// Continue with the deletion.
```

The confirmation function returns:

- `true` when the user confirms.
- `false` when the user cancels.

The confirmation message must clearly identify the object and explain the consequence.

**Never use `window.confirm()`.** Always use `useConfirm`.

---

## 7. States Every Interactive Component Must Support

Every interactive component must handle the appropriate UI states.

| State | Expected behavior |
|---|---|
| Default | Normal component appearance. |
| Hover | Clear visual feedback when the pointer is over the component. |
| Focus | Visible keyboard focus indicator. |
| Active | Feedback while the component is being activated. |
| Disabled | Reduced opacity and disabled cursor. |
| Loading | Loading indicator while an asynchronous action is running. |
| Error | Clear feedback when an operation fails. |
| Keyboard | The component must be usable through keyboard interaction. |

### Focus requirements

Use the global focus indicator:

- 2px visible focus ring.
- Consistent appearance across interactive elements.

### Disabled requirements

Disabled components should use:

- 55% opacity.
- `cursor-not-allowed`.

Do not rely only on color to communicate disabled or active states.

---

## 8. Do and Don't Rules

### Do

- Use one primary button per form or section.
- Use secondary buttons for supporting actions.
- Pair status colors with an icon and readable text.
- Use shared components instead of creating duplicate page-level components.
- Use design tokens for colors and styling.
- Provide visible keyboard focus.
- Display meaningful loading and error messages.
- Use `useConfirm` for destructive actions.
- Use actual application data for workflow counts.

### Don't

- Do not use `window.confirm()`.
- Do not use raw hexadecimal colors.
- Do not use the same bordered panel for every type of content.
- Do not place every block inside a Card.
- Do not use color alone to communicate status.
- Do not create decorative imagery for the research workspace.
- Do not add glow effects or gradients.
- Do not add emojis to the workspace.
- Do not use navigation components for actions that modify data.
- Do not create misleading loading, progress, or status indicators.

### Use the correct component for each purpose

| Requirement | Correct component |
|---|---|
| Group related content | `Card` |
| Display a measured value | `Stat` |
| Display tabular data | `TableWrap` |
| Display status | `Badge` |
| Display an error or warning | `Callout` |
| Display failed requests | `ErrorNote` |
| Display an empty area | `Empty` |
| Show loading | `Spinner` |
| Navigate | `LinkButton` |
| Perform an action | `Button` |
| Select FITS files | `FileDropzone` |
| Display selected files | `SelectedFiles` |
| Display workflow stages | `StageRail` |
| Show progress | `ProgressBar` |
| Confirm destructive actions | `useConfirm` |

---

## 9. Current Component Usage

The following components are already used in parts of the application:

| Page | Existing shared components |
|---|---|
| Image Inspector | Tabs and TabPanel |
| Models & pipeline | PageHeader and TableWrap |
| Cluster Explorer | Stat |
| Dashboard | Stat |
| FITS upload workflow | FileDropzone and SelectedFiles |

Use these existing implementations as references when extending the design system.

---

## 10. Known Gaps

The following items are not yet implemented or redesigned:

### 10.1 Toast Notifications

There is currently no shared Toast component.

A reusable toast notification system may be considered in a future development stage.

It should support clear success, error, warning, and informational feedback without interrupting the research workflow.

### 10.2 Profile Page

The Profile page has not been redesigned using the shared component guidelines.

### 10.3 Preprocessing Page

The Preprocessing page has not been redesigned using the shared component guidelines.

These pages should be reviewed during a future UI consistency pass.

---

## 11. Implementation and Verification Checklist

Use this checklist when implementing or reviewing shared components.

### Component consistency

- [ ] Shared components are imported from the correct location.
- [ ] New reusable components are added to the shared component library.
- [ ] Design-system tokens are used instead of raw hexadecimal colors.
- [ ] Existing component variants are reused.
- [ ] Duplicate page-level components are avoided.

### Accessibility

- [ ] Keyboard navigation works.
- [ ] Focus indicators are visible.
- [ ] Tabs support arrow keys and Home/End.
- [ ] Buttons have descriptive labels.
- [ ] Errors are announced appropriately.
- [ ] Tables have meaningful labels.
- [ ] Disabled and loading states are communicated clearly.

### Interaction behavior

- [ ] Hover and active states work.
- [ ] Async actions display loading states.
- [ ] Failed operations display useful errors.
- [ ] Destructive actions use `useConfirm`.
- [ ] Navigation and data-changing actions use the correct components.

### Design consistency

- [ ] Colors use design tokens.
- [ ] Typography follows `DESIGN_SYSTEM.md`.
- [ ] Spacing follows the shared design system.
- [ ] No unnecessary gradients, glow, emojis, or decorative imagery are introduced.
- [ ] Components remain usable on small screens.

### Verification

- [ ] Run frontend type checks.
- [ ] Run component tests.
- [ ] Run the production build.
- [ ] Test keyboard navigation in a browser.
- [ ] Test mobile layouts.
- [ ] Verify all interactive states in a real browser.

---

## 12. Final Guidelines

The shared component system should make DISKWISE consistent, maintainable, accessible, and easy to extend.

Every new page or feature should:

1. Follow `DESIGN_SYSTEM.md`.
2. Reuse existing shared components.
3. Use design tokens for all styling.
4. Support keyboard navigation.
5. Handle loading, error, and disabled states.
6. Use actual application data.
7. Avoid unnecessary decorative design.
8. Be tested before being considered complete.

**Important:** These guidelines describe the intended component behavior. Browser and automated test verification are still required before confirming that every component meets these requirements.