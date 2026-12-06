import type { ComponentType, ReactElement, ReactNode } from "react";

export const extensionRouteElements: ReactElement[] = [];
export const extensionProviders: ComponentType<{ children: ReactNode }>[] = [];
export const extensionBottomBarItems: ReactNode = null;

export function getRequestHeaders(): Record<string, string> {
  return {};
}
