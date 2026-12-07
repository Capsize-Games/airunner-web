/**
 * Client-side crisis keyword detector.
 *
 * Runs strictly in the user's browser with zero network requests and zero
 * logging so crisis helpline resources can be surfaced safely without any
 * server-side message inspection or retention.
 */

const CRISIS_PATTERNS: RegExp[] = [
  /\b(kill\s+myself|end\s+my\s+life|want\s+to\s+die|commit\s+suicide)\b/i,
  /\b(suicidal|suicide\s+plan|self[- ]?harm|hurt\s+myself|cut\s+myself)\b/i,
  /\b(no\s+reason\s+to\s+live|better\s+off\s+dead|overdose\s+on)\b/i,
];

export function detectCrisisTheme(text: string): boolean {
  if (!text || text.length < 4) return false;
  return CRISIS_PATTERNS.some((pattern) => pattern.test(text));
}
