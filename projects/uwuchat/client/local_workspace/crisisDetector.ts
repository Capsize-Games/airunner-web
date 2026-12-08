/**
 * Client-side crisis keyword detector (7 UI languages).
 * Runs strictly in the user's browser with zero network
 * requests and zero logging.
 */

const CRISIS_PATTERNS: RegExp[] = [
  /\b(kill\s+myself|end\s+my\s+life|want\s+to\s+die|commit\s+suicide)\b/i,
  /\b(suicidal|suicide\s+plan|self[- ]?harm|hurt\s+myself|cut\s+myself)\b/i,
  /\b(no\s+reason\s+to\s+live|better\s+off\s+dead|overdose\s+on)\b/i,
  /\b(suizid|selbstmord|mich\s+umbringen|mich\s+selbst\s+verletzen)\b/i,
  /\b(suizidgedanken|selbstverletzung|keinen\s+grund\s+zu\s+leben)\b/i,
  /\b(suicidio|suicidarme|quitarme\s+la\s+vida|quiero\s+morir)\b/i,
  /\b(autolesi[oó]n|hacerme\s+da[nñ]o|sin\s+ganas\s+de\s+vivir)\b/i,
  /\b(bunuh\s+diri|ingin\s+mati|menyakiti\s+diri\s+sendiri)\b/i,
  /\b(tidak\s+ada\s+alasan\s+untuk\s+hidup|putus\s+asa)\b/i,
  /(自殺|死にたい|自分を傷つけ|生きる意味がない)/,
  /(リストカット|自傷行為|死に場所)/,
  /(자살|죽고\s*싶|자해|살\s*이유가\s*없)/,
  /(스스로\s*목숨|자살\s*계획)/,
  /\b(suic[ií]dio|me\s+matar|quero\s+morrer|tirar\s+a\s+pr[oó]pria\s+vida)\b/i,
  /\b(auto[- ]?mutila[cç][aã]o|me\s+cortar|sem\s+motivo\s+para\s+viver)\b/i,
];

const BENIGN_GUARD =
  /\b(suicide\s+prevention|suizidpr[äa]vention|prevenci[óo]n\s+del\s+suicidio|pencegahan\s+bunuh\s+diri|自殺防止|자살\s*예방|preven[çc][aã]o\s+ao\s+suic[ií]dio)\b/gi;

export function detectCrisisTheme(text: string): boolean {
  if (!text || text.length < 4) return false;
  const cleaned = text.replace(BENIGN_GUARD, " ");
  return CRISIS_PATTERNS.some((pattern) => pattern.test(cleaned));
}
