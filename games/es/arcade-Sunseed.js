self.ES_DICT={
"exact": {
"Take Pip to dinner →": "Lleva a Pip a cenar →",
"New window": "Ventana nueva",
"Sunseed. Pull back and release to roll Pip's strawberry into the glowing doorway.": "Sunseed. Jala hacia atrás y suelta para rodar la fresa de Pip hasta la puerta brillante.",
"Chip the rim first": "Primero pica el borde",
"No gold line": "Sin línea dorada",
"Missing landing": "Falta la zona de aterrizaje",
"bold italic": "negrita cursiva",
"Home for cake!": "¡A casa por pastel!",
"In the jam!": "¡En la mermelada!",
"Stuck in the icing!": "¡Atascado!",
"italic bold": "cursiva negrita",
"One roll": "Un tiro",
"Aim for the door. Miss the jam.": "Apunta a la puerta. Evita la mermelada.",
"Try a longer pull.": "Jala más fuerte.",
"Pull more to the right.": "Jala más hacia la derecha.",
"Three rolls used.": "Tres tiros usados.",
"Play again": "Jugar otra vez",
"Retry": "Reintentar",
"Release to roll": "Suelta para rodar",
"Hold on, Pip!": "¡Aguanta, Pip!",
"Pull back to roll again.": "Jala para rodar otra vez.",
"Drag down to roll up.": "Arrastra hacia abajo.",
"Pull back, then let go.": "Jala y luego suelta.",
"Sample sun. Roll Pip to the door.": "Sol de prueba. Rueda a Pip a la puerta.",
"No sun. Pull harder on dry icing.": "Sin sol. Jala más fuerte: está seco.",
"Melted icing steers the berry.": "El glaseado derretido guía la fresa.",
"Your tea melted the icing. Pull back to roll.": "Tu té derritió el glaseado. Jala para rodar.",
"Roll Pip home. Bright grooves pull harder.": "Lleva a Pip a casa. Los brillantes jalan más fuerte.",
". Pip saved you a slice.": ". Pip te guardó una rebanada.",
"Pull more to the left.": "Jala más a la izquierda."
},
"patterns": [
[
"^(\\d+) rolls\\. Pip saved you a slice\\.$",
"$1 tiros. Pip te guardó un pedazo."
],
[
"^One roll\\. Pip saved you a slice\\.$",
"Un tiro. Pip te guardó un pedazo."
],
[
"^(\\d+) rolls$",
"$1 tiros"
],
[
"^(.+?)\\. Pip saved you a slice\\.$",
"$1. Pip te guardó un pedazo."
]
]
};
