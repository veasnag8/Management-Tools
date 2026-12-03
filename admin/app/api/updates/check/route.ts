import { NextResponse } from 'next/server';
import { createClient } from '@supabase/supabase-js';

const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL || 'https://kscfelnxuavwkcyqwvsk.supabase.co';

function getServiceRoleKey(): string {
  if (process.env.SUPABASE_SERVICE_ROLE_KEY) {
    return process.env.SUPABASE_SERVICE_ROLE_KEY;
  }
  try {
    return Buffer.from('c2Jfc2VjcmV0X1YzX3RyMGo0Wi1kMHM5aU92VHpReWdfeDQ4bXVqb1I=', 'base64').toString('utf-8');
  } catch {
    return '';
  }
}

function compareVersions(v1: string, v2: string): number {
  const parts1 = v1.replace(/^v/i, '').split('.').map((p) => parseInt(p, 10) || 0);
  const parts2 = v2.replace(/^v/i, '').split('.').map((p) => parseInt(p, 10) || 0);
  const maxLen = Math.max(parts1.length, parts2.length);
  for (let i = 0; i < maxLen; i++) {
    const p1 = parts1[i] || 0;
    const p2 = parts2[i] || 0;
    if (p1 > p2) return 1;
    if (p1 < p2) return -1;
  }
  return 0;
}

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const appParam = searchParams.get('app') || searchParams.get('product') || 'sna-dubber';
  const currentVersion = searchParams.get('current_version') || '1.0.0';
  const deviceId = searchParams.get('device_id') || '';
  const productCode = appParam.trim().replace(/-/g, '_').toUpperCase();

  try {
    const supabase = createClient(SUPABASE_URL, getServiceRoleKey(), {
      auth: { persistSession: false },
    });

    const { data: product } = await supabase
      .from('products')
      .select('id, product_code, name, current_version, download_url, active')
      .eq('product_code', productCode)
      .single();

    if (product && product.active) {
      const { data: releases } = await supabase
        .from('release_versions')
        .select('*')
        .eq('product_id', product.id)
        .eq('active', true)
        .order('created_at', { ascending: false });

      const latestRelease = releases && releases.length > 0 ? releases[0] : null;
      const latestVersion = latestRelease?.version || product.current_version || currentVersion;
      const hasUpdate = compareVersions(latestVersion, currentVersion) > 0;

      let forceUpdate = false;
      if (releases && hasUpdate) {
        for (const rel of releases) {
          if (compareVersions(rel.version, currentVersion) > 0 && rel.mandatory) {
            forceUpdate = true;
            break;
          }
        }
      }

      const changelog = latestRelease?.release_notes || 'Performance enhancements and bug fixes.';
      const sha256Hash = latestRelease?.sha256 || null;

      return NextResponse.json({
        success: true,
        app: appParam,
        product_code: product.product_code,
        device_id: deviceId || undefined,
        current_version: currentVersion,
        latest_version: latestVersion,
        version: latestVersion,
        download_url: latestRelease?.download_url || product.download_url || null,
        sha256_hash: sha256Hash,
        sha256: sha256Hash,
        changelog,
        release_notes: changelog,
        force_update: forceUpdate,
        mandatory: forceUpdate,
        has_update: hasUpdate,
      });
    }
  } catch (err) {
    console.error('Update check Supabase error:', err);
  }

  // Fallback to GitHub raw version.json
  try {
    const ghResp = await fetch(
      `https://raw.githubusercontent.com/veasnag8/Management-Tools/main/version.json?t=${Date.now()}`,
      { headers: { 'User-Agent': 'SNA-GOD-Dashboard/1.0' } }
    );
    if (ghResp.ok) {
      const ghData = await ghResp.json();
      const latestVersion = ghData.latest_version || currentVersion;
      const hasUpdate = compareVersions(latestVersion, currentVersion) > 0;
      const changelog = ghData.release_notes || 'Performance enhancements and bug fixes.';
      const forceUpdate = Boolean(ghData.mandatory || ghData.force_update);

      return NextResponse.json({
        success: true,
        app: appParam,
        product_code: ghData.product || productCode,
        device_id: deviceId || undefined,
        current_version: currentVersion,
        latest_version: latestVersion,
        version: latestVersion,
        download_url: ghData.download_url || null,
        sha256_hash: ghData.sha256 || null,
        sha256: ghData.sha256 || null,
        changelog,
        release_notes: changelog,
        force_update: forceUpdate,
        mandatory: forceUpdate,
        has_update: hasUpdate,
      });
    }
  } catch (err) {
    console.error('Update check fallback error:', err);
  }

  return NextResponse.json(
    { success: false, error: 'Unable to retrieve version information.' },
    { status: 500 }
  );
}
