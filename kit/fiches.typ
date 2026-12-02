// Counter cards: the same card four times on an A4 page, to cut along the dashed lines
// (each card is A6) and slip into the bag with the prescription.
#import "commun.typ": *
#show: base

#let large = 105mm
#let haut = 148.5mm
#let coupe(angle, longueur) = line(angle: angle, length: longueur, stroke: (paint: filet, thickness: 0.5pt, dash: "dashed"))
#set page(paper: "a4", margin: 0pt, foreground: {
  place(top + left, dx: large, coupe(90deg, 2 * haut))
  place(top + left, dy: haut, coupe(0deg, 2 * large))
})

#let tons = (retenir: (vert, vert-clair), consulter: (alerte, alerte-clair))

#let encadre(bloc) = {
  let (trait, fond) = tons.at(bloc.ton, default: (signal, brume))
  block(width: 100%, fill: fond, radius: 4pt, inset: (x: 7pt, y: 5pt), {
    text(font: police-titres, weight: 700, size: 9.5pt, fill: trait, bloc.titre)
    v(-1.5pt)
    puces(bloc.puces, pastille: trait, espace: 0.62em)
  })
}

#let fiche = block(width: large, height: haut, inset: 6.5mm, {
  tient("fiche " + d.id, {
    set text(size: 8.6pt)
    set par(leading: 0.5em)
    // On a card the boxes would hide a mark across the page: a proof says so in its first line.
    grid(
      columns: (1fr, auto), align: horizon,
      text(size: 6.8pt, weight: 600, fill: signal, tracking: 0.08em, upper(d.site)),
      if est-epreuve {
        box(fill: ambre-clair, radius: 3pt, inset: (x: 5pt, y: 2pt), text(size: 6.8pt, weight: 700, fill: ambre, tracking: 0.08em, "ÉPREUVE"))
      },
    )
    v(-1pt)
    titre(13pt, d.titre)
    v(1pt)
    stack(spacing: 2.2mm, ..d.blocs.map(encadre))
    v(1fr)
    grid(
      columns: (21mm, 1fr), gutter: 3.5mm, align: bottom,
      code-qr(21mm),
      {
        text(font: police-titres, weight: 700, size: 9pt, fill: signal, d.invite)
        linebreak()
        adresse(6pt)
        v(1pt)
        for centre in d.centres {
          text(size: 7.6pt, strong(centre.nom) + " (" + centre.departements + ")\u{00A0}: " + strong(centre.telephone))
          linebreak()
        }
      },
    )
    v(1mm)
    mention(taille: 6pt, motifs: false)
  })
})

#grid(columns: (large, large), rows: (haut, haut), fiche, fiche, fiche, fiche)
