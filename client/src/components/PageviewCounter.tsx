import { usePageviewCount } from "../hooks/usePageviewCount";

export function PageviewCounter(): null {
  usePageviewCount();
  return null;
}
