-- Migration 018: Publish SNA-Dubber v2.4.6 (Fix warm TTS daemon stderr deadlock)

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
    '2.4.6',
    'https://github.com/veasnag8/Management-Tools/releases/download/v2.4.6/ToolDubber-Setup-v2.4.6.exe',
    E'SNA-Dubber v2.4.6 — Fix Warm TTS Daemon Deadlock (Instant ⏯️ Playback)\n1. Fixed stderr pipe deadlock in MMS/VoxCPM2 daemon so ⏯️ never hangs on ⏳.\n2. Disabled tqdm stderr spam in daemon mode for faster startup.\n3. Includes Option 2 (Import SRT → Mute Original Video → Generate Voice).\n\nកំណែថ្មី v2.4.6៖ កែសម្រួលបញ្ហាគាំង ⏳ ពេលចុចតេស្តសំឡេង ⏯️ ឱ្យលេងភ្លាមៗ។',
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
