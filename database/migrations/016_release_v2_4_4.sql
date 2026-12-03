-- Migration 016: Publish SNA-Dubber v2.4.4 (Instant Voice Preview & Warm TTS Daemon)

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
    '2.4.4',
    'https://github.com/veasnag8/Management-Tools/releases/download/v2.4.4/ToolDubber-Setup-v2.4.4.exe',
    E'SNA-Dubber v2.4.4 — Instant Voice Preview & Warm TTS Daemon\n1. Added persistent warm TTS daemon (model stays loaded in RAM for <1s synthesis).\n2. Added StudioPreviewCache for instant 0ms playback on repeated ⏯️ clicks.\n3. Replaced slow librosa cold-start with fast FFmpeg pitch & tempo filters.\n\nកំណែថ្មី v2.4.4៖ បង្កើនល្បឿនតេស្តសំឡេង ⏯️ ឱ្យឮភ្លាមៗដោយមិនបាច់រង់ចាំយូរ។',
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
