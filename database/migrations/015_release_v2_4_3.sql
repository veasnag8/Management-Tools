-- Migration 015: Publish SNA-Dubber v2.4.3 (Auto-detect MMS/VoxCPM2 Python venv & audio preview fix)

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
    '2.4.3',
    'https://github.com/veasnag8/Management-Tools/releases/download/v2.4.3/ToolDubber-Setup-v2.4.3.exe',
    E'SNA-Dubber v2.4.3 — Auto-Detect MMS/VoxCPM2 Python Environment & Audio Preview Fix\n1. Auto-detects Python venv with torch + transformers for facebook/mms-tts-khm & VoxCPM 2.\n2. Verified ⏯️ Khmer voice preview playback in VoxCPM 2 Studio, VoxCPM 2 Clone & Dialogue rows.\n\nកំណែថ្មី v2.4.3៖ ស្វែងរក Python environment (torch + transformers) ដោយស្វ័យប្រវត្តិ និងកែសម្រួលសំឡេងតេស្ត ⏯️ ឱ្យឮច្បាស់។',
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
