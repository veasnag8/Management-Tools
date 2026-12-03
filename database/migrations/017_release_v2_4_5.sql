-- Migration 017: Publish SNA-Dubber v2.4.5 (Option 2: Import SRT + Mute Original Video -> Generate Voice)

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
    '2.4.5',
    'https://github.com/veasnag8/Management-Tools/releases/download/v2.4.5/ToolDubber-Setup-v2.4.5.exe',
    E'SNA-Dubber v2.4.5 — Option 2: Import SRT + Mute Original Video → Generate Voice\n1. Added Option 2 (Import SRT → Voice) alongside Option 1 (existing auto transcribe/translate).\n2. Added Mute Original Video toggle (បិទសំឡេងដើមពី Video) — auto-enabled on SRT import.\n3. Preserves exact SRT timestamps and generates Khmer voice using your selected Voice Library preset.\n\nកំណែថ្មី v2.4.5៖ បន្ថែមជម្រើសទី២ Import .srt រួចបិទសំឡេងដើមពី Video (Mute) និងបង្កើតសំឡេងខ្មែរដោយស្វ័យប្រវត្តិ។',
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
