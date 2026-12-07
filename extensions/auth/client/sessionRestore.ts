/**
 * Session restore with refresh fallback.
 *
 * On page reload the stored access token may have expired while the
 * refresh token is still valid. Trying refresh before clearing
 * tokens avoids forcing a full login every 15 minutes.
 */
import { getMe, refreshAccessToken } from "./api";

export interface RestoredProfile {
  id: number;
  email: string;
  username: string;
  is_verified?: boolean;
  is_superuser?: boolean;
  is_suspended?: boolean;
  tos_agreed?: boolean;
}

export interface RestoredSession {
  accessToken: string;
  refreshToken?: string;
  profile: RestoredProfile;
}

export async function restoreSession(
  accessToken: string | null,
  refreshToken: string | null,
): Promise<RestoredSession> {
  if (accessToken) {
    try {
      const profile = await getMe(accessToken);
      return { accessToken, profile };
    } catch {
      // Fall through to refresh below.
    }
  }
  if (!refreshToken) {
    throw new Error("No refresh token available");
  }
  const { access_token, refresh_token } = await refreshAccessToken(refreshToken);
  const profile = await getMe(access_token);
  return {
    accessToken: access_token,
    refreshToken: refresh_token,
    profile,
  };
}
