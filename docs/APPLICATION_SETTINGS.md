# Desktop preferences

Open Settings with Ctrl+, and search by topic. The native launcher stores the global desktop profile in `logs/preferences/desktop.json` in this checkout. It is local, Git ignored and independent of .env, SQL roles and dataset journals. Embedded test windows use memory unless given an explicit directory.

A frozen Preferences object validates exact types and allowed values. JSON enables whole-profile validation before any value reaches Qt. The complete version 2 schema fits within 8 KiB. A legacy version 1 shape containing theme and a reduced-motion boolean can be read and upgraded on save. Unknown keys, versions, invalid geometry or malformed files fall back to defaults with a warning. Inspect the file before editing a preference or explicitly restoring defaults. A temporary sibling is flushed and replaced atomically. A save failure leaves the previous preferences intact. Separate desktop instances use last successful write semantics.

| Area | Default and behavior |
| --- | --- |
| Startup | Overview, no page or dataset resume. On next launch page resume overrides the startup page. Dataset resume stores only a local opaque ID and rechecks the snapshot and running isolated database. Reopen manually if unavailable. |
| Window | 1250 × 830, expanded where space permits. Close saves logical bounds and sidebar state. Restoration clamps to an available display. |
| Explorer | 50 rows in new sessions, also 25 or 100. No effect on bounded exports. |
| Feedback | Local save notices on, optional library confirmation off. Required confirmations remain enforced. |
| Appearance | Dark, standard motion, 100%, enhanced focus, normal contrast. Light and System apply immediately. |
| Charts | Classic palette, animated, legends, tooltips and compact supported axes. Accessible adds patterns. Axis detail never modifies Decimal values. |
| Monitoring | Poll every 3 seconds and debounce events for 850 ms. Poll choices are 3, 5, 10 or 30 seconds. Debounce choices are 850, 1500 or 3000 ms. Monitoring remains off on launch. |
| Performance | Sample every 3 seconds while Health is visible. Also supports 2, 5 and 10 seconds. |
| Reports | Documents where available, automatic preview on selection. Home and Downloads are supported. File type and resolution follow the approved source. |

Advanced → Restore default settings asks for confirmation. Only global choices and placement reset. Source files, credentials, library policies, active and previous versions, reports, monitoring history and operational consent are independent. Reopen the app for startup choices. The dataset retention boundary is fixed. Review the [library policy](DATASET_LIBRARY.md) before cleanup.
