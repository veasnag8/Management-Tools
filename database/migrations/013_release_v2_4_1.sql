-- Migration 013: Publish SNA-Dubber v2.4.1 (Unified Voice Library: facebook/mms-tts-khm + VoxCPM 2)

INSERT INTO public.app_updates (
    product_code,
    version,
    download_url,
    release_notes,
    checksum_sha256,
    is_mandatory,
    status,
    published_at
)
VALUES (
    'SNA_DUBBER',
    '2.4.1',
    'https://github.com/veasnag8/Management-Tools/releases/download/v2.4.1/ToolDubber-Setup-v2.4.1.exe',
    E'SNA-Dubber v2.4.1 — Unified Voice Library (facebook/mms-tts-khm + VoxCPM 2)\n1. VoxCPM 2 Studio: 10 built-in MMS Khmer presets (1. Piseth .. 10. Yeay Mao) + custom 11.+ cloned voices with ⏯️ preview & Default Timeline Voice.\n2. VoxCPM 2 Clone: Upload 5–10s audio, Test ⏯️ with Gemini 2.5 Flash Khmer Phonetic Bridge, and ➕ Post to List.\n3. Timeline & Dialogue Integration: Voice dropdowns, Bulk-Assign, ⏯️ line preview, and Khmer number-to-words normalizer.\n\nកំណែថ្មី v2.4.1៖ បន្ថែមបណ្ណាល័យសំឡេងរួម (MMS Khmer 10 សំឡេង + VoxCPM 2 Clone), ប៊ូតុង ⏯️ តេស្តសំឡេង និងការបម្លែងលេខទៅជាអក្សរខ្មែរ។',
    NULL,
    FALSE,
    'published',
    NOW()
)
ON CONFLICT (product_code, version) DO UPDATE SET
    download_url = EXCLUDED.download_url,
    release_notes = EXCLUDED.release_notes,
    is_mandatory = EXCLUDED.is_mandatory,
    status = EXCLUDED.status,
    published_at = NOW();
