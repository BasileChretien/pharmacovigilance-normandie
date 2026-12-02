// Shared by the documents of the communication kit (data/kit.yml, tools/build/make_kit.py).
//
// A template holds the layout and a few labels, never a sentence about a medicine, an
// address or a phone number: all of that comes from donnees.json, which make_kit.py writes
// beside this file from the pages of the site, data/contacts.yml and _quarto.yml.
// Colours are the site's tokens (assets/theme.scss), read by name: no colour is typed
// here. Every text/background pair used is one of tools/checks/contrast_pairs.yml.

#let d = json("donnees.json")
#let couleur(nom) = rgb(d.couleurs.at(nom))

#let encre = couleur("pv-ink")
#let encre-douce = couleur("pv-ink-quiet")
#let papier = couleur("pv-paper")
#let brume = couleur("pv-mist")
#let filet = couleur("pv-rule")
#let signal = couleur("pv-signal")
#let manche = couleur("pv-manche")
#let manche-texte = couleur("pv-manche-texte")
#let ecume = couleur("pv-ecume")
#let vert = couleur("pv-green-ink")
#let vert-clair = couleur("pv-green-tint")
#let alerte = couleur("pv-alert")
#let alerte-clair = couleur("pv-alert-tint")
#let ambre = couleur("pv-amber")
#let ambre-clair = couleur("pv-amber-tint")

#let police-texte = ("Atkinson Hyperlegible Next",)
#let police-titres = ("Bricolage Grotesque", "Atkinson Hyperlegible Next")

#let base(corps) = {
  set document(title: d.titre, author: d.site)
  set text(font: police-texte, lang: "fr", fill: encre, hyphenate: false)
  set par(leading: 0.55em, justify: false)
  corps
}

#let titre(taille, corps) = text(font: police-titres, weight: 800, size: taille, corps)

// A sentence of a page: pieces of plain text, some bold, some superscript (2e). Never
// evaluated as markup.
#let riche(morceaux) = morceaux.map(m => {
  let mot = if m.at("exposant", default: false) { super(m.texte) } else { m.texte }
  if m.gras { strong(mot) } else { mot }
}).join()

#let puces(liste, pastille: encre, espace: 0.75em) = list(
  marker: box(move(dy: -0.22em, circle(radius: 0.17em, fill: pastille))),
  spacing: espace,
  body-indent: 0.6em,
  ..liste.map(riche),
)

// The content must hold in its container (a page, a card): a page that grows on the site
// stops the build here instead of printing a second sheet or a cut sentence.
#let tient(quoi, corps) = layout(taille => {
  let hauteur = measure(block(width: taille.width, corps)).height
  assert(
    hauteur <= taille.height,
    message: quoi + " : le contenu dépasse de " + str(calc.round((hauteur - taille.height).mm(), digits: 1)) + " mm",
  )
  block(width: taille.width, height: taille.height, corps)
})

// The QR code and the address it holds, written out for whoever cannot scan it.
#let code-qr(cote) = image("qr.svg", width: cote, alt: "Code QR vers " + d.adresse_lisible)
#let adresse(taille) = text(size: taille, fill: encre-douce, d.adresse_lisible.replace("/", "/\u{200B}"))

// A proof: said across the page and in its last line, with the reasons (make_kit.py).
// That line also holds the day of the build and the reference of what the document says.
#let est-epreuve = d.epreuve.len() > 0
#let filigrane(taille: 118pt) = if est-epreuve {
  place(center + horizon, rotate(-32deg, text(
    font: police-titres, size: taille, weight: 800, fill: ambre-clair, tracking: 0.06em, "ÉPREUVE",
  )))
}
#let mention(taille: 8pt, motifs: true) = if est-epreuve {
  let pourquoi = if motifs { "\u{00A0}: " + d.epreuve.join(", ") } else { "" }
  text(size: taille, fill: ambre, weight: 600, "Épreuve du " + d.edition + " (réf.\u{00A0}" + d.reference + "), à ne pas diffuser" + pourquoi + ".")
} else {
  text(size: taille, fill: encre-douce, "Édition du " + d.edition + ", référence " + d.reference + ".")
}

#let bandeau(marge, logo: 13mm, grand: 19pt, petit: 11pt) = block(
  width: 100%, fill: manche, inset: (x: marge, y: 0.6 * logo),
  grid(
    columns: (auto, 1fr), gutter: 0.8 * logo, align: horizon,
    image("logo-mark-sombre.svg", height: logo),
    {
      text(font: police-titres, weight: 700, size: grand, fill: manche-texte, d.site)
      linebreak()
      text(size: petit, fill: ecume, d.centres.map(c => c.nom).join(" · "))
    },
  ),
)

#let carte-centre(centre, numero: 22pt) = block(
  width: 100%, fill: brume, radius: 6pt, inset: 0.55 * numero, stroke: (left: 4pt + signal),
  {
    text(font: police-titres, weight: 700, size: 0.62 * numero, centre.nom)
    linebreak()
    text(fill: encre-douce, size: 0.5 * numero, centre.departements)
    linebreak()
    v(-0.2em)
    text(font: police-titres, weight: 800, size: numero, centre.telephone)
  },
)

#let majuscule(mots) = upper(mots.clusters().first()) + mots.clusters().slice(1).join()

#let urgences(taille: 11pt) = block(
  width: 100%, fill: alerte-clair, radius: 6pt, inset: (x: 1.1 * taille, y: 0.8 * taille),
  {
    set text(size: taille)
    grid(
      columns: d.urgences.len() * (1fr,), gutter: taille,
      ..d.urgences.map(u => {
        text(fill: alerte, weight: 700, u.libelle)
        linebreak()
        text(weight: 700, size: 1.4em, u.numeros.join(" ou "))
        if "nom" in u {
          linebreak()
          text(fill: encre-douce, size: 0.9em, majuscule(u.nom) + if "precision" in u { ", " + u.precision } else { "" })
        }
      }),
    )
  },
)
