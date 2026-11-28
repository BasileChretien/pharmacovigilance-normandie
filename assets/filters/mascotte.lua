-- mascotte.lua
-- The mascot in the title banner of every page (docs/mascotte/README.md). A page's
-- `mascotte:` (its front matter, or its section's _metadata.yml) names a variant of
-- assets/img/mascotte/ (tools/design/make_mascotte.py). This filter turns it into the
-- template variable `mascotte-titre`, the image's path from the page, which
-- _includes/title-block.html places in the banner. A page that already shows the mascot in
-- its body (home, 404, Vigiking, the empty publications list) gets none in its banner.
-- Tests: tests/test_mascotte_bandeau.py, tests/test_mascotte.py.

local stringify = pandoc.utils.stringify

local DOSSIER = "assets/img/mascotte/"

local function warn(message)
  if quarto and quarto.log and quarto.log.warning then
    quarto.log.warning(message)
  else
    io.stderr:write(message .. "\n")
  end
end

-- Paths come from quarto.doc.input_file and quarto.project.offset, never from
-- quarto.project.directory: under a folder with accents (C:/Users/Chrétien/), Quarto 1.10
-- passes the directory in Latin-1 rather than UTF-8, and neither the page's depth nor the
-- variants' folder would be found (tests/test_mascotte_bandeau.py).

-- The page's offset to the project root ("../..", or "." at the root), or nil outside a
-- project.
local function project_offset()
  local offset = quarto and quarto.project and quarto.project.offset
  return type(offset) == "string" and offset or nil
end

-- The path from the page to the project root: "", "../", "../../"…
local function prefix()
  local offset = project_offset()
  if offset == nil or offset == "." or offset == "" then
    return ""
  end
  offset = offset:gsub("\\", "/")
  if offset:sub(-1) ~= "/" then
    offset = offset .. "/"
  end
  return offset
end

local function body_has_mascot(blocks)
  local found = false
  local function look(el)
    if el.format:match("html") and el.text:find('class="mascotte', 1, true) then
      found = true
    end
  end
  pandoc.Blocks(blocks):walk({ RawBlock = look, RawInline = look })
  return found
end

-- The file names in the variants' folder, found from the page's own path, or nil and the
-- reason when it cannot be read. Not io.open either: on Windows, Quarto converts its path
-- to the ANSI code page, and the render fails under a folder whose name that code page
-- cannot write. pandoc.system.list_directory takes the UTF-8 path as it is.
local function variant_files(input, offset)
  local folder = pandoc.path.join({ pandoc.path.directory(input), offset, DOSSIER })
  local ok, files = pcall(pandoc.system.list_directory, folder)
  if not ok then
    return nil, folder .. " : " .. tostring(files)
  end
  local names = {}
  for _, name in ipairs(files) do
    names[name] = true
  end
  return names
end

local function unknown(name)
  warn("mascotte « " .. name .. " » : variante inconnue (" .. DOSSIER .. ", tools/design/make_mascotte.py)")
  return nil
end

-- The variant's file, or nil (with a warning) for a name that is not one. Outside a
-- project (no offset), only the name is checked.
local function variant(name)
  if not name:match("^[%w-]+$") then
    return unknown(name)
  end
  local file = DOSSIER .. "mascotte-" .. name .. ".svg"
  local input = quarto and quarto.doc and quarto.doc.input_file
  local offset = project_offset()
  if offset == nil or type(input) ~= "string" then
    return file
  end
  local names, reason = variant_files(input, offset)
  if names == nil then
    warn("mascotte : dossier des variantes illisible (" .. reason .. ")")
    return nil
  end
  if not names["mascotte-" .. name .. ".svg"] then
    return unknown(name)
  end
  return file
end

function Pandoc(doc)
  if doc.meta.mascotte == nil or body_has_mascot(doc.blocks) then
    return nil
  end
  local file = variant(stringify(doc.meta.mascotte))
  if file == nil then
    return nil
  end
  doc.meta["mascotte-titre"] = pandoc.MetaString(prefix() .. file)
  return doc
end
