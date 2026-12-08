import {
  cloneElement,
  Fragment,
  isValidElement,
  type ComponentPropsWithoutRef,
  type ReactNode,
} from "react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import remarkMath from "remark-math";
import { GFM_PLUGINS } from "../../utils/markdownPlugins";
import LocalCodeBlock from "./LocalCodeBlock";

const MATH_SANITIZE_SCHEMA = {
  ...defaultSchema,
  attributes: {
    ...defaultSchema.attributes,
    code: [
      ...(defaultSchema.attributes?.code ?? []),
      ["className", "language-math", "math-inline", "math-display"],
    ],
  },
};

const SAFE_LINK_RE = /^(https?:\/\/|mailto:)/i;

export function highlightPlainText(text: string, query: string): ReactNode {
  const needle = query.trim().slice(0, 200).toLowerCase();
  if (!needle) return text;
  const lower = text.toLowerCase();
  const out: ReactNode[] = [];
  let i = 0;
  let k = 0;
  while (out.length < 400) {
    const at = lower.indexOf(needle, i);
    if (at === -1) break;
    if (at > i) out.push(text.slice(i, at));
    out.push(<mark key={k}>{text.slice(at, at + needle.length)}</mark>);
    k += 1;
    i = at + needle.length;
  }
  out.push(text.slice(i));
  return out;
}

function highlightNode(node: ReactNode, query: string): ReactNode {
  if (!query.trim()) return node;
  if (typeof node === "string") return highlightPlainText(node, query);
  if (Array.isArray(node)) {
    return node.map((child, idx) => (
      <Fragment key={idx}>{highlightNode(child, query)}</Fragment>
    ));
  }
  if (isValidElement<{ children?: ReactNode; className?: string }>(node)) {
    if (
      node.type === "code" ||
      node.type === "pre" ||
      String(node.props.className ?? "").includes("katex")
    ) {
      return node;
    }
    if (node.props.children !== undefined) {
      return cloneElement(node, undefined, highlightNode(node.props.children, query));
    }
  }
  return node;
}

function SafeExternalLink({
  href,
  children,
  ...rest
}: ComponentPropsWithoutRef<"a">) {
  if (!href || !SAFE_LINK_RE.test(href.trim())) {
    return <span>{children}</span>;
  }
  return (
    <a {...rest} href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}

export default function LocalMessageMarkdown({
  body,
  highlightQuery,
}: {
  body: string;
  highlightQuery: string;
}) {
  const hl = (children: ReactNode) => highlightNode(children, highlightQuery);

  return (
    <ReactMarkdown
      remarkPlugins={[...GFM_PLUGINS, remarkMath]}
      rehypePlugins={[[rehypeSanitize, MATH_SANITIZE_SCHEMA], rehypeKatex]}
      components={{
        a: SafeExternalLink,
        pre: ({ children }) => <LocalCodeBlock>{children}</LocalCodeBlock>,
        p: ({ children }) => <p>{hl(children)}</p>,
        li: ({ children }) => <li>{hl(children)}</li>,
        blockquote: ({ children }) => <blockquote>{hl(children)}</blockquote>,
        h1: ({ children }) => <h1>{hl(children)}</h1>,
        h2: ({ children }) => <h2>{hl(children)}</h2>,
        h3: ({ children }) => <h3>{hl(children)}</h3>,
        td: ({ children }) => <td>{hl(children)}</td>,
        th: ({ children }) => <th>{hl(children)}</th>,
      }}
    >
      {body || "…"}
    </ReactMarkdown>
  );
}
