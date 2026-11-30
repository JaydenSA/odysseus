# ODYSSEUS feature update - 30 November 2026

## Automatic web search
- Dashboard no longer has a per-message Search toggle.
- Every `/api/chat` request attempts live web search before calling Atlas, including requests from older clients that send `web_search: false`.
- SearXNG remains configured through `ODYSSEUS_SEARXNG_URL`.
- `.env.example` now points to the local SearXNG service at `http://127.0.0.1:8081`.
- Search failures are returned as visible response notes and do not prevent normal chat.

## Document analysis
- Existing text and PDF attachment support retained.
- Added extraction for DOCX, XLSX and PPTX.
- Dashboard accepts these formats as binary attachments and enforces a 10 MB limit for binary documents.
- Added `python-docx`, `openpyxl`, and `python-pptx` to requirements.
- Attachment text remains bounded by the existing 40,000-character model-context budget.
- Scanned PDFs and image OCR are not supported yet.
- Attachment contents are still not persisted in conversation history.

## Verification performed in the editing environment
- 11 focused chat tests passed, including PDF, DOCX, XLSX and PPTX extraction and automatic search.
- 4 dashboard contract / JavaScript tests passed.
- Changed Python files compiled successfully.
- The complete test suite was not run. The editing environment lacks `aiosqlite`, which prevents some unrelated integration tests from importing.
