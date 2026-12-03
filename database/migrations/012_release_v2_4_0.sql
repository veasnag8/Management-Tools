-- Migration 012: Publish SNA-Dubber v2.4.0 (VoxCPM 2 Voice Studio & Auto Update Center)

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
    '2.4.0',
    'https://github.com/veasnag8/Management-Tools/releases/download/v2.4.0/ToolDubber-Setup-v2.4.0.exe',
    E'SNA-Dubber v2.4.0 — VoxCPM 2 Voice Studio & Khmer Phonetic Bridge\n1. VoxCPM 2 Voice Studio: Create/Edit/Delete Character Voice Profiles (voice_profiles.json) & Test Khmer Voice Previews.\n2. Character-to-Voice Mapping: Assign VoxCPM 2 or Edge-TTS voices per dialogue row, bulk-assign speakers, and test single lines (▶️) with PITCH & VOICE SPEED.\n3. Auto Update Center: Startup & manual update check (/api/updates/check), SHA-256 verification, and mandatory force_update support.\n\nកំណែថ្មី v2.4.0៖ បន្ថែម VoxCPM 2 Studio, ការកំណត់សំឡេងតួអង្គតាមបន្ទាត់នីមួយៗ និង Auto Update Center ជំនាន់ថ្មី។',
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
