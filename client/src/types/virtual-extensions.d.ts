declare module "virtual:extensions" {
  import type { ComponentType, ReactElement, ReactNode } from "react";

  export const extensionRouteElements: ReactElement[];
  export const extensionProviders: ComponentType<{ children: ReactNode }>[];
  export const extensionBottomBarItems: ReactNode;
  export function getRequestHeaders(): Record<string, string>;
}

declare module "virtual:app-root" {
  import type { ComponentType } from "react";

  const App: ComponentType;
  export default App;
}
