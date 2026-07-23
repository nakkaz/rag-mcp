# Orquestación de agentes LLM

La orquestación de agentes consiste en coordinar varios modelos de lenguaje (o varias
instancias del mismo) para resolver una tarea que un único agente haría peor o no podría
abarcar. En lugar de una sola llamada al modelo, se diseña un flujo de trabajo donde cada
agente tiene un rol acotado y se comunica con los demás a través de interfaces claras.

## Por qué orquestar en vez de usar un solo agente

- **Especialización:** un agente "investigador" busca información, otro "redactor" la
  sintetiza y un tercero "revisor" la critica. Cada uno rinde mejor en su rol.
- **Contexto limitado:** repartir el trabajo evita saturar la ventana de contexto de un
  único modelo, que degrada su razonamiento cuando se le pide demasiado a la vez.
- **Verificación:** un agente que revisa el trabajo de otro detecta errores que el autor,
  sesgado hacia su propia respuesta, pasa por alto.

## Patrones habituales

1. **Encadenado (pipeline):** la salida de un agente es la entrada del siguiente. Simple y
   predecible; útil cuando las etapas son secuenciales (extraer → transformar → resumir).
2. **Fan-out / fan-in:** varios agentes trabajan en paralelo sobre partes distintas del
   problema y un agente final fusiona sus resultados. Escala bien tareas divisibles.
3. **Debate o panel:** varios agentes proponen soluciones independientes y un juez las
   puntúa y elige (o sintetiza) la mejor. Reduce la varianza de una sola respuesta.
4. **Verificación adversaria:** tras generar una respuesta, uno o varios agentes intentan
   refutarla; solo sobrevive lo que resiste la crítica. Muy eficaz contra alucinaciones.

## Riesgos y límites

- **Coste y latencia:** cada agente es una llamada más al modelo; un flujo mal diseñado
  multiplica el gasto sin mejorar el resultado.
- **Propagación de errores:** en un pipeline, un fallo temprano contamina todas las etapas
  siguientes si no hay puntos de control.
- **Sesgo compartido:** si todos los agentes usan el mismo modelo base, tienden a cometer
  los mismos errores, y la verificación cruzada pierde eficacia.

## Buenas prácticas

- Dar a cada agente un rol y un formato de salida bien definidos.
- Introducir verificación explícita antes de dar por buena una respuesta importante.
- Escalar el número de agentes a la dificultad real de la tarea, no por defecto.
- Registrar qué hizo cada agente para poder depurar el flujo cuando algo falla.
