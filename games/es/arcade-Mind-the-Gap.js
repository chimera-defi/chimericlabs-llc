self.ES_DICT={
"exact": {
"Play again": "Jugar otra vez",
"Send my path to Understudy →": "Envía mi ruta a Understudy →",
"A · Late bell": "A · Tardía",
"B · Early bell": "B · Temprana",
"Open save": "Abrir",
"Steer the tug under the falling ducklings. Drag, tap or use left and right arrows.": "Guía el remolcador bajo los patitos que caen. Arrastra, toca o usa las flechas izquierda y derecha.",
"Mute sounds": "Silenciar sonidos",
"Pause": "Pausa",
"Replay same wave": "Repetir la misma ola",
"Set launch pressure between 0 and 1.": "Ajusta la presión de lanzamiento entre 0 y 1.",
"Use a Low Water ticket from the previous shore.": "Usa un boleto de Low Water de la orilla anterior.",
"A caught wave or a ringing bell is needed.": "Hace falta una ola atrapada o una campana que suene.",
"All aboard!": "¡Todos a bordo!",
"Safe and sound": "Sanos y salvos",
"The captain gave Mum his hat.": "El capitán le dio su sombrero a Mamá.",
"Try for five to earn Mum a hat.": "¡Cinco y Mamá gana un sombrero!",
"Resume": "Continuar",
"Enable sounds": "Activar sonidos",
"Bell": "Campana",
"Bucket lift +": "Elevador de cubeta +",
"Drag the tug ↔": "Arrastra el remolcador ↔",
"Caught at +": "Atrapada en +",
"First contact +": "Primer contacto +",
"That ride needs a different file.": "Ese viaje necesita otro archivo.",
"Choose a caught Wave or a winning Low Water ticket.": "Elige una ola atrapada o un boleto ganador de Low Water.",
"Peak bell": "Campana en la cresta",
"Paused": "En pausa"
},
"patterns": [
[
"^(\\d+) in the bucket · (\\d+) swimming$",
"$1 en el cubo · $2 nadando"
],
[
"^(\\d+) in the bucket$",
"$1 en el cubo"
],
[
"^Bell (\\d+) ms$",
"Campana $1 ms"
],
[
"^Peak bell (\\d+) ms$",
"Campana alta $1 ms"
],
[
"^First contact \\+(.+?) mm$",
"Primer contacto +$1 mm"
],
[
"^Bucket lift \\+(.+?) mm$",
"Elevación del cubo +$1 mm"
],
[
"^Caught at \\+(.+?) mm$",
"Atrapado a +$1 mm"
],
[
"^(.+?) swimming$",
"$1 nadando"
],
[
"^(.+?) caught$",
"$1 atrapado"
]
]
};
