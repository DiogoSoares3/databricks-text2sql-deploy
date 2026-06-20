# Work Plan: Fix Mobile Panel Height Overflow

## TL;DR

> **Quick Summary**: Add height: auto to .chat-panel in mobile media query to prevent overflow on small viewports.
>
> **Deliverables**: One CSS rule in index.css

---

## Context

### Problem
On mobile viewport (375x812), the chat-panel is 995px tall and overflows the viewport. This causes the page to be scrollable in an unwanted way instead of the content scrolling within the panel.

### Root Cause
The `.chat-panel` has `height: 100%` from desktop styles, which causes a fixed height taller than the mobile viewport.

---

## Work Objectives

### Core Objective
Fix the panel height on mobile to prevent overflow.

### Concrete Deliverable
- Add `height: auto` and `min-height: 0` to `.chat-panel` in the `@media (max-width: 980px)` block

### Definition of Done
- [ ] On viewport 375px, the panel no longer overflows
- [ ] Content scrolls properly within the panel
- [ ] Desktop (≥980px) unchanged

---

## Execution Strategy

Wave 1 (Single task):
- Task 1: Add height reset to mobile CSS

---

## TODOs

- [x] 1. Add height: auto to .chat-panel in mobile media query

  **What to do**:
  - Edit `src/index.css`
  - Find the `@media (max-width: 980px)` block (around line 765-793)
  - After `.chat-sidebar { ... }` styles (line 777), add:
    ```css
    .chat-panel {
      height: auto;
      min-height: 0;
    }
    ```

  **Must NOT do**:
  - Don't change desktop behavior
  - Don't add any other changes

  **Acceptance Criteria**:
  - [ ] Viewport 375px: panel fits within viewport

  **QA Scenarios**:
  ```
  Scenario: Mobile panel fits viewport
    Tool: Playwright
    Preconditions: Viewport 375x812
    Steps:
      1. Navigate to app
      2. Check panel height doesn't exceed viewport
    Expected Result: No vertical overflow, content scrolls naturally
  ```

---

## Success Criteria

### Verification Commands
```bash
# Resize to 375x812
# No overflow beyond viewport
```

### Final Checklist
- [ ] Panel height is auto on mobile
- [ ] Content scrolls within panel
- [ ] Desktop unchanged