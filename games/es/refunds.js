self.ES_DICT={
"exact": {
"Seven Refunds · A four-dimensional aquarium": "Seven Refunds · Un acuario de cuatro dimensiones",
"Receipt 0008": "Recibo 0008",
"I paid for eight octopuses.": "Pagué por ocho pulpos.",
"How many did I get?": "¿Cuántos me llegaron?",
"Tap a jar to mark it, then check the order.": "Toca un frasco para marcarlo y luego revisa el pedido.",
"Check the order": "Revisar el pedido",
"4D slice angle": "Ángulo del corte 4D",
"Fold the receipt into a movie": "Dobla el recibo para hacer una película",
"Eight exposures": "Ocho exposiciones",
"Body slice": "Corte del cuerpo",
"Tilt": "Inclinar",
"This receipt contains eight slices of your order. The simulation averages light across each strip and adds a warm tint.": "Este recibo contiene ocho cortes de tu pedido. La simulación promedia la luz de cada tira y le añade un tono cálido.",
"Print on clear film at actual size. Four folds put the two panels 8 mm apart. Turn the sleeve slowly in direct sunlight and watch the tracing paper on the back.": "Imprime en película transparente a tamaño real. Cuatro dobleces separan los dos paneles 8 mm. Gira la funda despacio bajo la luz del sol y mira el papel de calcar del reverso.",
"The SVG measures 200 × 260 mm.": "El SVG mide 200 × 260 mm.",
"Save this receipt ↓": "Guarda este recibo ↓",
"How can they all be connected?": "¿Cómo pueden estar todos conectados?",
"A flat slice through your fingertips shows five separate circles. Turn the slice toward your palm and they meet. Here each slice has three dimensions.": "Un corte plano por las yemas de tus dedos muestra cinco círculos separados. Gira el corte hacia tu palma y se unen. Aquí cada corte tiene tres dimensiones.",
"Only the body and arms enter the count. Eyes, spots, suckers and glass are decoration. The jars mark where the tips first appeared.": "Solo cuentan el cuerpo y los brazos. Ojos, manchas, ventosas y vidrio son decoración. Los frascos marcan dónde aparecieron primero las puntas.",
"Camera orbit": "Órbita de cámara",
"Mark one arm in blue": "Marca un brazo en azul",
"Show jar outlines": "Mostrar contornos de frascos",
"Purchase": "Compra",
"Eight glass jars hold orange coiled shapes. Rotating the 3D slice of a four-dimensional animal reveals what joins the pieces.": "Ocho frascos de vidrio guardan formas naranjas enrolladas. Al girar el corte 3D de un animal de cuatro dimensiones se revela lo que une las piezas.",
"Simulated backlit print of the eight measured silhouettes": "Impresión simulada a contraluz de las ocho siluetas medidas",
"Tilt the optical receipt": "Inclina el recibo óptico",
"The animal is built from": "El animal está formado por",
"overlapping four-dimensional balls. Each one cuts the viewing space in a sphere, a point or nothing. The counter joins overlapping spheres to see how many pieces remain.": "bolas de cuatro dimensiones que se superponen. Cada una corta el espacio de visión en una esfera, un punto o nada. El contador une las esferas superpuestas para ver cuántas piezas quedan.",
"SOLD SEPARATELY": "SE VENDE APARTE",
"All eight arms lead to the same animal.": "Los ocho brazos llevan al mismo animal.",
"Hold on. Where did the ninth one come from?": "Espera. ¿De dónde salió el noveno?",
"Watch jar 0": "Mira el frasco 0",
"Keep turning. Watch the space between the jars.": "Sigue girando. Mira el espacio entre los frascos.",
"I want seven refunds.": "Quiero siete reembolsos.",
"Wait. A free one?": "Espera. ¿Uno gratis?",
"Pause": "Pausa",
"Start over": "Empezar de nuevo",
"Order": "Pedido",
"Between slices": "Entre cortes",
"PELAGIC PET SUPPLY / RECEIPT": "PELAGIC PET SUPPLY / RECIBO",
". Follow the blue piece.": ". Sigue la pieza azul.",
"8 pieces": "8 piezas",
"Clear film at 100%. Trim the solid outline. Fold all four dashes the same way.": "Película transparente al 100%. Recorta el contorno. Dobla las cuatro líneas punteadas hacia el mismo lado."
},
"patterns": [
[
"^1 piece$",
"1 pieza"
],
[
"^(\\d+) pieces$",
"$1 piezas"
],
[
"^The animal is built from (.+?) overlapping four\\-dimensional balls\\. Each one cuts the viewing space in a sphere, a point or nothing\\. The counter joins overlapping spheres to see how many pieces remain\\.$",
"El animal está hecho de $1 bolas tetradimensionales que se superponen. Cada una corta el espacio visible en una esfera, un punto o nada. El contador une las esferas superpuestas para ver cuántas piezas quedan."
],
[
"^(.+?) overlapping four\\-dimensional balls\\. Each one cuts the viewing space in a sphere, a point or nothing\\. The counter joins overlapping spheres to see how many pieces remain\\.$",
"$1 bolas tetradimensionales superpuestas. Cada una corta el espacio visible en una esfera, un punto o nada. El contador une las esferas superpuestas para ver cuántas piezas quedan."
],
[
"^Watch jar 0(.+?)\\. Follow the blue piece\\.$",
"Mira el frasco 0$1. Sigue la pieza azul."
],
[
"^PELAGIC PET SUPPLY / RECEIPT (.+?)$",
"PELAGIC PET SUPPLY / RECIBO $1"
],
[
"^(.+?)\\. Follow the blue piece\\.$",
"$1. Sigue la pieza azul."
],
[
"^Order (.+?) / 8 exposures$",
"Pedido $1 / 8 exposiciones"
],
[
"^(.+?) / 8 exposures$",
"$1 / 8 exposiciones"
],
[
"^Body slice (.+?)°$",
"Corte del cuerpo $1°"
]
]
};
