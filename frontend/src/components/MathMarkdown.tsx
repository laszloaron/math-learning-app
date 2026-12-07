// All LLM text goes through this one renderer (frontend.md §6.2, architecture.md §7), so the
// XSS rules live in one place:
// - raw HTML is dropped (`skipHtml`), images are not rendered (an LLM-written image URL would make
//   the browser contact an outside server), unsafe URLs (javascript:, data:, …) are removed by
//   react-markdown's default URL transform;
// - links open in a new tab without access to this one;
// - KaTeX 0.19.1 (pinned, the version the backend checks every formula with) with
//   `throwOnError: false`, `trust: false`, `strict: "warn"`: a broken formula shows as red source
//   text instead of breaking the page.
import { memo, type ComponentProps } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

import { cn } from "@/lib/cn";

const variants = {
  article: "prose max-w-prose",
  chat: "prose prose-sm max-w-none",
  compact: "prose prose-sm max-w-none prose-p:my-1",
} as const;

const remarkPlugins = [remarkGfm, remarkMath];
const rehypePlugins: ComponentProps<typeof ReactMarkdown>["rehypePlugins"] = [
  [rehypeKatex, { throwOnError: false, trust: false, strict: "warn", output: "htmlAndMathml" }],
];

// `node` (the syntax tree) is dropped: it is not a DOM attribute.
const components: Components = {
  a: ({ node, ...props }) => {
    void node;
    return <a {...props} target="_blank" rel="noopener noreferrer" />;
  },
  // Tables can be wider than the panel: they scroll instead of widening it.
  table: ({ node, ...props }) => {
    void node;
    return (
      <div className="overflow-x-auto">
        <table {...props} />
      </div>
    );
  },
};

export const MathMarkdown = memo(function MathMarkdown({
  text,
  variant = "article",
  className,
}: {
  text: string;
  variant?: keyof typeof variants;
  className?: string;
}) {
  return (
    <div className={cn(variants[variant], "math-markdown text-text", className)}>
      <ReactMarkdown
        remarkPlugins={remarkPlugins}
        rehypePlugins={rehypePlugins}
        components={components}
        skipHtml
        disallowedElements={["img"]}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
});
