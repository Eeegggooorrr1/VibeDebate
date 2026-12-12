<script lang="ts">
import {
  computed,
  defineComponent,
  h,
  type PropType,
  type VNodeChild,
} from "vue";
import type { MessageSource } from "../../api/debate-contracts";
// Render text as Vue nodes: model output can never introduce executable HTML.
export default defineComponent({
  props: {
    content: { type: String, required: true },
    sources: { type: Array as PropType<MessageSource[]>, default: () => [] },
  },
  setup(props) {
    function safeSource(source: MessageSource) {
      try {
        const url = new URL(source.url);
        if (
          ["https:", "http:"].includes(url.protocol) &&
          !url.username &&
          !url.password
        ) {
          return { ...source, url: url.href };
        }
      } catch {
        return undefined;
      }
    }

    function sourceLink(source: MessageSource, text: string) {
      return h(
        "a",
        {
          class: "message-source",
          href: source.url,
          target: "_blank",
          rel: "noopener noreferrer",
          title: source.title,
        },
        text,
      );
    }

    const blocks = computed(() => {
      const sources = props.sources.flatMap(
        (source) => safeSource(source) ?? [],
      );
      const offsets = [0];
      if (sources.length) {
        for (const point of props.content)
          offsets.push(offsets[offsets.length - 1]! + point.length);
      }
      const ranges = sources
        .flatMap((source) => {
          const { start_index: start, end_index: end } = source;
          if (
            start == null ||
            end == null ||
            !Number.isInteger(start) ||
            !Number.isInteger(end) ||
            start < 0 ||
            end <= start ||
            end >= offsets.length
          )
            return [];
          return [{ source, start: offsets[start]!, end: offsets[end]! }];
        })
        .sort((a, b) => a.start - b.start);
      const used = new Set<string>();

      function linkedText(text: string, start: number): VNodeChild[] {
        const parts: VNodeChild[] = [];
        const end = start + text.length;
        let cursor = start;
        for (const range of ranges) {
          const first = Math.max(cursor, range.start);
          const last = Math.min(end, range.end);
          if (first >= last) continue;
          const segment = text.slice(first - start, last - start);
          if (!segment.trim()) continue;
          if (first > cursor)
            parts.push(text.slice(cursor - start, first - start));
          parts.push(sourceLink(range.source, segment));
          used.add(range.source.url);
          cursor = last;
        }
        parts.push(text.slice(cursor - start));
        return parts;
      }

      function inline(text: string, start: number) {
        return text
          .split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g)
          .flatMap((part) => {
            const offset = start;
            start += part.length;
            if (part.startsWith("**") && part.endsWith("**"))
              return [h("strong", linkedText(part.slice(2, -2), offset + 2))];
            if (part.startsWith("`") && part.endsWith("`"))
              return [h("code", linkedText(part.slice(1, -1), offset + 1))];
            if (part.startsWith("*") && part.endsWith("*"))
              return [h("em", linkedText(part.slice(1, -1), offset + 1))];
            return linkedText(part, offset);
          });
      }

      const lines = props.content.split("\n");
      const lineOffsets = [0];
      for (const line of lines)
        lineOffsets.push(
          lineOffsets[lineOffsets.length - 1]! + line.length + 1,
        );
      const nodes = [];
      let code: string[] | null = null;
      for (let i = 0; i < lines.length; i++) {
        const line = lines[i] || "";
        if (line.startsWith("```")) {
          if (code) {
            nodes.push(h("pre", h("code", code.join("\n"))));
            code = null;
          } else code = [];
          continue;
        }
        if (code) {
          code.push(line);
          continue;
        }
        if (!line.trim()) continue;
        const list = line.match(/^(\s*(?:[-*]|\d+[.)])\s+)(.*)/);
        if (list) {
          const ordered = /^\s*\d/.test(line);
          const items = [
            h("li", inline(list[2]!, lineOffsets[i]! + list[1]!.length)),
          ];
          while (i + 1 < lines.length) {
            const next = (lines[i + 1] || "").match(
              ordered ? /^(\s*\d+[.)]\s+)(.*)/ : /^(\s*[-*]\s+)(.*)/,
            );
            if (!next) break;
            items.push(
              h("li", inline(next[2]!, lineOffsets[i + 1]! + next[1]!.length)),
            );
            i++;
          }
          nodes.push(h(ordered ? "ol" : "ul", items));
        } else if (/^#{1,6}\s/.test(line)) {
          const heading = line.replace(/^#{1,6}\s+/, "");
          nodes.push(
            h(
              "h4",
              inline(heading, lineOffsets[i]! + line.length - heading.length),
            ),
          );
        } else if (line.startsWith("> "))
          nodes.push(
            h("blockquote", inline(line.slice(2), lineOffsets[i]! + 2)),
          );
        else nodes.push(h("p", inline(line, lineOffsets[i]!)));
      }
      if (code) nodes.push(h("pre", h("code", code.join("\n"))));
      const fallback = [];
      for (const source of sources) {
        if (used.has(source.url)) continue;
        used.add(source.url);
        fallback.push(
          h(
            "li",
            sourceLink(source, source.title || new URL(source.url).hostname),
          ),
        );
      }
      if (fallback.length) {
        nodes.push(
          h(
            "ul",
            { class: "message-sources", "aria-label": "Источники" },
            fallback,
          ),
        );
      }
      return nodes;
    });
    return () => h("div", { class: "message-rich" }, blocks.value);
  },
});
</script>
