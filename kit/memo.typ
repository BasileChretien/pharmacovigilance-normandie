// The memo for a care home or home-care team: A4, one side, to pin in the care room.
#import "commun.typ": *
#show: base
#let marge = 16mm
#set page(paper: "a4", margin: (x: marge, top: 0pt, bottom: 8mm), background: filigrane())

#tient("mémo", {
  pad(x: -marge, bandeau(marge, logo: 10mm, grand: 15pt, petit: 9.5pt))
  v(10mm)
  titre(29pt, d.titre)
  v(5mm)
  for (rang, bloc) in d.blocs.enumerate() {
    let corps = {
      text(font: police-titres, weight: 700, size: 16pt, fill: signal, bloc.titre)
      v(1mm)
      set text(size: 13pt)
      puces(bloc.puces, pastille: signal, espace: 0.9em)
    }
    if rang == 0 { corps } else {
      block(width: 100%, fill: brume, radius: 6pt, inset: 12pt, stroke: (left: 4pt + signal), corps)
    }
    v(5mm)
  }
  v(1fr)
  grid(
    columns: (42mm, 1fr), gutter: 9mm, align: bottom,
    {
      text(font: police-titres, weight: 700, size: 13pt, fill: signal, d.invite)
      v(0.5mm)
      code-qr(42mm)
      v(-1mm)
      adresse(7.5pt)
    },
    {
      text(size: 11.5pt, "Un doute, un cas à déclarer\u{00A0}? Appelez le centre de votre département.")
      v(1.5mm)
      grid(columns: (1fr, 1fr), gutter: 5mm, ..d.centres.map(c => carte-centre(c, numero: 17pt)))
    },
  )
  v(6mm)
  urgences(taille: 10.5pt)
  v(3mm)
  mention(taille: 7.5pt)
})
