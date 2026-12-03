-- Migration 014: Publish SNA-Dubber v2.4.2 (Fix facebook/mms-tts-khm preview & auto-install dependencies)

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
    '2.4.2',
    'https://github.com/veasnag8/Management-Tools/releases/download/v2.4.2/ToolDubber-Setup-v2.4.2.exe',
    E'SNA-Dubber v2.4.2 — Fixed facebook/mms-tts-khm & VoxCPM 2 Preview\n1. Fixed ModuleNotFoundError: edge_tts when previewing facebook/mms-tts-khm voices in VoxCPM 2 Studio.\n2. Added automatic Python dependency bootstrap (transformers, torch, scipy, soundfile, librosa).\n3. Unified Voice Library (10 MMS Khmer presets + VoxCPM 2 Clone) with ⏯️ preview.\n\nកំណែថ្មី v2.4.2៖ កែសម្រួលបញ្ហា Error ពេលតេស្តសំឡេង facebook/mms-tts-khm និងដំឡើង library ដោយស្វ័យប្រវត្តិ។',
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
