import { useRef, useState } from "preact/hooks";
import type { AdminApi, IngestResult } from "../lib/api";
import { formatNumber } from "../lib/format";
import { useLoad } from "../lib/useLoad";
import { Confirm, ErrorState, Icon, Skeleton, useToast } from "./ui";

type Upload =
  | { status: "idle" }
  | { status: "uploading"; name: string; progress: number }
  | { status: "done"; name: string; result: IngestResult }
  | { status: "error"; name: string; message: string };

export function Contenido({ api }: { api: AdminApi }) {
  const toast = useToast();
  const status = useLoad(() => api.contentStatus(), [api]);
  const [upload, setUpload] = useState<Upload>({ status: "idle" });
  const [over, setOver] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const send = async (file: File | undefined) => {
    if (!file) return;
    if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") {
      setUpload({ status: "error", name: file.name, message: "Sólo se aceptan archivos PDF." });
      return;
    }
    setUpload({ status: "uploading", name: file.name, progress: 0 });
    try {
      const result = await api.ingest(file, (p) => setUpload({ status: "uploading", name: file.name, progress: p }));
      setUpload({ status: "done", name: file.name, result });
      status.reload();
    } catch (e) {
      const s = (e as { status?: number }).status;
      setUpload({
        status: "error",
        name: file.name,
        message: s === 413 ? "El archivo supera el tamaño máximo permitido por el servidor. Divide el PDF o pide que se amplíe el límite." : (e as Error).message,
      });
    } finally {
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const busy = upload.status === "uploading";
  return (
    <div class="work work--full">
      <div class="head">
        <h1 class="page-title">Contenido</h1>
      </div>
      <div class="split">
        <section class="block" aria-labelledby="upload-title">
          <h2 id="upload-title" class="section-title">Añadir un documento</h2>
          <input
            ref={inputRef}
            class="vh"
            id="upload-file"
            type="file"
            accept="application/pdf,.pdf"
            disabled={busy}
            onChange={(e) => send(e.currentTarget.files?.[0])}
          />
          <label
            class={"drop" + (over ? " drop--over" : "") + (busy ? " drop--busy" : "")}
            for="upload-file"
            onDragOver={(e) => {
              e.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              if (!busy) send(e.dataTransfer?.files?.[0]);
            }}
          >
            <Icon name="upload" size={28} />
            <b>Arrastra un PDF aquí o elige un archivo</b>
            <span class="hint">El texto se divide en fragmentos y se añade al fondo documental.</span>
          </label>
          <div aria-live="polite">
            {upload.status === "uploading" && (
              <div class="progress">
                <label for="upload-progress">
                  Subiendo {upload.name}… {Math.round(upload.progress * 100)} %
                </label>
                <progress id="upload-progress" max={1} value={upload.progress} />
                {upload.progress >= 1 && <span class="hint">Procesando el documento; puede tardar unos minutos.</span>}
              </div>
            )}
            {upload.status === "done" && (
              <p class="success">
                <Icon name="check" />
                <span>
                  {upload.result.skipped
                    ? `${upload.name} ya estaba en el fondo documental; no se ha vuelto a procesar.`
                    : `${upload.name} añadido: ${formatNumber(upload.result.pages)} páginas, ${formatNumber(upload.result.chunks)} fragmentos.` +
                      (upload.result.bm25_docs_indexed !== undefined ? ` El índice tiene ahora ${formatNumber(upload.result.bm25_docs_indexed)} fragmentos.` : "")}
                </span>
              </p>
            )}
          </div>
          {upload.status === "error" && (
            <p class="form-error" role="alert">
              {upload.name}: {upload.message}
            </p>
          )}
        </section>

        <section class="block" aria-labelledby="index-title">
          <h2 id="index-title" class="section-title">Índice de búsqueda (BM25)</h2>
          {status.state.status === "loading" && <Skeleton lines={2} label="Cargando el estado del índice…" />}
          {status.state.status === "error" && <ErrorState message={status.state.error.message} onRetry={status.reload} />}
          {status.state.status === "ready" && (
            <dl class="facts__list">
              <div>
                <dt>Estado</dt>
                <dd>{status.state.data.ready ? "Listo" : "Sin construir"}</dd>
              </div>
              <div>
                <dt>Fragmentos</dt>
                <dd class="num">{formatNumber(status.state.data.docs_indexed)}</dd>
              </div>
            </dl>
          )}
          <p class="hint">Reconstrúyelo si las búsquedas por palabras no encuentran documentos recién añadidos.</p>
          <button class="ghost" type="button" onClick={() => setConfirm(true)}>
            Reconstruir el índice
          </button>
        </section>
      </div>
      {confirm && (
        <Confirm
          title="¿Reconstruir el índice BM25?"
          confirmLabel="Reconstruir"
          busyLabel="Reconstruyendo…"
          message={<p>Se vuelve a leer todo el fondo documental. Puede tardar varios minutos; mientras tanto el chat sigue funcionando con el índice actual.</p>}
          onClose={() => setConfirm(false)}
          onConfirm={async () => {
            const result = await api.rebuildBm25();
            toast(`Índice reconstruido: ${formatNumber(result.docs_indexed)} fragmentos.`);
            status.reload();
          }}
        />
      )}
    </div>
  );
}
