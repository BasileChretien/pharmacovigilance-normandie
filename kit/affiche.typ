// The poster for a waiting room or a pharmacy: A4, read from a few steps away.
#import "commun.typ": *
#show: base
#let marge = 18mm
#set page(paper: "a4", margin: (x: marge, top: 0pt, bottom: 8mm), background: filigrane())

#tient("affiche", {
  pad(x: -marge, bandeau(marge))
  v(9mm)
  titre(38pt, d.titre)
  v(8mm)
  grid(
    columns: (1fr, 38mm), gutter: 6mm, align: horizon,
    {
      set text(size: 18.5pt)
      puces(d.blocs.first().puces, pastille: vert, espace: 0.9em)
    },
    image("mascotte.svg", width: 38mm),
  )
  v(1fr)
  grid(
    columns: (60mm, 1fr), gutter: 11mm, align: bottom,
    {
      text(font: police-titres, weight: 700, size: 18pt, fill: signal, d.invite)
      v(1mm)
      code-qr(60mm)
      v(-1mm)
      adresse(8.5pt)
    },
    {
      text(size: 13.5pt, "Une question\u{00A0}? Appelez le centre de votre département.")
      v(2mm)
      stack(spacing: 5mm, ..d.centres.map(c => carte-centre(c, numero: 25pt)))
    },
  )
  v(8mm)
  urgences(taille: 12.5pt)
  v(4mm)
  mention(taille: 8pt)
})
