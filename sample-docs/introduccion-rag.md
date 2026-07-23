# Introducción a Retrieval-Augmented Generation (RAG)

Retrieval-Augmented Generation (RAG) es una técnica que combina un modelo de lenguaje
grande (LLM) con un sistema de recuperación de información. En lugar de responder solo
con el conocimiento memorizado durante el entrenamiento, el modelo recupera primero
fragmentos relevantes de un corpus documental y los usa como contexto para generar una
respuesta fundamentada y citable.

## Por qué usar RAG

- **Respuestas actualizadas:** el corpus se puede cambiar sin reentrenar el modelo.
- **Trazabilidad:** cada respuesta puede citar los documentos de origen.
- **Menos alucinaciones:** el modelo se apoya en texto real recuperado, no en su memoria.
- **Coste:** indexar documentos es mucho más barato que ajustar (fine-tuning) un modelo.

## Componentes de un pipeline RAG

1. **Ingesta:** se leen los documentos (texto, Markdown, Word, PDF) y se extrae su texto.
2. **Troceado (chunking):** el texto se parte en fragmentos de tamaño manejable, con un
   pequeño solape para no perder contexto en los límites.
3. **Embeddings:** cada fragmento se convierte en un vector numérico que captura su
   significado semántico.
4. **Indexado:** los vectores se guardan en una base de datos vectorial que permite
   buscar por similitud.
5. **Recuperación:** ante una consulta, se vectoriza la pregunta y se recuperan los
   fragmentos más parecidos.
6. **Generación:** el LLM redacta la respuesta usando esos fragmentos como contexto.

## Buenas prácticas

Ajusta el tamaño de chunk al tipo de documento; corpus muy heterogéneos suelen
beneficiarse de fragmentos de entre 500 y 1000 caracteres. Guarda siempre la fuente de
cada fragmento para poder citarla. Y evalúa la calidad de la recuperación con preguntas
reales antes de dar el sistema por bueno.
