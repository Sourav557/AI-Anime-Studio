# UI & Schema Audit

## Missing Screens Audit
1. **Voice Studio**: No (Voice selection currently in Settings). Phase 5 scope: Medium.
2. **Timeline Editor**: No (Script & Segments table currently used). Phase 5 scope: Large.
3. **Analyze Screen**: No (Detection integrated into Media & Import). Phase 5 scope: Medium.
4. **Asset Board**: No (Assets managed in Media & Import). Phase 5 scope: Small.

## Project Schema Audit
- **Stages list with per-stage status (`not_started | running | needs_review | approved | outdated | failed`) and progress/hash fields**: No. Phase 1 will add these fields with backward-compatible defaults.

## Hybrid Sidebar Structure Plan
**Pipeline Group (with status dot, progress bar, action pill):**
- Ingest → Media & Import
- Analyze → Media & Import (future split)
- Script → Script & Segments
- Voice → Settings / Voice config
- Assemble → Timeline (future)
- Render → Export / Long Video render
- Export → SEO & Export

**Tools Group (plain entries):**
- Shorts → Shorts Screen
- Thumbnails → Thumbnails Screen
- Diagnostics → Diagnostics Screen
- Settings → Settings Screen
