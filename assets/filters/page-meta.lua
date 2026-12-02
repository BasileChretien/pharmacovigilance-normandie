-- page-meta.lua
-- 1. Turns ::: {.a-retenir} and ::: {.quand-consulter} into titled, labelled boxes.
-- 2. Adds a "draft" banner when the page front matter says statut: brouillon and, above
--    it, a "demonstration page" notice when it says maquette: true.
-- 3. Appends a "Sources et relecture" section built from the front matter
--    (sources, relu_par, relu_le, prochaine_relecture), so every page shows
--    its sources and review dates in the same place.
-- 4. Adds "Notices et RCP officiels" on pages that list substances (front matter
--    substances: [...]), from data/bdpm-liens.json (tools/build/make_bdpm_liens.py).
-- 5. Turns bracketed placeholders ("[à compléter : source]", "[Prénom Nom]") into badges.
-- 6. For paper: a print button on the pages whose front matter (or section _metadata.yml)
--    says imprimer: true, and on every page with a statut a line that only prints, with
--    the page's address (site-url of _quarto.yml) and its review state, and the QR code of
--    that address when tools/build/make_qr_fiches.py has made it (data/qr/).

local stringify = pandoc.utils.stringify

local TITRES = {
  ["a-retenir"] = "À retenir",
  ["quand-consulter"] = "Quand consulter",
}

-- Labels of the generated blocks, by page language (lang: en in the front matter).
local LIBELLES = {
  fr = {
    brouillon = "Brouillon à relire : ce contenu n’a pas encore été validé par un pharmacologue.",
    maquette = "Page de démonstration",
    maquette_texte = "Cette page montre un format, avec un contenu d’exemple. Les passages entre crochets ne sont pas des informations réelles.",
    badge = "À compléter : ",
    badge_titre = "Élément à compléter avant publication",
    lien_exemple = " (lien d’exemple)",
    sources = "Sources et relecture",
    plus_loin = "Pour aller plus loin",
    maj = "Dernière mise à jour : %s.",
    consulte = "consulté le",
    relu = "Relu par %s le %s.",
    pas_relu = "Pas encore relu.",
    prochaine = " Prochaine relecture : %s.",
    imprimer = "Imprimer cette fiche",
    imprime_depuis = "Page imprimée depuis %s. ",
    imprime_a_jour = " Vérifiez en ligne qu’elle est à jour.",
  },
  en = {
    brouillon = "Draft to be reviewed: a pharmacologist has not yet checked this content.",
    maquette = "Demonstration page",
    maquette_texte = "This page shows a format, with sample content. The passages in brackets are not real information.",
    badge = "To be completed: ",
    badge_titre = "To be completed before publication",
    lien_exemple = " (sample link)",
    sources = "Sources and review",
    plus_loin = "Further reading (in French)",
    maj = "Last updated: %s.",
    consulte = "accessed",
    relu = "Reviewed by %s on %s.",
    pas_relu = "Not reviewed yet.",
    prochaine = " Next review: %s.",
    imprimer = "Print this page",
    imprime_depuis = "Printed from %s. ",
    imprime_a_jour = " Check online that it is up to date.",
  },
}

local function date_fr(s)
  local y, m, d = s:match("^(%d%d%d%d)%-(%d%d)%-(%d%d)$")
  if y then
    return d .. "/" .. m .. "/" .. y
  end
  return s
end

local function meta_str(meta, key)
  local v = meta[key]
  if v == nil then
    return nil
  end
  local s = stringify(v)
  if s == "" or s == "null" or s == "~" then
    return nil
  end
  return s
end

-- Patient and professional versions: shown as two labelled sections, one after the
-- other, with a "go to version" link at the top, instead of tabs. The user panel
-- (docs/panel/synthese.md) showed that tabs hid the professional text, kept it out
-- of the search index, broke the heading order and could not be printed.
local function version_class(text)
  if text:lower():find("patient") then
    return "partie-patients"
  end
  return "partie-pros"
end

local function sections_from_tabset(el)
  local groups = {}
  local current = nil
  local preamble = pandoc.Blocks({})
  for _, block in ipairs(el.content) do
    if block.t == "Header" and block.level == 2 then
      current = { header = block, blocks = pandoc.Blocks({ block }) }
      table.insert(groups, current)
    elseif current then
      current.blocks:insert(block)
    else
      preamble:insert(block)
    end
  end
  if #groups == 0 then
    return nil
  end
  local out = pandoc.Blocks({})
  out:extend(preamble)
  if #groups > 1 then
    local links = pandoc.Inlines("Aller à la version : ")
    for i, group in ipairs(groups) do
      if i > 1 then
        -- A separator for the eye only: hidden from screen readers, and on a phone, where
        -- each version goes on its own line (theme.scss, .versions).
        links:insert(pandoc.Span(pandoc.Inlines(" · "), pandoc.Attr("", { "versions-sep" }, { { "aria-hidden", "true" } })))
      end
      links:insert(pandoc.Link(stringify(group.header.content), "#" .. group.header.identifier))
    end
    out:insert(pandoc.Div(
      { pandoc.Plain(links) },
      pandoc.Attr("", { "versions" }, { { "role", "navigation" }, { "aria-label", "Versions de la page" } })
    ))
  end
  for _, group in ipairs(groups) do
    out:insert(pandoc.Div(group.blocks, pandoc.Attr("", { "partie", version_class(stringify(group.header.content)) })))
  end
  return out
end

-- ::: {.texte-patient} and ::: {.texte-pro} only mark text for check_content.py, which
-- reads the source. Nothing in the rendered site uses them, and Pandoc leaves any heading
-- inside an ordinary div out of the table of contents (user panel, round 2: "Sur cette
-- page" listed only "Sources et relecture"). So the bare wrapper is dropped from the output.
local WRAPPERS = { ["texte-patient"] = true, ["texte-pro"] = true }

local function is_bare_wrapper(el)
  return #el.classes == 1 and WRAPPERS[el.classes[1]] and el.identifier == "" and #el.attributes == 0
end

function Div(el)
  if is_bare_wrapper(el) then
    return el.content
  end
  if el.classes:includes("deux-versions") then
    return sections_from_tabset(el)
  end
  for cls, titre_defaut in pairs(TITRES) do
    if el.classes:includes(cls) then
      -- A box may carry its own title: ::: {.quand-consulter titre="En cas d'urgence"}
      local titre = el.attributes["titre"] or titre_defaut
      el.attributes["titre"] = nil
      if not el.classes:includes("encadre") then
        el.classes:insert("encadre")
      end
      el.attributes["role"] = "note"
      el.attributes["aria-label"] = titre
      local tete = pandoc.Div(
        { pandoc.Plain(pandoc.Inlines(titre)) },
        pandoc.Attr("", { "encadre-titre" })
      )
      el.content:insert(1, tete)
      return el
    end
  end
  return nil
end

-- Further reading, from the front matter (pour_aller_plus_loin: titre, url, site), so the
-- links to the CRPV network and to the French college of medical pharmacology look the
-- same on every page. A site code gives the publisher's name; any other text is shown as is.
local SITES = {
  rfcrpv = "Réseau français des centres régionaux de pharmacovigilance",
  cnpm = "Collège national de pharmacologie médicale (pour les professionnels et les étudiants)",
}

-- Official notice and SmPC links: one example product per substance, chosen by
-- tools/build/make_bdpm_liens.py from the open files of the public medicines database.
local BDPM_URL = "https://base-donnees-publique.medicaments.gouv.fr/medicament/%s/extrait"
local NOTICES = {
  titre = "Notices et RCP officiels",
  intro = "Chaque médicament a sa notice : celle de votre boîte est la bonne. "
    .. "Voici un exemple par substance, sur la base de données publique des médicaments. "
    .. "Chaque page donne la notice, pour les patients, et le résumé des caractéristiques du produit (RCP), pour les professionnels.",
  association = " (en association)",
  autre = "Votre médicament n’est pas dans cette liste ? ",
  chercher = "Cherchez-le par son nom",
  source = "Base de données publique des médicaments (ANSM), fichiers du %s ; exemples choisis parmi les médicaments commercialisés : celui que la page cite dans ses sources, sinon la substance seule, une forme orale, puis le médicament de référence.",
}

-- A build warning: Quarto's log when the filter runs under Quarto, else stderr.
local function warn(message)
  if quarto and quarto.log and quarto.log.warning then
    quarto.log.warning(message)
  else
    io.stderr:write(message .. "\n")
  end
end

-- Paths come from the page's own path and quarto.project.offset ("../..", or "." at the
-- root), never from quarto.project.directory: under a folder with accents
-- (C:/Users/Chrétien/), Quarto 1.10 hands that to Lua in Latin-1, and on Windows its
-- io.open wrapper then failed the render. io.open takes a correct path literally (on
-- Windows, within the ANSI code page: Quarto itself can't render a project whose folder
-- goes beyond it); pandoc.mediabag.fetch would decode a %41 in it
-- (tests/test_page_meta_filter.py). A lone file outside a project has offset ".": its own
-- folder, as before.
local function page_and_offset()
  local input = quarto and quarto.doc and quarto.doc.input_file
  local offset = quarto and quarto.project and quarto.project.offset
  if type(input) ~= "string" or type(offset) ~= "string" then
    return nil, nil
  end
  return input, offset
end

-- The page's path from the project root, as make_bdpm_liens.py writes it ("a/b.qmd"):
-- its last folders, one per ".." of the offset, and its file name.
local function page_relative()
  local input, offset = page_and_offset()
  if input == nil then
    return nil
  end
  local _, depth = offset:gsub("%.%.", "")
  local parts = pandoc.path.split(input)
  if #parts <= depth then
    return nil
  end
  return table.concat(parts, "/", #parts - depth, #parts)
end

-- The page's public address: site-url of _quarto.yml (the one line to change when the site
-- moves) and the page's path, or nil outside a project or without a site-url. Read from
-- the file itself, found from the page's own path like the data file below.
local function adresse_page()
  local page = page_relative()
  local input, offset = page_and_offset()
  if page == nil then
    return nil
  end
  local config = pandoc.path.join({ pandoc.path.directory(input), offset, "_quarto.yml" })
  local ouvert, fichier = pcall(io.open, config, "r")
  if not ouvert or not fichier then
    return nil
  end
  local site
  for ligne in fichier:lines() do
    site = site or ligne:match("^%s+site%-url:%s*[\"']?([^\"'%s#]+)")
  end
  fichier:close()
  if site == nil then
    return nil
  end
  -- A file named index is the address of its folder; "glossaire-index" is not.
  local chemin = ("/" .. page):gsub("%.[^./]+$", ".html"):gsub("/index%.html$", "/")
  return (site:gsub("/+$", "")) .. chemin
end

-- True when the inside of a tag is attributes written name="value" and nothing else, none
-- of them an event handler (onload, onclick…). Read attribute by attribute rather than
-- searched for « on…= »: an HTML parser also takes a slash for a separator.
local function attributs_surs(texte)
  local reste = texte
  while true do
    local nom, suite = reste:match('^%s+([%a:%-]+)="[^"<>]*"(.*)$')
    if nom == nil then
      break
    end
    if pandoc.text.lower(nom):match("^on") then
      return false
    end
    reste = suite
  end
  return reste:match("^%s*$") ~= nil
end

-- True for a file shaped as the generator writes a code (tools/build/kit_qr.py): one svg
-- element that holds paths and nothing else, with no attribute that runs a script. The file
-- goes into the page as it is, so anything else is left out.
local function est_un_code(svg)
  local attributs, corps = svg:match("^%s*<svg(%s[^<>]*)>(.-)</svg>%s*$")
  if attributs == nil or not attributs_surs(attributs) then
    return false
  end
  local surs = true
  local reste = corps:gsub("<path(%s[^<>]*)/>", function(du_trace)
    surs = surs and attributs_surs(du_trace)
    return ""
  end)
  return surs and not reste:match("%S")
end

-- The QR code of that address, made before the render by tools/build/make_qr_fiches.py
-- (data/qr/<page>.svg), or nil when it was not built: the page then prints its address
-- without a code. tools/checks/check_qr_fiches.py holds the rendered site to having it.
local function qr_page()
  local page = page_relative()
  local input, offset = page_and_offset()
  if page == nil then
    return nil
  end
  local chemin = pandoc.path.join({ pandoc.path.directory(input), offset, "data", "qr", (page:gsub("%.[^./]+$", ".svg")) })
  local ouvert, fichier = pcall(io.open, chemin, "r")
  if not ouvert or not fichier then
    return nil
  end
  local svg = fichier:read("a")
  fichier:close()
  return est_un_code(svg) and svg or nil
end

-- Whether and when the page was reviewed, as "Sources et relecture" says it.
local function texte_relecture(meta, libelles)
  local relu_par = meta_str(meta, "relu_par")
  local relu_le = meta_str(meta, "relu_le")
  local prochaine = meta_str(meta, "prochaine_relecture")
  local txt
  if relu_par and relu_le then
    txt = string.format(libelles.relu, relu_par, date_fr(relu_le))
  else
    txt = libelles.pas_relu
  end
  if prochaine then
    txt = txt .. string.format(libelles.prochaine, date_fr(prochaine))
  end
  return txt
end

-- data/bdpm-liens.json (outside Quarto, from the working folder), or nil and why not.
local bdpm_cache, bdpm_reason = nil, nil

local function bdpm_data()
  if bdpm_cache == nil then
    bdpm_cache = false
    local input, offset = page_and_offset()
    local file = pandoc.path.join({ "data", "bdpm-liens.json" })
    if input ~= nil then
      file = pandoc.path.join({ pandoc.path.directory(input), offset, file })
    end
    -- A nil file comes with io.open's reason, "<path>: No such file…", kept without the
    -- path (on Windows it is in the ANSI code page); a failed call leaves its error in f.
    local opened, f, reason = pcall(io.open, file, "r")
    if not opened or not f then
      bdpm_reason = tostring(opened and reason and reason:gsub("^.*: ", "") or f)
    else
      local ok, data = pcall(pandoc.json.decode, f:read("a"), false)
      f:close()
      if ok and type(data) == "table" and type(data.substances) == "table" then
        bdpm_cache = data
      else
        bdpm_reason = "sans liste de substances lisible"
      end
    end
  end
  return bdpm_cache or nil, bdpm_reason
end

local function notices_block(meta)
  local liste = meta.substances
  if type(liste) ~= "table" or #liste == 0 then
    return nil
  end
  local data, reason = bdpm_data()
  if not data then
    warn("page-meta : « Notices et RCP officiels » omis, data/bdpm-liens.json illisible : "
      .. reason .. " (tools/build/make_bdpm_liens.py)")
    return nil
  end
  -- Examples of this page's own (a product it cites), before the site-wide ones.
  local cle = page_relative()
  local propres = type(data.pages) == "table" and data.pages[cle or ""] or nil
  -- Every page that lists substances is in pages_lues: a page missing from it has a path
  -- the script did not write (drive letter, page outside the project) or data older than
  -- the page. Say so, rather than fall back silently to the site-wide examples.
  if type(data.pages_lues) == "table" then
    local connue = false
    for _, p in ipairs(data.pages_lues) do
      if p == cle then
        connue = true
        break
      end
    end
    if not connue then
      warn(string.format(
        "page-meta : « %s » absente de data/bdpm-liens.json (pages_lues) ; exemples du site utilisés. "
          .. "Relancez tools/build/make_bdpm_liens.py, ou vérifiez le chemin de la page.",
        cle or "?"
      ))
    end
  end
  local items = {}
  for _, s in ipairs(liste) do
    local nom = stringify(s)
    local choix = (type(propres) == "table" and type(propres[nom]) == "table") and propres[nom] or data.substances[nom]
    if type(choix) == "table" and type(choix.cis) == "string" and type(choix.nom) == "string" then
      local libelle = pandoc.text.upper(pandoc.text.sub(nom, 1, 1)) .. pandoc.text.sub(nom, 2)
      local inlines = pandoc.Inlines({ pandoc.Strong(pandoc.Inlines(libelle)), pandoc.Str(" :"), pandoc.Space() })
      inlines:insert(pandoc.Link(pandoc.Inlines(choix.nom), string.format(BDPM_URL, choix.cis)))
      if choix.association == true then
        inlines:extend(pandoc.Inlines(NOTICES.association))
      end
      table.insert(items, { pandoc.Plain(inlines) })
    end
  end
  if #items == 0 then
    return nil
  end
  -- A JSON null decodes to pandoc.json.null, which is truthy: check the type.
  local date = type(data.mis_a_jour) == "string" and date_fr(data.mis_a_jour) or "?"
  local blocks = pandoc.Blocks({
    pandoc.Header(2, pandoc.Inlines(NOTICES.titre), pandoc.Attr("notices-et-rcp-officiels")),
    pandoc.Para(pandoc.Inlines(NOTICES.intro)),
    pandoc.BulletList(items),
  })
  -- Link to the drug-name search, relative to the page (the site lives under a subpath).
  local offset = quarto and quarto.project and quarto.project.offset
  if type(offset) == "string" then
    local inlines = pandoc.Inlines(NOTICES.autre)
    inlines:insert(pandoc.Link(pandoc.Inlines(NOTICES.chercher), offset .. "/medicaments/chercher.html"))
    inlines:insert(pandoc.Str("."))
    blocks:insert(pandoc.Para(inlines))
  end
  blocks:insert(pandoc.Para({ pandoc.Span(pandoc.Inlines(string.format(NOTICES.source, date)), pandoc.Attr("", { "notices-source" })) }))
  return pandoc.Div(blocks, pandoc.Attr("", { "notices-officielles" }))
end

local function plus_loin_list(meta)
  local items = {}
  local liens = meta.pour_aller_plus_loin
  if type(liens) ~= "table" then
    return items
  end
  for _, l in ipairs(liens) do
    -- An empty url would render as a link to the page itself: skip it (check_content flags it).
    if type(l) == "table" and l.titre ~= nil and l.url ~= nil and stringify(l.url) ~= "" then
      local inlines = pandoc.Inlines({ pandoc.Link(pandoc.Inlines(stringify(l.titre)), stringify(l.url)) })
      if l.site ~= nil then
        local site = stringify(l.site)
        inlines:extend(pandoc.Inlines(" — " .. (SITES[site] or site)))
      end
      table.insert(items, { pandoc.Plain(inlines) })
    end
  end
  return items
end

-- A reference often ends in an identifier with no space in it (« doi:10.1001/archinternmed.
-- 2010.436 », « 2019;12:CD009359 »). Wider than a phone's line, it cannot wrap, and the
-- external-link icon after it went alone onto the next line. A <wbr> after each run of
-- / : ; inside a word, and of dots in a word with a slash (a DOI, an address; never a
-- decimal such as « 0.5 »), gives it break points. It adds no character, so a copied DOI
-- stays intact; none goes before a non-breaking space, which must keep its two words together.
local NBSP = "\194\160"

local function coupures_possibles(texte)
  local inlines = pandoc.Inlines(texte)
  if not FORMAT:match("html") then
    return inlines
  end
  local out = pandoc.Inlines({})
  for _, el in ipairs(inlines) do
    if el.t == "Str" then
      local t, debut, pos = el.text, 1, 1
      local separateurs = t:find("/", 1, true) and "[/:;.]+" or "[/:;]+"
      while true do
        local i, j = t:find(separateurs, pos)
        if not i or j >= #t then
          break
        end
        if t:sub(j + 1, j + 2) ~= NBSP then
          out:insert(pandoc.Str(t:sub(debut, j)))
          out:insert(pandoc.RawInline("html", "<wbr>"))
          debut = j + 1
        end
        pos = j + 1
      end
      out:insert(pandoc.Str(t:sub(debut)))
    else
      out:insert(el)
    end
  end
  return out
end

local function sources_list(meta, libelles)
  local items = {}
  local src = meta.sources
  if type(src) ~= "table" then
    return items
  end
  for _, s in ipairs(src) do
    if type(s) == "table" and s.titre ~= nil then
      local titre = stringify(s.titre)
      local inlines
      if s.url ~= nil and stringify(s.url) ~= "" then
        inlines = pandoc.Inlines({ pandoc.Link(coupures_possibles(titre), stringify(s.url)) })
      else
        inlines = coupures_possibles(titre)
      end
      if s.consulte_le ~= nil then
        inlines:extend(pandoc.Inlines(" (" .. libelles.consulte .. " " .. date_fr(stringify(s.consulte_le)) .. ")"))
      end
      table.insert(items, { pandoc.Plain(inlines) })
    end
  end
  return items
end

-- Bracketed placeholders ("[à compléter : source]", "[Prénom Nom]") become a labelled badge,
-- so that readers see a deliberate mark rather than stray brackets (user panel, round 2: 8
-- of 10 testers lost trust over raw brackets), and never take an example for real content.
-- A bracket is a placeholder unless it is recognised as real text: the rule, and how to keep
-- a bracket as it is ([[texte]]{.crochets}), are in docs/regles-redaction.md §6.
-- tools/checks/crochets.py reads the sources with the same rule; tests/test_crochets.py runs
-- the same cases through both.

-- A bracket with one of these words is a placeholder anywhere, table cells included.
local MOTS_A_COMPLETER = { "compléter", "vérifier", "to confirm", "à construire", "à publier",
  "à préciser", "à demander", "à valider", "draft", "à confirmer", "mettre en place", "à fournir",
  "à remplacer", "à rédiger", "to be completed" }

-- What a real bracket may hold, or begin with: a file type, a language, a date of access.
local ETIQUETTES_REELLES = { "pdf", "sic", "ndlr", "en ligne", "en anglais", "consulté le", "cité le" }

local function caracteres(texte)
  local liste = {}
  for _, code in utf8.codes(texte) do
    table.insert(liste, utf8.char(code))
  end
  return liste
end

-- pandoc.text, not string: on Windows string.lower reads UTF-8 bytes as Latin-1 and breaks
-- accented letters, so "compléter" never matched.
local function est_lettre(c)
  return pandoc.text.lower(c) ~= pandoc.text.upper(c)
end

local function est_alphanumerique(c)
  return c ~= nil and (c:match("^%d$") ~= nil or est_lettre(c))
end

local function a_un_alphanumerique(texte)
  for _, c in ipairs(caracteres(texte)) do
    if est_alphanumerique(c) then
      return true
    end
  end
  return false
end

-- Three letters or more and no digit: "ligne", not "IC", "mg" or "CYP2D6".
local function a_un_mot(texte)
  local lettres, chiffre = 0, false
  for _, c in ipairs(caracteres(texte .. " ")) do
    if not est_alphanumerique(c) then
      if lettres >= 3 and not chiffre then
        return true
      end
      lettres, chiffre = 0, false
    elseif est_lettre(c) then
      lettres = lettres + 1
    else
      chiffre = true
    end
  end
  return false
end

local function a_un_mot_a_completer(texte)
  local bas = pandoc.text.lower(texte)
  for _, mot in ipairs(MOTS_A_COMPLETER) do
    if bas:find(mot, 1, true) then
      return true
    end
  end
  return false
end

local function est_etiquette_reelle(texte)
  local bas = pandoc.text.lower(texte)
  for _, debut in ipairs(ETIQUETTES_REELLES) do
    if bas:sub(1, #debut) == debut and not est_alphanumerique(caracteres(bas:sub(#debut + 1))[1]) then
      return true
    end
  end
  return false
end

-- Part of a word or of a chemical name: REMEDI[e]S, patient[e]s, 2-[4-(…)phényl]propanoïque.
local function est_dans_un_mot(avant, apres)
  local a, b = caracteres(avant), caracteres(apres)
  local n = #a
  if est_alphanumerique(a[n]) or est_alphanumerique(b[1]) then
    return true
  end
  return (a[n] == "-" and (a[n - 1] == ")" or est_alphanumerique(a[n - 1])))
    or (b[1] == "-" and est_alphanumerique(b[2]))
end

-- texte: the bracket, its two ends included; avant and apres: the text on each side.
-- ctx: what the bracket is in (maquette: the page, tableau, lien, citation).
local function est_a_completer(texte, ctx, avant, apres)
  local dedans = texte:sub(2, -2)
  if a_un_mot_a_completer(dedans) then
    return true
  end
  if est_dans_un_mot(avant, apres) then
    return false
  end
  if ctx.maquette then
    return a_un_alphanumerique(dedans)
  end
  if ctx.tableau or ctx.lien or ctx.citation then
    return false
  end
  if dedans:match("^[Xx][Xx]+$") then
    return true
  end
  return a_un_mot(dedans) and not est_etiquette_reelle(dedans) and not dedans:find("%d[,.]%d")
end

-- How many « are still open after this text.
local function guillemets_ouverts(texte)
  local _, ouverts = texte:gsub("«", "")
  local _, fermes = texte:gsub("»", "")
  return ouverts - fermes
end

-- From the "[" at texte[p] (texte: what is left of inlines[i], a Str) to its matching "]":
-- the inlines, the text after it, and the index of the last inline used; or nil.
local function crochets_depuis(inlines, i, texte, p)
  local run, profondeur = pandoc.Inlines({}), 0
  local s, j = texte:sub(p), i
  while j <= #inlines do
    if j > i then
      s = inlines[j].t == "Str" and inlines[j].text or nil
    end
    local pos = 1
    while s do
      local k = s:find("[%[%]]", pos)
      if not k then
        break
      end
      profondeur = profondeur + (s:sub(k, k) == "[" and 1 or -1)
      if profondeur == 0 then
        run:insert(pandoc.Str(s:sub(1, k)))
        return run, s:sub(k + 1), j
      end
      pos = k + 1
    end
    run:insert(s and pandoc.Str(s) or inlines[j])
    j = j + 1
  end
  return nil
end

local function badge(run, libelles)
  local contenu = pandoc.Inlines({})
  -- Not the colour alone: said in words, unless the bracket already says it.
  if not a_un_mot_a_completer(stringify(run)) then
    contenu:insert(pandoc.Span({ pandoc.Str(libelles.badge) }, pandoc.Attr("", { "visually-hidden" })))
  end
  contenu:extend(run)
  return pandoc.Span(contenu, pandoc.Attr("", { "a-completer" }, { { "title", libelles.badge_titre } }))
end

local function avec(ctx, cle)
  local copie = {}
  for k, v in pairs(ctx) do
    copie[k] = v
  end
  copie[cle] = true
  return copie
end

local marquer_inlines, marquer_blocs

-- One inline that is not a Str, with the badges of what it holds.
local function marquer_element(el, ctx, etat)
  if el.t == "Note" then
    el.content = marquer_blocs(el.content, ctx)
    return el
  end
  local garde = el.t == "Cite" or (el.t == "Span" and el.classes:includes("crochets"))
  if garde or pandoc.utils.type(el.content) ~= "Inlines" then
    return el
  end
  local dans = (el.t == "Quoted" and "citation") or (el.t == "Link" and "lien")
  el.content = marquer_inlines(el.content, dans and avec(ctx, dans) or ctx, etat)
  -- An example link goes nowhere: text that says so, not something to click.
  if el.t == "Link" and ctx.maquette and (el.target == "#" or el.target == "") then
    local contenu = pandoc.Inlines(el.content)
    contenu:insert(pandoc.Str(ctx.libelles.lien_exemple))
    return pandoc.Span(contenu, pandoc.Attr("", { "lien-exemple" }))
  end
  return el
end

-- The badges of a list of inlines. etat follows the block through its nested inlines:
-- guillemets (the « still open) and avant (the text just before).
marquer_inlines = function(inlines, ctx, etat)
  local out = pandoc.Inlines({})
  local function emettre(texte)
    if texte ~= "" then
      out:insert(pandoc.Str(texte))
      etat.guillemets = etat.guillemets + guillemets_ouverts(texte)
      etat.avant = texte
    end
  end
  local i = 1
  while i <= #inlines do
    local el = inlines[i]
    if el.t == "Str" then
      local texte = el.text
      local p = texte:find("[", 1, true)
      while p do
        local avant = texte:sub(1, p - 1)
        local run, apres, j = crochets_depuis(inlines, i, texte, p)
        local ouverts = etat.guillemets + guillemets_ouverts(avant)
        local ici = ouverts > 0 and avec(ctx, "citation") or ctx
        if run and est_a_completer(stringify(run), ici, avant ~= "" and avant or etat.avant, apres) then
          emettre(avant)
          out:insert(badge(run, ctx.libelles))
          etat.avant = "]"
          i, texte = j, apres
          p = texte:find("[", 1, true)
        else
          p = texte:find("[", p + 1, true)
        end
      end
      emettre(texte)
    else
      local marque = marquer_element(el, ctx, etat)
      if pandoc.utils.type(el.content) ~= "Inlines" then
        etat.avant = " "
      end
      out:insert(marque)
    end
    i = i + 1
  end
  return out
end

marquer_blocs = function(blocs, ctx)
  return blocs:walk({
    traverse = "topdown",
    Inlines = function(inlines)
      return marquer_inlines(inlines, ctx, { guillemets = 0, avant = " " }), false
    end,
    -- A table holds values, its caption is prose.
    Table = function(t)
      if ctx.tableau then
        return nil
      end
      local legende = marquer_blocs(t.caption.long, ctx)
      local marque = t:walk({
        traverse = "topdown",
        Inlines = function(inlines)
          return marquer_inlines(inlines, avec(ctx, "tableau"), { guillemets = 0, avant = " " }), false
        end,
      })
      marque.caption.long = legende
      return marque, false
    end,
  })
end

-- The title and the description reach the banner of the page through its metadata.
local function marquer_meta(meta, ctx)
  for _, cle in ipairs({ "title", "subtitle", "description" }) do
    if pandoc.utils.type(meta[cle]) == "Inlines" then
      meta[cle] = marquer_inlines(meta[cle], ctx, { guillemets = 0, avant = " " })
    end
  end
end

-- Pages written with "###" directly under the title (no "##") skip a heading level:
-- shift them up so the outline goes h1 -> h2 -> h3 (RGAA 9.1).
local function fix_heading_levels(blocks)
  local min_level = 7
  blocks:walk({ Header = function(h)
    if h.level < min_level then
      min_level = h.level
    end
  end })
  if min_level >= 3 and min_level < 7 then
    local shift = min_level - 2
    return blocks:walk({ Header = function(h)
      h.level = h.level - shift
      return h
    end })
  end
  return blocks
end

function Pandoc(doc)
  local meta = doc.meta
  local statut = meta_str(meta, "statut")
  local libelles = LIBELLES[meta_str(meta, "lang") or "fr"] or LIBELLES.fr
  -- A quoted "true" too: check_content.py refuses it, but readers must not miss the notice.
  local maquette = meta_str(meta, "maquette") == "true"
  local ctx = { maquette = maquette, libelles = libelles }
  doc.blocks = marquer_blocs(fix_heading_levels(doc.blocks), ctx)
  marquer_meta(meta, ctx)

  -- What the page says of itself, above its text: demonstration, draft, date.
  local entete = pandoc.Blocks({})
  if maquette then
    entete:insert(pandoc.Div({
      pandoc.Para({ pandoc.Strong(pandoc.Inlines(libelles.maquette)) }),
      pandoc.Para(pandoc.Inlines(libelles.maquette_texte)),
    }, pandoc.Attr("", { "notice-maquette" }, { { "role", "note" }, { "aria-label", libelles.maquette } })))
  end
  if statut == "brouillon" then
    entete:insert(pandoc.Div(
      { pandoc.Para(pandoc.Inlines(libelles.brouillon)) },
      pandoc.Attr("", { "statut-brouillon" }, { { "role", "note" } })
    ))
  end

  -- A visible last-update date (front matter mise_a_jour), for pages that must stay
  -- current, such as the official alerts feed: a stale feed must look stale.
  local maj = meta_str(meta, "mise_a_jour")
  if maj then
    entete:insert(pandoc.Para({
      pandoc.Span(pandoc.Inlines(string.format(libelles.maj, date_fr(maj))), pandoc.Attr("", { "mise-a-jour" })),
    }))
  end

  -- Paper. The button is plain HTML with the one line of script it needs; the line that
  -- only prints is an empty box whose text is an attribute, written by theme.scss in
  -- @media print: on screen it is nothing, for a screen reader and for the search index
  -- alike. A page without statut is not a content page (home, listings): no line.
  if meta_str(meta, "imprimer") == "true" then
    entete:insert(pandoc.RawBlock("html", string.format(
      '<p class="imprimer"><button type="button" class="btn btn-outline-primary" onclick="window.print()">%s</button></p>',
      libelles.imprimer
    )))
  end
  if statut ~= nil then
    local adresse = adresse_page()
    local texte = (adresse and string.format(libelles.imprime_depuis, adresse) or "")
      .. texte_relecture(meta, libelles) .. libelles.imprime_a_jour
    -- The QR code of the address, for paper only like the line: hidden on screen by
    -- theme.scss, and from assistive technologies (the address is written in the line).
    -- Inlined, so that it is there when the page is printed: an image that is not shown
    -- may not be loaded yet.
    local qr = adresse and qr_page()
    local ligne = pandoc.Div({}, pandoc.Attr("", { "ligne-impression" }, { { "data-texte", texte } }))
    if qr then
      -- One block for the code and its line: the code is at the right of the line on every
      -- page, whatever comes before (the draft banner is an inline box, which a bare
      -- float would sit beside) and without running over what follows.
      entete:insert(pandoc.Div({
        pandoc.RawBlock("html", '<div class="qr-impression" aria-hidden="true">' .. qr .. "</div>"),
        ligne,
      }, pandoc.Attr("", { "bloc-impression" })))
    else
      entete:insert(ligne)
    end
  end
  entete:extend(doc.blocks)
  doc.blocks = entete

  local notices = notices_block(meta)
  if notices then
    doc.blocks:insert(notices)
  end

  local liens = plus_loin_list(meta)
  if #liens > 0 then
    doc.blocks:insert(pandoc.Div({
      pandoc.Header(2, pandoc.Inlines(libelles.plus_loin), pandoc.Attr("pour-aller-plus-loin")),
      pandoc.BulletList(liens),
    }, pandoc.Attr("", { "plus-loin" })))
  end

  local items = sources_list(meta, libelles)
  if statut ~= nil or #items > 0 then
    local bloc = pandoc.Blocks({})
    bloc:insert(pandoc.Header(2, pandoc.Inlines(libelles.sources), pandoc.Attr("sources-et-relecture")))
    if #items > 0 then
      bloc:insert(pandoc.BulletList(items))
    end
    bloc:insert(pandoc.Para(pandoc.Inlines(texte_relecture(meta, libelles))))
    doc.blocks:insert(pandoc.Div(bloc, pandoc.Attr("", { "sources-relecture" })))
  end

  return doc
end
