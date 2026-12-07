// frontend.md §11: `<script>`, raw HTML, `<img>` and `javascript:` links are not rendered;
// inline and display math are.
import { render } from "@testing-library/react";

import { MathMarkdown } from "@/components/MathMarkdown";

function html(text: string): HTMLElement {
  return render(<MathMarkdown text={text} />).container;
}

test("a script tag is not rendered", () => {
  const c = html("Hello <script>window.hacked = true</script> world");
  expect(c.querySelector("script")).toBeNull();
  expect((window as { hacked?: boolean }).hacked).toBeUndefined();
});

test("raw HTML is dropped", () => {
  const c = html('<div onclick="alert(1)">x</div><iframe src="https://example.com"></iframe>');
  expect(c.querySelector("div[onclick]")).toBeNull();
  expect(c.querySelector("iframe")).toBeNull();
});

test("images are not rendered, neither Markdown nor HTML", () => {
  const c = html('![tracker](https://example.com/pixel.png) <img src="https://example.com/x.png">');
  expect(c.querySelector("img")).toBeNull();
});

test("javascript: links lose their href", () => {
  const c = html("[click](javascript:alert(1))");
  const a = c.querySelector("a");
  expect(a?.getAttribute("href") ?? "").not.toMatch(/^javascript:/i);
});

test("links open in a new tab without access to this one", () => {
  const a = html("[KaTeX](https://katex.org)").querySelector("a");
  expect(a).toHaveAttribute("href", "https://katex.org");
  expect(a).toHaveAttribute("target", "_blank");
  expect(a).toHaveAttribute("rel", "noopener noreferrer");
});

test("inline and display math are rendered by KaTeX", () => {
  const c = html("Inline $a^2 + b^2$ and\n\n$$\n\\sum_{i=1}^n x_i\n$$\n");
  expect(c.querySelectorAll(".katex").length).toBeGreaterThanOrEqual(2);
  expect(c.querySelector(".katex-display")).not.toBeNull();
});

test("a broken formula shows as source text instead of throwing", () => {
  const c = html("$\\frac{1}{$");
  expect(c.textContent).toContain("\\frac");
});

test("KaTeX's \\href is not trusted", () => {
  const c = html("$\\href{javascript:alert(1)}{x}$");
  expect(c.querySelector('a[href^="javascript:"]')).toBeNull();
});
