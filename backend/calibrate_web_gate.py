"""Calibra la puerta de suficiencia interna (fase 1) contra el corpus real.

Ejecuta la misma recuperación que la ruta de chat de texto para cada pregunta
de un set etiquetado (in / out / borde), muestra los puntajes del reranker y
la decisión de la puerta, y barre el umbral WEB_SEARCH_MIN_RERANK_SCORE para
ver cuál separa mejor las preguntas "in" de las "out".

Uso (dentro del contenedor del backend, con Chroma accesible):

    ENABLE_WATCHER=false ENABLE_BM25_AUTOBUILD=false \\
    GROUNDED_IMAGE_ENABLED=false GROUNDED_IMAGE_SHADOW=false \\
    python calibrate_web_gate.py web_gate_questions.json [salida.json]

No llama a ningún LLM ni a la web.
"""

from __future__ import annotations

import dataclasses
import json
import sys
import time


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    questions = json.load(open(argv[1], encoding="utf-8"))["preguntas"]

    import app  # noqa: E402  (carga Chroma, embedder y reranker)
    import retrieval as retrieval_core
    import web_search_gate as gate

    t0 = time.time()
    docs = app.build_bm25_from_chroma(cap=app.BM25_CAP or None)
    print(f"BM25: {docs} fragmentos en {time.time() - t0:.1f} s")

    config = app.web_search_service.config.gate
    print(f"Configuración: {config}\n")

    rows, scored_by_query = [], {}
    for item in questions:
        t1 = time.time()
        scored = retrieval_core.retrieve_chat_blocks_scored(
            item["query"],
            app.DEFAULT_TOP_K,
            get_embedder=app.get_embedder,
            collection=app.collection,
            bm25=app.BM25,
            lex_corpus=app.LEX_CORPUS,
            lex_meta=app.LEX_META,
            rerank_scored=app.rerank_scored,
            logger=app.logger,
        )
        scored_by_query[item["query"]] = scored
        blocks = [gate.ScoredBlock(block=b, score=s) for (s, b) in scored]
        decision = gate.assess_sufficiency(item["query"], blocks, config)
        scores = [s for (s, _) in scored if s is not None]
        rows.append(
            {
                **item,
                "scores": [round(s, 3) for s in scores],
                "fuentes": [b.split("]")[0] + "]" for (_, b) in scored[:3]],
                "decision": decision.as_log_fields(),
                "segundos": round(time.time() - t1, 1),
            }
        )
        top = scores[:3]
        print(
            f"[{item['label']:5}] {decision.action.value:8} {decision.reason:24} "
            f"top3={[round(s, 2) for s in top]} faltan={list(decision.missing_terms)}\n"
            f"        {item['query']}"
        )

    # Barrido del umbral con la cobertura y el mínimo de bloques configurados.
    print("\nBarrido de WEB_SEARCH_MIN_RERANK_SCORE (solo preguntas in/out):")
    labelled = [r for r in rows if r["label"] in ("in", "out")]
    best = None
    for step in range(-16, 17):
        threshold = step * 0.5
        trial = dataclasses.replace(config, min_rerank_score=threshold)
        ok, false_web, false_internal = 0, [], []
        for row in labelled:
            scored = [gate.ScoredBlock(block=b, score=s) for s, b in scored_by_query[row["query"]]]
            sufficient = gate.assess_sufficiency(row["query"], scored, trial).sufficient
            expected = row["label"] == "in"
            if sufficient == expected:
                ok += 1
            elif expected:
                false_web.append(row["query"])
            else:
                false_internal.append(row["query"])
        line = (
            f"  umbral {threshold:+5.1f}: aciertos {ok}/{len(labelled)}  "
            f"in→web {len(false_web)}  out→interno {len(false_internal)}"
        )
        print(line)
        # Desempate: preferimos no dar por buena evidencia ajena (out→interno).
        key = (ok, -len(false_internal), -abs(threshold))
        if best is None or key > best[0]:
            best = (key, threshold, false_web, false_internal)
    _, threshold, false_web, false_internal = best
    print(f"\nMejor umbral: {threshold:+.1f}")
    for query in false_web:
        print(f"  in→web (búsqueda innecesaria): {query}")
    for query in false_internal:
        print(f"  out→interno (no buscaría):     {query}")

    if len(argv) > 2:
        json.dump(
            {"config": str(config), "mejor_umbral": threshold, "filas": rows},
            open(argv[2], "w", encoding="utf-8"),
            ensure_ascii=False,
            indent=2,
        )
        print(f"\nResultados guardados en {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
