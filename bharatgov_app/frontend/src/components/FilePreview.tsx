import { useEffect, useState } from "react";
import { api } from "../lib/api";

/** Fetches the (access-controlled) file with the bearer token and shows it via a local object URL. */
export function FilePreview({ documentId, mime, autoOpen = false }: { documentId: string; mime: string; autoOpen?: boolean }) {
  const [url, setUrl] = useState<string | null>(null);
  const [open, setOpen] = useState(autoOpen);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    let u: string | null = null;
    api<Blob>(`/api/documents/${documentId}/file`, { raw: true }).then((b) => { u = URL.createObjectURL(b); setUrl(u); }, (e: Error) => setErr(e.message));
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [open, documentId]);
  if (!open) return <button className="btn btn-ghost" onClick={() => setOpen(true)}>View file</button>;
  if (err) return <p className="warn-text">{err}</p>;
  if (!url) return <p className="loading-row"><span className="spinner" aria-hidden="true" />…</p>;
  return mime === "application/pdf"
    ? <object data={url} type="application/pdf" className="file-frame" aria-label="Uploaded document"><a href={url}>Open PDF</a></object>
    : <img src={url} alt="Uploaded document" className="file-frame" />;
}
