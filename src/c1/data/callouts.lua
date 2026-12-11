--[[
Obsidian-style callouts for pandoc.

  > [!type][-+] Optional *title*
  >
  > Body, with **Markdown** and $\LaTeX$.

LaTeX output: \begin{c1callout}{<type>}{<title>} ... \end{c1callout}
  (environment and colours defined in header.tex)
Other outputs (html, revealjs, ...): a Div
  <div class="callout callout-<type>" data-callout="<as written>">
    <div class="callout-title">..</div><div class="callout-content">..</div>
  </div>
  (styled by callouts.css)
]]

local ALIASES = {
  summary = "abstract", tldr = "abstract",
  hint = "tip", important = "tip",
  check = "success", done = "success",
  help = "question", faq = "question",
  caution = "warning", attention = "warning",
  fail = "failure", missing = "failure",
  error = "danger",
  cite = "quote",
}

local KNOWN = {
  note = true, abstract = true, info = true, todo = true, tip = true,
  success = true, question = true, warning = true, failure = true,
  danger = true, bug = true, example = true, quote = true,
}

local function trim(inlines)
  while #inlines > 0 and inlines[1].t == "Space" do inlines:remove(1) end
  while #inlines > 0 and inlines[#inlines].t == "Space" do inlines:remove(#inlines) end
  return inlines
end

-- Split the first paragraph after its marker: title = rest of the first
-- line, rest = following lines of the same paragraph.
local function split_header(inlines)
  local title, rest, in_rest = pandoc.Inlines {}, pandoc.Inlines {}, false
  for i = 2, #inlines do
    local el = inlines[i]
    if not in_rest and (el.t == "SoftBreak" or el.t == "LineBreak") then
      in_rest = true
    elseif in_rest then
      rest:insert(el)
    else
      title:insert(el)
    end
  end
  return trim(title), rest
end

-- Obsidian wikilinks ([[note]], [[note|alias]]) point to notes that aren't
-- part of the rendered document: keep their text, drop the broken link.
function Link(el)
  if el.classes:includes("wikilink") or el.title == "wikilink" then
    return el.content
  end
end

function BlockQuote(el)
  local first = el.content[1]
  if not first or (first.t ~= "Para" and first.t ~= "Plain") then return nil end
  local head = first.content[1]
  if not head or head.t ~= "Str" then return nil end
  local written = head.text:match("^%[!([%w_-]+)%][+-]?$")
  if not written then return nil end

  local kind = written:lower()
  kind = ALIASES[kind] or kind
  if not KNOWN[kind] then kind = "note" end

  local title, rest = split_header(first.content)
  if #title == 0 then
    title = pandoc.Inlines(written:sub(1, 1):upper() .. written:sub(2):lower())
  end

  local body = pandoc.Blocks {}
  if #rest > 0 then body:insert(pandoc.Para(rest)) end
  for i = 2, #el.content do body:insert(el.content[i]) end

  if FORMAT:match("latex") or FORMAT:match("beamer") then
    local tex_title = pandoc.write(pandoc.Pandoc { pandoc.Plain(title) }, "latex"):gsub("%s+$", "")
    local out = pandoc.Blocks {
      pandoc.RawBlock("latex", "\\begin{c1callout}{" .. kind .. "}{" .. tex_title .. "}"),
    }
    out:extend(body)
    out:insert(pandoc.RawBlock("latex", "\\end{c1callout}"))
    return out
  end

  return pandoc.Div({
    pandoc.Div(pandoc.Plain(title), pandoc.Attr("", { "callout-title" })),
    pandoc.Div(body, pandoc.Attr("", { "callout-content" })),
  }, pandoc.Attr("", { "callout", "callout-" .. kind }, { ["data-callout"] = written:lower() }))
end
