# Work Plan: Mobile-Responsive Sidebar

## TL;DR

> **Quick Summary**: Add a collapsible sidebar that slides in on mobile with a menu button to toggle it.
>
> **Deliverables**:
> - Mobile sidebar with hamburger menu trigger in topbar
> - Slide-in animation with backdrop overlay
> - Close on backdrop tap or X button
> - Desktop sidebar remains visible always

---

## Context

### Original Request
User wants the chat app to be more responsive with a sidebar that can be opened to access settings/conversations on mobile.

### Interview Decisions
- **Toggle trigger**: Menu button (hamburger icon in topbar left)
- **Desktop behavior**: Keep sidebar always visible (no change needed)

---

## Work Objectives

### Core Objective
Add collapsible mobile sidebar with slide-in animation and backdrop overlay.

### Concrete Deliverables
- `src/pages/ChatPage.tsx`: Mobile sidebar state + toggle button in topbar
- `src/index.css`: Overlay + slide-in animation styles

### Definition of Done
- [ ] Hamburger menu button appears in topbar on mobile (<980px)
- [ ] Tapping hamburger slides sidebar in from left with overlay backdrop
- [ ] Tapping overlay or close button closes sidebar
- [ ] Desktop (≥980px): sidebar always visible, no hamburger needed

### Must Have
- Smooth CSS animation (no JS animation libraries)
- Backdrop dims the main content
- Accessible: focus trap, aria attributes, keyboard support

### Must NOT Have
- Sidebar visible on mobile by default
- Complex gesture handling beyond tap
- Additional state management libraries

---

## Verification Strategy

- **QA Tool**: Playwright (browser automation)
- **Scenarios**: Viewport resize to 375px (mobile) and 1024px (desktop)

### QA Scenarios

```
Scenario: Mobile sidebar - open
  Tool: Playwright
  Preconditions: Viewport set to 375x812 (iPhone-sized)
  Steps:
    1. Navigate to ChatPage
    2. Verify sidebar is hidden (translateX(-100%))
    3. Find and click hamburger menu button (aria-label="Open sidebar")
    4. Verify sidebar slides into view (translateX(0))
    5. Verify backdrop overlay appears (opacity: 1)
  Expected Result: Sidebar visible, overlay covers main content
  Evidence: .sisyphus/evidence/mobile-sidebar-open.png

Scenario: Mobile sidebar - close via backdrop
  Tool: Playwright
  Preconditions: Sidebar is open on mobile viewport
  Steps:
    1. Click backdrop overlay area
    2. Verify sidebar slides out (translateX(-100%))
    3. Verify backdrop disappears
  Expected Result: Sidebar closes, returns to previous state
  Evidence: .sisyphus/evidence/mobile-sidebar-close-backdrop.png

Scenario: Desktop - sidebar always visible
  Tool: Playwright
  Preconditions: Viewport set to 1024x768
  Steps:
    1. Navigate to ChatPage
    2. Verify sidebar is visible (no transform)
    3. Verify hamburger button is NOT present
  Expected Result: Sidebar visible, no hamburger needed
  Evidence: .sisyphus/evidence/desktop-sidebar-visible.png
```

---

## Execution Strategy

```
Wave 1 (Immediate - all implementation):
├── Task 1: Add mobile sidebar state + toggle button (ChatPage.tsx)
└── Task 2: Add overlay CSS + slide-in animation (index.css)

Wave FINAL (Verification):
└── Task F1: Playwright QA verification
```

### Dependency Matrix
- Task 1: None - can start immediately
- Task 2: None - can start immediately
- F1: Tasks 1, 2 - runs after both complete

---

## TODOs

- [x] 1. Add mobile sidebar state and toggle button to ChatPage.tsx

  **What to do**:
  - Add `isMobileSidebarOpen` state (default: false)
  - Add `toggleMobileSidebar` and `closeMobileSidebar` handlers
  - Add hamburger button to topbar (visible only on mobile via CSS)
  - Add `sidebar-backdrop` div that triggers close on click
  - Apply conditional classes: `chat-sidebar-open` to screen div when open

  **Must NOT do**:
  - Don't add hamburger on desktop
  - Don't change desktop sidebar behavior

  **Recommended Agent Profile**:
  - **Category**: `visual-engineering`
    - Reason: UI toggle and responsive behavior is frontend-focused
  - **Skills**: []
  - **Skills Evaluated but Omitted**:
    - `playwright`: Not implementing, only verifying

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (with Task 2)
  - **Blocks**: None
  - **Blocked By**: None (can start immediately)

  **References**:
  - `src/pages/ChatPage.tsx:456-509` - Current topbar structure to add hamburger button
  - `src/index.css:695-765` - Media query for mobile breakpoint at 980px

  **Acceptance Criteria**:
  - [ ] Hamburger button visible on viewport < 980px
  - [ ] Button uses aria-label="Open sidebar"
  - [ ] Sidebar state toggles on click

  **QA Scenarios**:
  ```
  Scenario: Hamburger button visible on mobile
    Tool: Playwright
    Preconditions: Viewport 375px wide
    Steps:
      1. Navigate to ChatPage
      2. Find element with aria-label="Open sidebar"
    Expected Result: Button found and visible
    Evidence: .sisyphus/evidence/mobile-hamburger-visible.png

  Scenario: Hamburger hidden on desktop
    Tool: Playwright
    Preconditions: Viewport 1024px wide
    Steps:
      1. Navigate to ChatPage
      2. Query for aria-label="Open sidebar"
    Expected Result: Button not found
    Evidence: .sisyphus/evidence/desktop-no-hamburger.png
  ```

- [x] 2. Add overlay CSS and slide-in animation to index.css

  **What to do**:
  - Add `.chat-sidebar-open` class on parent when sidebar is open
  - Add `.sidebar-backdrop` with: fixed position, full coverage, semi-transparent background, z-index below sidebar
  - Add `.chat-sidebar` transform: translateX(-100%) by default on mobile
  - Add `.chat-sidebar-open .chat-sidebar` transform: translateX(0) with transition
  - Add hamburger button styles (visible only on mobile via media query)

  **Must NOT do**:
  - Don't change desktop sidebar styles (already working)
  - Don't use JavaScript animations
  - Don't add unnecessary vendor prefixes (CSS is sufficient)

  **Recommended Agent Profile**:
  - **Category**: `visual-engineering`
    - Reason: CSS animations and responsive design is visual/front-end work
  - **Skills**: []
  - **Skills Evaluated but Omitted**:
    - `playwright`: Not implementing, only verifying

  **Parallelization**:
  - **Can Run In Parallel**: YES
  - **Parallel Group**: Wave 1 (with Task 1)
  - **Blocks**: None
  - **Blocked By**: None (can start immediately)

  **References**:
  - `src/index.css:114-142` - Current `.chat-screen` and `.chat-sidebar` styles
  - `src/index.css:695-765` - Existing mobile media queries at 980px

  **Acceptance Criteria**:
  - [ ] Sidebar slides in from left with 300ms ease animation
  - [ ] Backdrop overlay appears with semi-transparent background
  - [ ] Desktop: no change to existing behavior

  **QA Scenarios**:
  ```
  Scenario: Sidebar slides in smoothly
    Tool: Playwright
    Preconditions: Viewport 375px, sidebar closed
    Steps:
      1. Click hamburger to open sidebar
      2. Capture screenshot mid-animation
    Expected Result: Smooth slide from left, no jump
    Evidence: .sisyphus/evidence/sidebar-animation.png

  Scenario: Overlay dims main content
    Tool: Playwright
    Preconditions: Viewport 375px, sidebar open
    Steps:
      1. Open sidebar
      2. Check backdrop element is visible
    Expected Result: Overlay covers main content with rgba(0,0,0,0.4)
    Evidence: .sisyphus/evidence/overlay-visible.png
  ```

---

## Final Verification Wave

- [x] F1. **Playwright Mobile QA** — `visual-engineering`

  Viewport: 375px (mobile)
  - Open sidebar via hamburger → verify slide-in + backdrop
  - Close via backdrop tap → verify slide-out + backdrop gone
  - Verify hamburger hidden on 1024px desktop

---

## Commit Strategy

- **1**: `feat(chat): add responsive mobile sidebar with slide-in animation`
  - Files: `src/pages/ChatPage.tsx`, `src/index.css`
  - Pre-commit: `npm run build`

---

## Success Criteria

### Verification Commands
```bash
# Desktop - sidebar always visible
open http://localhost:5173  # Sidebar visible, no hamburger

# Mobile (resize to 375px) - sidebar hidden by default
# Click hamburger → sidebar slides in from left
# Click backdrop → sidebar slides out
```

### Final Checklist
- [ ] Hamburger button appears on mobile < 980px
- [ ] Sidebar slides in with smooth animation
- [ ] Backdrop overlay dims content
- [ ] Desktop unchanged (sidebar always visible)