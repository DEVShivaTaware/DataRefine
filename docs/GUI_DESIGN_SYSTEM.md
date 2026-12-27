# Desktop design system

## Layout and behavior

Theme.qml is the shared palette and motion source. The canvas uses #0B0F19, navigation #111827 and panels #151D2E. Indigo #6366F1 marks primary actions and cyan #22D3EE highlights net sales. Success, warning and error tokens are #10B981, #F59E0B and #EF4444. Pair color with a label. Panel edges use #26334B and keyboard focus uses #A5B4FC. Use Segoe UI with Qt system fallback and Windows MDL2 icons. Theme sizes are 12, 14 and 19 px with 16 px section spacing and 13 px panel corners.

Main owns the route and applies validated desktop preferences. Sidebar groups thirteen destinations. ActionTile provides keyboard focus, tooltips and an active marker. TopBar owns refresh and motion controls. PageFrame hosts retail routes. Separate loaders host tools and the generic workspace. Skeleton and the indeterminate indicator represent actual work. Heading renders plain text. Badge, Panel, Kpi, Breakdown and SlimBar keep status and presentation consistent.

The default window is 1250 × 830. Below 1060 px the sidebar folds from 228 to 68 px. At less than 790 px of available content, cards switch from four to two columns and supporting panels stack. Scroll vertically for the summary. The minimum window is 720 × 540.

## Profiling components

ProfilePage shares Kpi, Badge, Choice, Heading, Panel, SlimBar, Skeleton and
Notice with the earlier pages. Below 780 px of content width the section
buttons wrap to two rows and cards use two columns. ProfileTable supports
keyboard selection and keeps additional column metrics in the detail panel.
ProfilePlot loads a single canvas on demand. The panel uses violet bars,
cyan whiskers and amber dashed fences. Numeric labels accompany color.

The section and detail fades follow the shared 240 ms duration. Default
chart settings use 820 ms for bars and boxes, 550 ms for matrix reveal and
1150 ms for the area line. Motion preferences apply to both QML and ECharts.
Window resizing reflows the grid and resizes the canvas without changing
the data selection.

## Cleaning dashboard

CleanPage uses six navigation columns and four KPI columns, switching to
four and two below 790 pixels of page width. A persistent historical label
separates report refresh from execution. One chart occupies the active
panel. Use grouped bars for paired measurements and stacked bars for
flagged versus clear. Donuts require disjoint categories. The recovery
waterfall starts at the blank population. Final financial labels preserve
exact strings. AuditSteps supports focus, expansion and category filtering.
Lineage uses ten ordered tiles with symbolic privacy labels.

The global motion control governs counters, section fades, card expansion,
lineage entrances and chart animation. Resize reflows the page without
restarting the report worker. Skeletons indicate an outstanding read.

## Analytics components

BusinessPage uses a shared identity strip, six KPI positions, one active
chart, an interpretation note and a sortable aggregate table. Below 790
pixels of page width KPI cards reflow from three to two columns. Long
tables use pages of 25. Selection exposes plain-text details above the
rows. A warning retains the last verified timestamp on failed refresh.

Indigo denotes gross, coral cancellations and cyan net in monthly views.
Growth uses green and coral on opposite sides of zero. Missing comparisons
leave gaps. Legend items, zoom controls and Top N affect their chart.
The local ECharts instance receives new data in place. Reduced motion
suppresses counters, chart transitions and page fades.

## Motion

Qt's accessibility motion preference sets the initial mode. The lightning control overrides it for the session. Reduced mode disables the skeleton pulse and uses final values without entrance delays. Default timings use cubic easing for counters and sidebar movement.

| Interaction | Duration |
| --- | ---: |
| Hover | 140 ms |
| Sidebar and page fade | 240 ms |
| Card delay per position | 42 ms |
| Counters, supporting bars and donut | 930 ms |
| Monthly bars and lines | 850 and 1150 ms |
| Monthly data update | 760 ms |

## Reading the figures

| Indicator | Definition |
| --- | --- |
| Transaction lines | Retained records reconciled to loaded line count |
| Gross candidate sales | Sum of qualifying positive sale candidates |
| Net candidate sales | Gross less cancellation value |
| Identifiable buyers | Eligible customers with qualifying purchases |
| Product codes | Processed product dimension count |
| Countries | Distinct country groups in the analytical export |
| Data retention | Retained lines divided by raw lines |
| Description recovery | Recovered descriptions divided by original blanks, unavailable for zero blanks |

Show GBP in monetary headings and £ on display amounts. Preserve three decimal places on settled KPIs and tooltips. Compact monetary axis labels use £ with magnitude suffixes. Keep counts, percentages and transformed coordinates separate. Candidate sales differ from accounting revenue. See [business metrics](BUSINESS_METRICS.md).

Asterisks mark partial months. Click legend entries to hide series or drag the zoom range. The donut counts buyers by RFM segment. Country bars show the top five shares of gross. Product bars count codes needed to reach each cumulative gross threshold. Description bars compare blank counts. Historical pipeline timings are independent of the current refresh.

## Explorer components

Choice and SearchBox share focus, border and type tokens. FilterTray folds into a scrollable region. TransactionGrid animates selection once per row and reuses row delegates. LineDetails slides over the table. Page changes, completed queries, notices and the export toast use the shared transition. The table skeleton pulses only while waiting. Reduced motion removes the pulse and transition delays.


## Pipeline Monitor

The native timeline pairs stage colors with labels and keyboard-accessible expandable details. The cyan bar counts confirmed completed and cached stages. Readiness, history and bounded log tabs share the adjacent card, stacked below the timeline under 850 px of content width. Pause freezes the log viewport. The elapsed timer only runs while visible and active. Transitions and loading skeletons respect reduced motion. No chart process is added.

## Database and Reports

DeskPage shares the existing dark panels, heading hierarchy, native save prompts, motion preference, loading skeleton and status badges. Metadata cards fade in and the storage bars show table and index bytes. Relationships uses native selectable cards over one canvas, with the same links in a scrollable text list. DeskGrid recycles visible rows, scrolls wide projections horizontally and keeps monetary display formatting separate from source text. Reports uses category chips and a searchable list with an adjacent preview. At narrow widths the detail view occupies the list area until Back. A single active preview loader replaces superseded content. No new WebEngine view is created.

## Generic tables in Phase 19

Import dataset in the retail top bar opens the workspace. Use the bordered drop area or keyboard-accessible file button. The schema editor wraps controls and the cards switch from four to two columns on compact screens. Column labels and cell values use plain text. The workspace respects the shared motion preference. The local chart waits for the current render serial before becoming visible.


## Phase 20 desktop settings and health

Theme supplies dark, light and Qt system palettes, including surface, selection, focus and text tokens. Settings uses searchable sections and the shared InfoCard. A single DPI-aware content transform caps size at the 720 × 540 layout boundary. ECharts reuses its canvas, adjusts visual properties, and restores valid zoom and legend choices on an appearance change. See [accessibility](ACCESSIBILITY.md).
