# Phase 21 Windows accessibility verification

Tests used the native PySide6 application, temporary preferences and synthetic imports. Screenshots in logs/qa21 are private. Use the local gallery for visual review. A screenshot records one state and cannot establish a correct focus order or spoken announcement.

| Workflow | Evidence and limitations |
| --- | --- |
| Sidebar and content | The native soak navigated all 13 routes by changing the page property. Native keyboard tests used Ctrl+comma, Ctrl+F, Tab, Shift+Tab and F1. The initial shortcut test failed once before Settings was visible. Requiring an active window before input removed that ambiguity. Navigation by property is separate from keyboard traversal. |
| Zoom and color | Captured Dark, Light, System, high contrast, reduced motion, 120% controls, minimum window and expanded desktop. System followed the observed Windows scheme. No OS theme or display setting was changed. Mixed DPI monitors and an external live scheme transition remain unverified. |
| Import | The isolated harness invoked the application's file picker. Windows controls in its own process selected an XLSX worksheet list and a CSV schema. Cancellation retained library state. An unsupported control character was rejected. |
| Confirmation | Escape cancelled a duplicate-removal import proposal, archived entry removal and restore-defaults dialog. Source and managed entry remained available. The restore dialog returned focus to the settings search. Qt confirmations explicitly focus Cancel on opening. |
| Export | A real save picker selected an existing temporary CSV. The separate Qt overwrite confirmation received Escape. The original bytes survived. A new destination received a nonempty CSV. No production file was an export target. |
| Retired generations | Phase 21 controller integration rejected an incorrect generation and removed the eligible copy. The earlier Phase 20 native confirmation was not independently repeated for this specific operation. |
| Indicators and chart alternatives | Reviewed text status, badges, progress labels, keyboard choices, accessible row names, exact numerical cards and tables. ECharts ARIA and patterns support the accessible palette. No claim that assistive software reads every canvas label. |

Several early harness attempts failed to find a QML ID, target the correct Windows edit control, or dismiss the separate overwrite window before testing a different modal. The latter left focus in Replace CSV. The corrected run addressed that window directly, observed the modal Cancel button in focus, and passed. These attempts are retained in the local logs.

Before release, complete a Windows Narrator walkthrough with a keyboard-only user. Verify chart summaries, tab order in popups and virtualized tables, restoration after all dialogs, live error announcements, long labels and multiple DPI configurations. No WCAG or screen-reader certification is implied.
