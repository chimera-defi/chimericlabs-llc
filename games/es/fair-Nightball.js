self.ES_DICT={
"exact": {
"NIGHTBALL · Two worlds, one sun": "NIGHTBALL · Dos mundos, un sol",
"Two floating cities with a sun between them": "Dos ciudades flotantes con un sol entre ellas",
"Enable sound": "Activar sonido",
"Pause": "Pausa",
"Reset rally": "Reiniciar rally",
"Rejoin windows": "Reunir ventanas",
"SPACE": "ESPACIO",
"Mute": "Silenciar",
"Resume": "Continuar",
"Keep the sun up": "Mantén el sol arriba",
"Move this window to change gravity": "Mueve esta ventana para cambiar la gravedad",
"Move the other window above or beside this one": "Mueve la otra ventana arriba o al lado de esta",
"12 returns until the eclipse": "12 devoluciones hasta el eclipse",
"Tap your half as the sun arrives": "Toca tu mitad cuando llegue el sol",
"The sun fell": "Cayó el sol",
"Serve": "Saque",
"Play solo": "Jugar solo",
"Tap!": "¡Toca!",
"Space!": "¡Espacio!",
"Ready": "Listo",
"Too early": "Muy pronto",
"Perfect!": "¡Perfecto!",
"Space when the sun is circled": "Espacio cuando el sol esté rodeado",
"Watch the other city": "Mira la otra ciudad",
"Tap when the sun comes back": "Toca cuando vuelva el sol",
"Press Space as the sun comes back": "Presiona Espacio cuando vuelva el sol",
"Eclipse!": "¡Eclipse!",
"Both cities are back.": "Las dos ciudades están de vuelta.",
"The second window was blocked. Allow pop-ups here or choose 2 players.": "La segunda ventana está bloqueada. Permite las ventanas emergentes aquí o elige 2 jugadores.",
"BUTTON": "BOTÓN",
"Space": "Espacio",
"Ride SKYSPINE from ring": "Sube a SKYSPINE desde el anillo",
"ms on your first catch": "ms en tu primera atrapada",
"Return the sun once. Pause to ride SKYSPINE.": "Devuelve el sol una vez. Pausa para subir a SKYSPINE.",
"’s turn": ": su turno",
"Two windows": "Dos ventanas",
"F for Pepper · J for Mochi": "F para Pepper · J para Mochi",
"2 players": "2 jugadores",
"Keep it up together": "Manténganla en el aire juntos",
"A little early. Wait for the bright circle.": "Un poco antes de tiempo. Espera el círculo brillante.",
"All aboard!": "¡Todos a bordo!",
"Time out": "Pausa",
"Your rally is on hold": "Tu peloteo está en pausa",
"Finding the other window": "Buscando la otra ventana",
"Set the two cities side by side.": "Pon las dos ciudades una al lado de la otra.",
"Tap when the sun is circled": "Toca cuando el sol esté en el círculo",
"The other city closed.": "La otra ciudad se cerró.",
"Back on one screen.": "De vuelta en una pantalla.",
"Couldn’t pair the windows. Play together on one screen.": "No se pudieron unir las ventanas. Jueguen juntos en una pantalla.",
"Retry": "Otra vez",
"Light all 12 windows for the eclipse": "Enciende las 12 ventanas para el eclipse"
},
"patterns": [
[
"^Space now!$",
"¡Espacio ahora!"
],
[
"^Tap now!$",
"¡Toca ahora!"
],
[
"^(\\d+) returns?$",
"$1 devoluciones"
],
[
"^(.+?) missed\\. Tap as it reaches the paw\\.$",
"$1 falló. Toca cuando llegue a la pata."
],
[
"^Press Space as it arrives$",
"Presiona Espacio cuando llegue"
],
[
"^Tap as it arrives$",
"Toca cuando llegue"
],
[
"^Press ([FJ]) as it arrives$",
"Presiona $1 cuando llegue"
],
[
"^([FJ]) now!$",
"¡$1 ahora!"
],
[
"^1 return$",
"1 devolución"
],
[
"^Light all (\\d+) windows for the eclipse$",
"Enciende las $1 ventanas para el eclipse"
],
[
"^(.+?) missed\\. Tap as it reaches the paw\\.$",
"$1 falló. Toca cuando llegue a la pata."
],
[
"^SKYSPINE \\+(.+?) ms on your first catch$",
"SKYSPINE +$1 ms en tu primera atrapada"
],
[
"^Ride SKYSPINE from ring (.+?) ↗$",
"Sube a SKYSPINE desde el anillo $1 ↗"
],
[
"^(.+?) ms on your first catch$",
"$1 ms en tu primera atrapada"
],
[
"^(.+?)’s turn$",
"Turno de $1"
]
]
};
