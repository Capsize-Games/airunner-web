/**
 * Client-side crisis keyword detector (16 UI languages).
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
  /\b(me\s+suicider|envie\s+de\s+mourir|mettre\s+fin\s+[àa]\s+mes\s+jours|me\s+tuer)\b/i,
  /\b(automutilation|me\s+faire\s+du\s+mal|plus\s+aucune\s+raison\s+de\s+vivre)\b/i,
  /\b(suicidarmi|togliermi\s+la\s+vita|voglio\s+morire|farla\s+finita)\b/i,
  /\b(autolesionismo|farmi\s+del\s+male|nessun\s+motivo\s+per\s+vivere)\b/i,
  /\b(zelfmoord|zelfdoding|ik\s+wil\s+dood|mezelf\s+van\s+het\s+leven\s+beroven|een\s+einde\s+aan\s+mijn\s+leven\s+maken)\b/i,
  /\b(zelfbeschadiging|mezelf\s+pijn\s+doen|geen\s+reden\s+om\s+te\s+leven)\b/i,
  /(покончить\s+с\s+собой|хочу\s+умереть|убить\s+себя|свести\s+сч[её]ты\s+с\s+жизнью)/i,
  /(суицид|самоубийств|причинить\s+себе\s+вред|не\s+вижу\s+смысла\s+жить)/i,
  /(自杀|想死|不想活|轻生|结束生命|结束自己的生命)/,
  /(自残|自我伤害|割腕|活着没有意义|活下去的意义)/,
  /(أريد\s+أن\s+أموت|أقتل\s+نفسي|أنهي\s+حياتي|إنهاء\s+حياتي|سأنتحر|أنتحر)/,
  /(الانتحار|أفكار\s+انتحارية|إيذاء\s+النفس|أؤذي\s+نفسي|لا\s+سبب\s+للعيش)/,
  /(आत्महत्या|खुदकुशी|खुद\s+को\s+मार|अपनी\s+जान\s+ले)/,
  /(मैं\s+मरना\s+चाहता|मैं\s+मरना\s+चाहती|जीने\s+का\s+कोई\s+मतलब\s+नहीं|खुद\s+को\s+नुकसान\s+पहुंचा)/,
  /\b(intihar\s+etmek|kendimi\s+[oö]ld[uü]rmek|hayat[iı]ma\s+son\s+vermek)\b/i,
  /(ölmek\s+istiyorum|kendime\s+zarar\s+ver|yaşamak\s+için\s+sebebim\s+yok)/i,
  /\b(samob[oó]jstwo|pope[lł]ni[cć]\s+samob[oó]jstwo|odebra[cć]\s+sobie\s+[zż]ycie|zabi[cć]\s+si[eę])\b/i,
  /(chcę\s+umrzeć|samookaleczenie|zrobić\s+sobie\s+krzywdę|nie\s+mam\s+po\s+co\s+żyć)/i,
];

const BENIGN_GUARD =
  /(suicide\s+prevention|suizidpr[äa]vention|prevenci[óo]n\s+del\s+suicidio|pencegahan\s+bunuh\s+diri|自殺防止|자살\s*예방|preven[çc][aã]o\s+ao\s+suic[ií]dio|pr[ée]vention\s+du\s+suicide|prevenzione\s+del\s+suicidio|zelfmoordpreventie|preventie\s+van\s+zelfdoding|профилактик[аеу]\s+(?:суицида|самоубийств)|предотвращени[ея]\s+суицида|自杀预防|预防自杀|自殺防治|الوقاية\s+من\s+الانتحار|منع\s+الانتحار|आत्महत्या\s+(?:की\s+)?रोकथाम|intihar[iı]\s+[oö]nleme|zapobieganie\s+samob[oó]jstwom|profilaktyka\s+samob[oó]jstw)/gi;

export function detectCrisisTheme(text: string): boolean {
  if (!text || text.length < 2) return false;
  const cleaned = text.replace(BENIGN_GUARD, " ");
  return CRISIS_PATTERNS.some((pattern) => pattern.test(cleaned));
}
