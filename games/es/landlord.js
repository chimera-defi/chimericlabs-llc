self.ES_DICT={
"exact": {
"The landlord · A city in one sheet": "The Landlord · Una ciudad en una hoja",
"The landlord": "The Landlord",
"One sheet": "Una hoja",
"City No. 1": "Ciudad n.º 1",
"Every evening, the landlord comes to collect.": "Todas las tardes, el casero viene a cobrar.",
"01 / Shadow on the wall": "01 / Sombra en la pared",
"Low sun": "Sol bajo",
"02 / Folded city": "02 / Ciudad plegada",
"Drag to turn the paper": "Arrastra para girar el papel",
"Collect rent": "Cobrar la renta",
"Light direction": "Dirección de la luz",
"Inspect the trick": "Revisar el truco",
"Fold each face": "Pliega cada cara",
"Camera": "Cámara",
"Reset": "Reiniciar",
"Fold a sheet into thirty equal strips and you get a concertina. Here, fifteen strips carry the town. Fifteen carry the landlord. At each end of the light sweep, half of them turn edge-on to the rays.": "Si pliegas una hoja en treinta tiras iguales, obtienes un acordeón. Aquí, quince tiras forman el pueblo. Quince forman al casero. En cada extremo del barrido de luz, la mitad de ellas quedan de canto a los rayos.",
"Flatten the sheet and the trick breaks. Turning the lower camera lets you inspect the painted faces without moving the light. The top view shows the projected cut edges against a separate wall.": "Si aplanas la hoja, el truco se rompe. Girar la cámara inferior te deja ver las caras pintadas sin mover la luz. La vista superior muestra los bordes cortados proyectados contra una pared aparte.",
"Cut the city from a single sheet": "Recorta la ciudad de una sola hoja",
"Print the SVG on opaque, stiff paper at 100% in landscape and measure the scale bar. Cut the outer line and the outlined holes. Leave the windows intact. Fold all 29 joins alternately, with a right angle between neighboring faces. Stand the street upright.": "Imprime el SVG en papel opaco y rígido al 100 % en horizontal y mide la barra de escala. Corta la línea exterior y los agujeros marcados. Deja las ventanas intactas. Pliega las 29 uniones de forma alternada, con un ángulo recto entre caras vecinas. Pon la calle de pie.",
"Try a distant light at table height with a white screen close behind the paper. A level beam from 45° to either side should switch the image. Turn the paper if the light is fixed. The sun and rent schedule are part of the story.": "Prueba con una luz lejana a la altura de la mesa y una pantalla blanca cerca, detrás del papel. Un haz nivelado de 45° hacia cualquier lado debería cambiar la imagen. Gira el papel si la luz está fija. El sol y el horario de renta son parte de la historia.",
"This prototype uses level, parallel rays and ideal folds. Real shadows can blur with thickness, fold error, the size of the light and its height. The physical pattern has yet to be tested.": "Este prototipo usa rayos paralelos y nivelados, y pliegues ideales. Las sombras reales pueden verse borrosas por el grosor, el error de pliegue, el tamaño de la luz y su altura. El patrón físico aún no se ha probado.",
"Save the cut pattern ↓": "Guardar el patrón de corte ↓",
"A moving light casts the shadow of the paper onto a wall. Drag horizontally here to move the light.": "Una luz en movimiento proyecta la sombra del papel en una pared. Arrastra horizontalmente aquí para mover la luz.",
"Folded paper on a dark table. Drag horizontally to orbit the same thirty faces.": "Papel plegado sobre una mesa oscura. Arrastra horizontalmente para girar las mismas treinta caras.",
"Flat cut pattern with fifteen pairs of alternating eight millimetre panels.": "Patrón de corte plano con quince pares de paneles alternados de ocho milímetros.",
"Shadow width · City": "Ancho de la sombra · Ciudad",
"Light": "Luz",
"Rewind": "Rebobinar",
"Pause": "Pausa",
"Cut the outer line and the 21 white apertures. Leave the yellow windows intact.": "Corta la línea exterior y las 21 aberturas blancas. No cortes las ventanas amarillas.",
"Fold at the dashed and dotted joins, M for mountain and V for valley. Make each corner 90 degrees.": "Dobla por las líneas punteadas: M es pliegue hacia arriba y V es pliegue hacia abajo. Haz cada esquina de 90 grados.",
"Stand it on its base. Try a distant, level light from 45 degrees to each side. Use a white wall behind it.": "Ponlo de pie sobre su base. Prueba una luz lejana y a la misma altura, a 45 grados de cada lado. Usa una pared blanca detrás.",
"100 mm scale bar / print at actual size": "Regla de 100 mm / imprime en tamaño real",
"21 white": "21 blancas"
},
"patterns": [
[
"^Shadow width · City (.+?)% / Landlord (.+?)%$",
"Ancho de la sombra · Ciudad $1% / Casero $2%"
],
[
"^(?:City )?(.+?)% / Landlord (.+?)%$",
"Ciudad $1% / Casero $2%"
],
[
"^Landlord (.+?)%$",
"Casero $1%"
],
[
"^Shadow width · City (.+?)% / Landlord (.+?)%$",
"Ancho de sombra · Ciudad $1% / The Landlord $2%"
],
[
"^(.+?)% / Landlord (.+?)%$",
"$1% / The Landlord $2%"
],
[
"^Light (.+?)$",
"Luz $1"
]
]
};
