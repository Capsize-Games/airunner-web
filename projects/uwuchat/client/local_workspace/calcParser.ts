/**
 * Safe recursive-descent arithmetic evaluator (strict-CSP safe, zero eval/Function).
 * Supports +, -, *, /, %, ^ (right-associative), parentheses, and unary +/-.
 */

type Token =
  | { kind: "num"; value: number }
  | { kind: "op"; op: string }
  | { kind: "lparen" }
  | { kind: "rparen" };

const MAX_EXPR_LEN = 160;
const MAX_DEPTH = 64;

function tokenize(expr: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  while (i < expr.length) {
    const ch = expr[i];
    if (ch === " " || ch === "\t" || ch === "\n") {
      i += 1;
      continue;
    }
    if ((ch >= "0" && ch <= "9") || ch === ".") {
      let j = i;
      let dots = 0;
      while (j < expr.length && ((expr[j] >= "0" && expr[j] <= "9") || expr[j] === ".")) {
        if (expr[j] === ".") dots += 1;
        if (dots > 1) throw new Error("calc.invalid");
        j += 1;
      }
      const raw = expr.slice(i, j);
      if (raw === ".") throw new Error("calc.invalid");
      const value = Number(raw);
      if (!Number.isFinite(value)) throw new Error("calc.invalid");
      tokens.push({ kind: "num", value });
      i = j;
      continue;
    }
    if (ch === "(") {
      tokens.push({ kind: "lparen" });
      i += 1;
      continue;
    }
    if (ch === ")") {
      tokens.push({ kind: "rparen" });
      i += 1;
      continue;
    }
    if ("+-*/%^".includes(ch)) {
      tokens.push({ kind: "op", op: ch });
      i += 1;
      continue;
    }
    throw new Error("calc.invalid");
  }
  return tokens;
}

export function evaluateArithmetic(expr: string): number {
  const clean = expr.trim();
  if (!clean || clean.length > MAX_EXPR_LEN) throw new Error("calc.invalid");
  const tokens = tokenize(clean);
  if (!tokens.length) throw new Error("calc.invalid");
  let pos = 0;

  const peek = (): Token | undefined => tokens[pos];

  const parseExpr = (depth: number): number => {
    if (depth > MAX_DEPTH) throw new Error("calc.invalid");
    let left = parseTerm(depth + 1);
    while (true) {
      const tok = peek();
      if (tok?.kind === "op" && (tok.op === "+" || tok.op === "-")) {
        pos += 1;
        const right = parseTerm(depth + 1);
        left = tok.op === "+" ? left + right : left - right;
      } else {
        break;
      }
    }
    return left;
  };

  const parseTerm = (depth: number): number => {
    if (depth > MAX_DEPTH) throw new Error("calc.invalid");
    let left = parsePower(depth + 1);
    while (true) {
      const tok = peek();
      if (tok?.kind === "op" && (tok.op === "*" || tok.op === "/" || tok.op === "%")) {
        pos += 1;
        const right = parsePower(depth + 1);
        if (tok.op === "*") left *= right;
        else if (tok.op === "/") {
          if (right === 0) throw new Error("calc.invalid");
          left /= right;
        } else {
          if (right === 0) throw new Error("calc.invalid");
          left %= right;
        }
      } else {
        break;
      }
    }
    return left;
  };

  const parsePower = (depth: number): number => {
    if (depth > MAX_DEPTH) throw new Error("calc.invalid");
    const base = parseUnary(depth + 1);
    const tok = peek();
    if (tok?.kind === "op" && tok.op === "^") {
      pos += 1;
      const exp = parsePower(depth + 1);
      return Math.pow(base, exp);
    }
    return base;
  };

  const parseUnary = (depth: number): number => {
    if (depth > MAX_DEPTH) throw new Error("calc.invalid");
    const tok = peek();
    if (tok?.kind === "op" && (tok.op === "-" || tok.op === "+")) {
      pos += 1;
      const val = parseUnary(depth + 1);
      return tok.op === "-" ? -val : val;
    }
    return parsePrimary(depth + 1);
  };

  const parsePrimary = (depth: number): number => {
    if (depth > MAX_DEPTH) throw new Error("calc.invalid");
    const tok = peek();
    if (!tok) throw new Error("calc.invalid");
    if (tok.kind === "num") {
      pos += 1;
      return tok.value;
    }
    if (tok.kind === "lparen") {
      pos += 1;
      const val = parseExpr(depth + 1);
      if (peek()?.kind !== "rparen") throw new Error("calc.invalid");
      pos += 1;
      return val;
    }
    throw new Error("calc.invalid");
  };

  const result = parseExpr(0);
  if (pos !== tokens.length || !Number.isFinite(result)) {
    throw new Error("calc.invalid");
  }
  return result;
}
