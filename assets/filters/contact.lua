-- contact shortcode: a phone number or an email of one of the two centres, read from
-- data/contacts.yml, where the pages and the communication kit take them from. Three
-- other places show them without it and are held to it by tests/test_contacts.py: the
-- footer and the notice of _quarto.yml, where a shortcode does not pass, and the list of
-- all the French centres copied from the ANSM (_includes/crpv-france.md).
--
--   {{< contact caen telephone >}}             02 31 06 46 72
--   {{< contact rouen courriel >}}             pharmacovigilance@chu-rouen.fr
--   {{< contact caen telephone insecable >}}   the number with no-break spaces
--   {{< contact caen tel >}}                   +33231064672, for the href of a tel: link
--
-- Write the number or the address as plain text and let tools/build/liens_postprocess.py
-- link it (docs/regles-redaction.md §7). The last two forms are for raw HTML that writes
-- its own link, such as the centre cards of the home page. A page never types a centre's
-- number or address: tests/test_contact_shortcode.py refuses it.

local stringify = pandoc.utils.stringify
local FICHIER = "data/contacts.yml"
local CHAMPS = { telephone = true, courriel = true, tel = true }
local NBSP = "\u{00A0}"

-- Stops the render. In a shortcode Quarto turns `error` into a message that lets the
-- render go on (seen with Quarto 1.10: exit code 0, and the page written without its
-- contact); `assert` still raises.
local function echec(message)
  assert(false, "contact : " .. message)
end

-- A project file's path, from the page's own folder (see assets/filters/figure-svg.lua for
-- why quarto.project.directory is not used).
local function project_file(relative)
  local input = quarto and quarto.doc and quarto.doc.input_file
  local offset = quarto and quarto.project and quarto.project.offset
  if type(input) ~= "string" or type(offset) ~= "string" then
    return relative
  end
  return pandoc.path.join({ pandoc.path.directory(input), offset, relative })
end

-- The centres of data/contacts.yml, by id: { telephone = "…", courriel = "…" }.
local function centres()
  local opened, file, reason = pcall(io.open, project_file(FICHIER), "r")
  if not opened or not file then
    echec("" .. FICHIER .. " illisible : "
      .. tostring(opened and reason and reason:gsub("^.*: ", "") or file))
  end
  local texte = file:read("a")
  file:close()
  -- Pandoc reads YAML as the metadata of a document: the file between two rules. Without
  -- `smart`, so that a value is shown as it is written (no dash made of two hyphens).
  local meta = pandoc.read("---\n" .. texte .. "\n---\n", "markdown-smart").meta
  local par_id = {}
  for _, centre in ipairs(meta.crpv or {}) do
    local id = centre.id and stringify(centre.id) or ""
    if id == "" or par_id[id] then
      echec(FICHIER .. " : centre sans `id`, ou `id` en double (« " .. id .. " »)")
    end
    par_id[id] = {}
    for _, champ in ipairs({ "telephone", "courriel" }) do
      local valeur = centre[champ] and stringify(centre[champ]) or ""
      if valeur == "" then
        echec(FICHIER .. " : « " .. champ .. " » manque pour « " .. id .. " »")
      end
      par_id[id][champ] = valeur
    end
  end
  if next(par_id) == nil then
    echec(FICHIER .. " : aucun centre sous `crpv:`")
  end
  return par_id
end

-- 02 31 06 46 72 as the href of a tel: link wants it: +33231064672.
local function international(telephone)
  local chiffres = telephone:gsub("%D", "")
  if not chiffres:match("^0%d%d%d%d%d%d%d%d%d$") then
    echec("« " .. telephone .. " » n'est pas un numéro français à dix chiffres")
  end
  return "+33" .. chiffres:sub(2)
end

return {
  ["contact"] = function(args)
    local id = stringify(args[1] or "")
    local champ = stringify(args[2] or "")
    local forme = stringify(args[3] or "")
    local centre = centres()[id]
    if centre == nil then
      echec("centre inconnu « " .. id .. " » (data/contacts.yml : caen, rouen)")
    end
    if not CHAMPS[champ] then
      echec("champ inconnu « " .. champ .. " » (telephone, courriel ou tel)")
    end
    if forme ~= "" and not (forme == "insecable" and champ == "telephone") then
      echec("« " .. forme .. " » inconnu (seul « telephone insecable » existe)")
    end
    local valeur = centre[champ]
    if champ == "tel" then
      valeur = international(centre.telephone)
    elseif forme == "insecable" then
      valeur = valeur:gsub(" ", NBSP)
    end
    -- A Plain block, not a bare Str: alone in a table cell, a Str would be wrapped in a
    -- paragraph (<td><p>…</p></td>), which changes the spacing of the table. In a sentence,
    -- a list item or raw HTML, Quarto takes its text all the same.
    return pandoc.Plain({ pandoc.Str(valeur) })
  end,
}
