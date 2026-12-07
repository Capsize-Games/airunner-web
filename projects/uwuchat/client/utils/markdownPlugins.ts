import type { Options } from "react-markdown";
import remarkGfm from "remark-gfm";

type RemarkPlugins = NonNullable<Options["remarkPlugins"]>;

/**
 * remark-gfm's autolink parser builds a regex lookbehind at render time.
 * Safari < 16.4 (iPads capped at iOS 15) throws on lookbehind, which would
 * crash any page rendering Markdown. Detect support once and fall back to
 * CommonMark (no tables/autolinks) on those browsers instead of crashing.
 */
function supportsRegexLookbehind(): boolean {
  try {
    return new RegExp("(?<=a)b").test("ab");
  } catch {
    return false;
  }
}

export const GFM_PLUGINS: RemarkPlugins = supportsRegexLookbehind()
  ? [remarkGfm]
  : [];
